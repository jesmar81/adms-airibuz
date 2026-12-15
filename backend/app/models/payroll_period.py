import uuid
from datetime import date, datetime
from typing import Optional
from sqlalchemy import String, Date, DateTime, Text, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, TimestampMixin


class PayrollPeriod(Base, TimestampMixin):
    """
    Periodo de nómina (Semanal, Quincenal, Catorcenal, Mensual) para consolidación,
    cierre oficial y exportación de incidencias a CONTPAQi Nóminas, Aspel NOI, etc.
    """
    __tablename__ = "payroll_periods"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), default="quincenal", nullable=False)  # 'semanal', 'quincenal', 'catorcenal', 'mensual'
    fecha_inicio: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    fecha_fin: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="abierto", nullable=False, index=True)  # 'abierto', 'cerrado'
    cerrado_por: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    cerrado_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notas: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    motivo_reapertura: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reabierto_por: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    reabierto_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    enviado_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
