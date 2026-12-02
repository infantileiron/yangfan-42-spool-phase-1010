from .windows import coverage

MIN_HOLDOUT = 0.65
MAX_COVERAGE_SHIFT = 0.25
MIN_BATCH_RATE = 0.5


def evaluate(checks, mass, has_windows):
    """原验收门槛：总命中至少 65%、单批至少 50%、与模型概率之差不超过 25 个百分点。"""
    total = sum(item["size"] for item in checks)
    blind = sum(item["coverage"] * item["size"] for item in checks) / total
    if not has_windows:
        action, reason = "重采基准", "参考组未发现达标相位窗口"
    elif blind < MIN_HOLDOUT or min(item["coverage"] for item in checks) < MIN_BATCH_RATE:
        action, reason = "复验故障组", "独立复验或单批命中不足"
    elif abs(blind - mass) > MAX_COVERAGE_SHIFT:
        action, reason = "复验故障组", "模型概率与复验占比相差超限"
    else:
        action, reason = "待签复验窗口", "总命中、单批命中及概率差均达标"
    return blind, action, reason


def frame_card(frame, batches, windows, model):
    mass = sum(window.mass for window in windows)
    total = sum(len(batch.angles) for batch in batches)
    checks = [{
        "batch": batch.batch, "size": len(batch.angles),
        "coverage": coverage(batch.angles, windows),
    } for batch in batches]
    blind, action, reason = evaluate(checks, mass, bool(windows))
    primary = windows[0] if windows else None
    row = {
        "sample_id": frame, "windows": len(windows), "mass": round(mass, 6),
        "blind_share": round(blind, 6), "blind_count": total,
        "primary_center": primary.center if primary else None,
        "primary_wraps": primary.wraps if primary else False,
        "decision": action, "reason": reason,
    }
    card = {
        **row,
        "windows_detail": [window.report() for window in windows],
        "by_batch": [{**item, "coverage": round(item["coverage"], 6)} for item in checks],
        "phase_grid": [
            {"phase_deg": angle, "density_per_radian": round(float(model.pdf(angle)), 6)}
            for angle in range(0, 360, 10)
        ],
    }
    return row, card
