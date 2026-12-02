from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.constants.workflow import Booking
from src.models.base import Base, new_id, utcnow


class Appointment(Base):
    """台架时段预约：取消后时段置空，活跃预约不占同一时段。"""
    __tablename__ = "appointments"
    __table_args__ = (UniqueConstraint("topup_id", "slot", name="one_booking_per_slot"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    topup_id: Mapped[str] = mapped_column(ForeignKey("topups.id"), index=True)
    frame: Mapped[str] = mapped_column(String(120))
    batch: Mapped[str] = mapped_column(String(120))
    slot: Mapped[int | None] = mapped_column(nullable=True)
    needed: Mapped[int] = mapped_column()
    extra: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default=Booking.PENDING.value, index=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    merged_at: Mapped[datetime | None] = mapped_column(nullable=True)
