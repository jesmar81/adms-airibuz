import enum
from datetime import datetime
from typing import List, Optional
from sqlalchemy import String, Integer, DateTime, Enum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class DeviceStatus(str, enum.Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    REBOOTING = "rebooting"


class DeviceAuthorizationStatus(str, enum.Enum):
    AUTHORIZED = "authorized"
    PENDING = "pending"
    BLOCKED = "blocked"


class Device(Base, TimestampMixin):
    __tablename__ = "devices"

    sn: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    alias: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    timezone: Mapped[str] = mapped_column(String(50), default="America/Mexico_City", nullable=False)
    firmware: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    pushver: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    device_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    mac: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    user_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fp_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    txn_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    status: Mapped[DeviceStatus] = mapped_column(
        Enum(DeviceStatus, values_callable=lambda x: [e.value for e in x], name="device_status_enum"),
        default=DeviceStatus.OFFLINE,
        nullable=False,
    )
    authorization_status: Mapped[str] = mapped_column(
        String(20),
        default=DeviceAuthorizationStatus.PENDING.value,
        nullable=False,
        index=True,
    )
    blocked_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # Un reloj autorizado solo se acepta desde esta IP (el SN viaja en texto plano y se puede falsificar).
    ip_permitida: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    rechazos_ip: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    ultimo_rechazo_ip: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    ultimo_rechazo_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    authorized_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    blocked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    users: Mapped[List["BiometricUser"]] = relationship(
        back_populates="device",
        cascade="all, delete-orphan",
    )
    attendance_logs: Mapped[List["AttendanceLog"]] = relationship(
        back_populates="device",
    )
    commands: Mapped[List["DeviceCommand"]] = relationship(
        back_populates="device",
        cascade="all, delete-orphan",
    )
