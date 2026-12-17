import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class SystemAlert(Base):
    """Aviso de un problema operativo (reloj desconectado, respaldo, envío a nómina). Se cierra solo."""
    __tablename__ = "system_alerts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tipo: Mapped[str] = mapped_column(String(40), nullable=False)
    clave: Mapped[str] = mapped_column(String(120), nullable=False)
    nivel: Mapped[str] = mapped_column(String(10), nullable=False, default="alta")
    titulo: Mapped[str] = mapped_column(String(200), nullable=False)
    detalle: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    abierta_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    cerrada_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notificada_apertura: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notificada_cierre: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
