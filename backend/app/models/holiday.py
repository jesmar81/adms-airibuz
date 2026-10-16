import uuid
from datetime import date
from typing import Optional
from sqlalchemy import String, Date, Boolean, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, TimestampMixin


class Holiday(Base, TimestampMixin):
    """
    Catálogo de días festivos oficiales de México (LFT Art. 74) y días no laborables de la empresa.
    """
    __tablename__ = "holidays"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fecha: Mapped[date] = mapped_column(Date, unique=True, nullable=False, index=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    tipo: Mapped[str] = mapped_column(String(50), default="oficial_lft", nullable=False)  # 'oficial_lft', 'empresa', 'otro'
    con_goce_sueldo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    requiere_checada: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
