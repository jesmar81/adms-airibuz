import enum
import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Integer, Text, DateTime, Enum, ForeignKey, Sequence
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class CommandState(str, enum.Enum):
    PENDING = "pending"
    SENT = "sent"
    CONFIRMED = "confirmed"
    FAILED = "failed"


cmd_id_seq = Sequence("device_cmd_id_seq")


class DeviceCommand(Base):
    __tablename__ = "device_commands"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cmd_id: Mapped[int] = mapped_column(
        Integer, cmd_id_seq, server_default=cmd_id_seq.next_value(), index=True, nullable=False
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cmd_text: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[CommandState] = mapped_column(
        Enum(CommandState, values_callable=lambda x: [e.value for e in x], name="command_state_enum"),
        default=CommandState.PENDING,
        nullable=False,
        index=True,
    )
    return_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    response_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    device: Mapped["Device"] = relationship(back_populates="commands")
