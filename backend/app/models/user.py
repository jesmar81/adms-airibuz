import uuid
from datetime import date
from decimal import Decimal
from typing import List, Optional
from sqlalchemy import String, Integer, Boolean, Date, Numeric, ForeignKey, UniqueConstraint, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class BiometricUser(Base, TimestampMixin):
    __tablename__ = "biometric_users"

    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("devices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    pin: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    nombre_reloj: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # Nombre concatenado para reloj checador (SilkFP-100TA)
    priv: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # 0: Usuario normal, 14: Superadministrador
    passwd: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    card: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    group_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    tz_mask: Mapped[str] = mapped_column(String(50), default="0001000000000000", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    photo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # Fotografía en Base64 Data URL

    # Campos específicos para gestión de trabajadores en México (LFT / IMSS / SAT)
    numero_trabajador: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    frappe_employee_id: Mapped[Optional[str]] = mapped_column(String(140), nullable=True, index=True)  # Employee.name en Frappe
    nombres: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    apellido_paterno: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    apellido_materno: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Fiscales y Seguridad Social
    curp: Mapped[Optional[str]] = mapped_column(String(18), nullable=True, index=True)
    rfc: Mapped[Optional[str]] = mapped_column(String(13), nullable=True, index=True)
    puesto: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # puesto o categoría (STPS)
    nss_imss: Mapped[Optional[str]] = mapped_column(String(11), nullable=True, index=True)

    # Fechas laborales y de cumpleaños
    fecha_nacimiento: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    fecha_alta: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    fecha_baja: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    motivo_baja: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 1..10 según catálogo oficial IMSS

    # Dirección completa en México
    direccion_calle: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    colonia: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    codigo_postal: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    municipio_alcaldia: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    estado: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Salarios y cotización IMSS
    salario_diario: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    salario_diario_cotizacion: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    fecha_ultimo_cambio_salario: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    __table_args__ = (
        UniqueConstraint("device_id", "pin", name="uq_device_user_pin"),
    )

    device: Mapped["Device"] = relationship(back_populates="users")
    fingerprints: Mapped[List["Fingerprint"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    summaries: Mapped[List["AttendanceSummary"]] = relationship(back_populates="user")
    user_shifts: Mapped[List["UserShift"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    overtime_authorizations: Mapped[List["OvertimeAuthorization"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    break_overrides: Mapped[List["BreakScheduleOverride"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    incidents: Mapped[List["EmployeeIncident"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    vacation_initial_balance: Mapped[Optional["VacationInitialBalance"]] = relationship(
        "VacationInitialBalance",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )

    @property
    def nombre_completo(self) -> str:
        """Nombre para mostrar: nombre(s) y apellidos; si no hay, el del reloj; si no, el PIN."""
        nombre = " ".join(x for x in (self.nombres, self.apellido_paterno, self.apellido_materno) if x)
        return nombre or self.nombre_reloj or self.name or f"PIN {self.pin}"
