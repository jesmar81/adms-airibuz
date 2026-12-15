import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import String, Integer, DateTime, Boolean, Text, ForeignKey, UniqueConstraint, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class AttendanceLog(Base):
    __tablename__ = "attendance_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("devices.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    pin: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    punch_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # 0: In, 1: Out, etc.
    verify_mode: Mapped[int] = mapped_column(Integer, default=1, nullable=False)  # 1: FP, 2: PW, etc.
    workcode: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    raw_line: Mapped[str] = mapped_column(Text, nullable=False)
    processed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_manual: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    manual_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    operator: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_attendance_pin_punch_time", "pin", "punch_time"),
        UniqueConstraint("device_id", "pin", "punch_time", name="uq_attendance_device_pin_time"),
    )

    device: Mapped[Optional["Device"]] = relationship(back_populates="attendance_logs")
