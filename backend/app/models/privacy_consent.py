import uuid
from datetime import date, datetime
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PrivacyConsent(Base):
    """Otorgamiento o revocación del consentimiento para tratar la huella. Inmutable."""
    __tablename__ = "privacy_consents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    folio: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    pin: Mapped[str] = mapped_column(String(30), nullable=False)
    tipo: Mapped[str] = mapped_column(String(10), nullable=False)           # otorgado | revocado
    biometrico_reloj: Mapped[bool] = mapped_column(Boolean, nullable=False)
    huella_documentos: Mapped[bool] = mapped_column(Boolean, nullable=False)
    aviso_version: Mapped[str] = mapped_column(String(20), nullable=False)
    aviso_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    fecha_firma: Mapped[date] = mapped_column(Date, nullable=False)
    observaciones: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    capturado_por: Mapped[str] = mapped_column(String(150), nullable=False)
    capturado_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
