from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.business.dispatch import evaluate
from src.business.observations import group_angles
from src.business.topup import allocate, pass_chance
from src.business.windows import Window
from src.config.settings import Session
from src.constants.workflow import Booking, Stage
from src.models.appointment import Appointment
from src.models.base import utcnow
from src.models.dataset import Dataset
from src.models.topup import Topup
from src.schemas.resources import booking_view, topup_view
from src.services import runs
from src.services.audit import record

ACTIVE = (Booking.PENDING.value, Booking.STARTED.value)


def _bookings(db, plan):
    return list(db.scalars(
        select(Appointment).where(Appointment.topup_id == plan.id).order_by(Appointment.created_at, Appointment.id)
    ))


def frame_states(run, groups, target, bookings):
    """逐架汇总复验批的已测次数、命中数、预约状态与补足后的当前判定。"""
    merged, active = {}, {}
    for booking in bookings:
        if booking.status == Booking.MERGED.value:
            merged.setdefault(booking.batch, booking)
        elif booking.status in ACTIVE:
            active[booking.batch] = booking
    states = []
    for card in run.result["cards"]:
        frame = card["sample_id"]
        windows = [Window(item["center_deg"], run.parameter, item["mass"]) for item in card["windows_detail"]]
        batches = []
        for reel in groups[frame]["复验"]:
            done = merged.get(reel.batch)
            angles = list(reel.angles) + (list(done.extra) if done else [])
            hits = sum(any(window.contains(angle) for window in windows) for angle in angles)
            open_booking = active.get(reel.batch)
            batches.append({
                "batch": reel.batch,
                "measured": len(angles),
                "hits": hits,
                "target": target,
                "needed": max(0, target - len(angles)),
                "booking": open_booking.status if open_booking else (Booking.MERGED.value if done else None),
                "slot": open_booking.slot if open_booking else (done.slot if done else None),
            })
        checks = [{"size": item["measured"], "coverage": item["hits"] / item["measured"]} for item in batches]
        _, decision, reason = evaluate(checks, card["mass"], bool(windows))
        if decision == "待签复验窗口":
            chance = None
        elif not windows:
            chance = 0.0
        else:
            chance = pass_chance([(item["measured"], item["hits"]) for item in batches], card["mass"], target)
        marks = [item["booking"] for item in batches if item["booking"]]
        if not marks:
            status = "未排约"
        elif Booking.STARTED.value in marks:
            status = Booking.STARTED.value
        elif Booking.PENDING.value in marks:
            status = Booking.PENDING.value
        else:
            status = Booking.MERGED.value
        states.append({
            "frame": frame,
            "status": status,
            "decision": decision,
            "reason": reason,
            "chance": round(chance, 6) if chance is not None else None,
            "needed": sum(1 for item in batches if item["needed"] > 0 and item["booking"] is None),
            "booked": any(item["booking"] in ACTIVE for item in batches),
            "has_merged": any(item["booking"] == Booking.MERGED.value for item in batches),
            "batches": batches,
        })
    return states


def _payload(run, plan, bookings, groups):
    return {**topup_view(plan, bookings), "frames": frame_states(run, groups, plan.target, bookings)}


def create(run_id, body, actor):
    with Session.begin() as db:
        run = runs.require(db, run_id)
        if run.status != Stage.SUCCEEDED.value or run.result is None:
            raise HTTPException(409, "计算完成后才能安排夜班补测。")
        groups = group_angles(db.get(Dataset, run.dataset_id).rows)
        plan = db.scalar(select(Topup).where(Topup.run_id == run_id))
        created = plan is None
        if created:
            states = frame_states(run, groups, body.target_size, [])
            chosen = allocate(states, body.slots)
            plan = Topup(run_id=run_id, slots=body.slots, target=body.target_size, actor=actor)
            try:
                with db.begin_nested():
                    db.add(plan)
                    db.flush()
                    slot = 0
                    for state in chosen:
                        for batch in state["batches"]:
                            if batch["needed"] > 0 and batch["booking"] is None:
                                slot += 1
                                db.add(Appointment(
                                    topup_id=plan.id, frame=state["frame"], batch=batch["batch"],
                                    slot=slot, needed=batch["needed"],
                                ))
                    record(db, actor, "topup_planned", run_id)
                    db.flush()
            except IntegrityError:
                # 并发或重试：同一计算单只保留一份计划，不重复占位。
                plan = db.scalar(select(Topup).where(Topup.run_id == run_id).with_for_update())
                if plan is None:
                    raise
                created = False
        bookings = _bookings(db, plan)
        return {**_payload(run, plan, bookings, groups), "created": created}


