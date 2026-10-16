import uuid
from sqlalchemy import Integer, Text, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class Fingerprint(Base, TimestampMixin):
    __tablename__ = "fingerprints"

    biometric_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("biometric_users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    fid: Mapped[int] = mapped_column(Integer, nullable=False)  # Índice del dedo: 0..9
    size: Mapped[int] = mapped_column(Integer, nullable=False)  # Tamaño en bytes de la plantilla
    valid: Mapped[int] = mapped_column(Integer, default=1, nullable=False)  # 1: Válida, 0: Inválida
    template_encrypted: Mapped[str] = mapped_column(Text, nullable=False)  # Cifrado con AES-256-GCM

    __table_args__ = (
        UniqueConstraint("biometric_user_id", "fid", name="uq_user_fingerprint_fid"),
    )

    user: Mapped["BiometricUser"] = relationship(back_populates="fingerprints")
