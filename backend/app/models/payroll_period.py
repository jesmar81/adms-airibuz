import uuid
from datetime import date, datetime
from typing import Optional
from sqlalchemy import String, Date, DateTime, Text, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, TimestampMixin


class PayrollPeriod(Base, TimestampMixin):
    """
    Semana de pre-nómina. Estatus: abierto → publicado (el trabajador ve y firma sus tiempos y puede
    reclamar) → cerrado (versión final enviada a nómina) → enviado (todas las entregas confirmadas).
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
    # Flujo semanal: publicar → plazo de reclamaciones → cierre (automático)
    publicado_por: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    publicado_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    reclamaciones_hasta: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cierre_programado: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cierre_bloqueo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