def details(run_id):
    with Session() as db:
        run = runs.require(db, run_id)
        plan = db.scalar(select(Topup).where(Topup.run_id == run_id))
        if plan is None:
            raise HTTPException(404, "该计算单还没有夜班补测计划。")
        bookings = _bookings(db, plan)
        groups = group_angles(db.get(Dataset, run.dataset_id).rows)
        return _payload(run, plan, bookings, groups)


def start(booking_id, actor):
    with Session.begin() as db:
        booking = db.get(Appointment, booking_id, with_for_update=True)
        if booking is None:
            raise HTTPException(404, "预约不存在。")
        if booking.status == Booking.STARTED.value:
            return booking_view(booking)
        if booking.status != Booking.PENDING.value:
            raise HTTPException(409, "只有待开测的预约可以开测。")
        booking.status = Booking.STARTED.value
        record(db, actor, "booking_started", booking.id)
        return booking_view(booking)


def collect(booking_id, body, actor):
    with Session.begin() as db:
        booking = db.get(Appointment, booking_id, with_for_update=True)
        if booking is None:
            raise HTTPException(404, "预约不存在。")
        if booking.status == Booking.MERGED.value:
            raise HTTPException(409, "该预约的追加读数已收齐并入，重复提交不再占位。")
        if booking.status != Booking.STARTED.value:
            raise HTTPException(409, "预约开测后才能提交追加读数。")
        extra = list(booking.extra) + list(body.angles)
        if len(extra) > booking.needed:
            raise HTTPException(422, f"追加读数超出预定补测次数（{booking.needed} 次）。")
        booking.extra = extra
        if len(extra) < booking.needed:
            record(db, actor, "booking_readings", booking.id)
            return booking_view(booking)
        booking.status = Booking.MERGED.value
        booking.merged_at = utcnow()
        record(db, actor, "booking_merged", booking.id)
        plan = db.get(Topup, booking.topup_id, with_for_update=True)
        _replan(db, plan, runs.require(db, plan.run_id), actor)
        return booking_view(booking)


def _replan(db, plan, run, actor):
    """追加读数收齐并入后重排未开测的预约；已开测的安排照旧。"""
    bookings = _bookings(db, plan)
    for booking in bookings:
        if booking.status == Booking.PENDING.value:
            booking.status = Booking.CANCELLED.value
            booking.slot = None
    db.flush()
    groups = group_angles(db.get(Dataset, run.dataset_id).rows)
    states = frame_states(run, groups, plan.target, bookings)
    held = sum(1 for booking in bookings if booking.status in (Booking.STARTED.value, Booking.MERGED.value))
    chosen = allocate(states, plan.slots - held)
    used = {booking.slot for booking in bookings if booking.slot is not None}
    free = iter(sorted(set(range(1, plan.slots + 1)) - used))
    for state in chosen:
        for batch in state["batches"]:
            if batch["needed"] > 0 and batch["booking"] is None:
                db.add(Appointment(
                    topup_id=plan.id, frame=state["frame"], batch=batch["batch"],
                    slot=next(free), needed=batch["needed"],
                ))
    record(db, actor, "topup_replanned", run.id)
    db.flush()


def frame_topup(db, run):
    """复验结果用的预约状态与补测后判定；无补测计划时返回 None。"""
    plan = db.scalar(select(Topup).where(Topup.run_id == run.id))
    if plan is None:
        return None
    bookings = _bookings(db, plan)
    groups = group_angles(db.get(Dataset, run.dataset_id).rows)
    return {
        state["frame"]: {
            "status": state["status"],
            "pass_chance": state["chance"] if state["booked"] else None,
            "post_decision": state["decision"] if state["has_merged"] else None,
            "post_reason": state["reason"] if state["has_merged"] else None,
            "batches": state["batches"],
        }
        for state in frame_states(run, groups, plan.target, bookings)
    }
