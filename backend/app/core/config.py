from datetime import date
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


_DEFAULT_SECRET = "09d25e094faa6ca2556c818166b7a9563b93f7099f6f0f4caa6cf63b88e8d3e7"
_DEFAULT_AES = "603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4"


class Settings(BaseSettings):
    ENVIRONMENT: str = Field(default="development", description="Entorno de ejecución")
    DEBUG: bool = Field(default=True, description="Modo depuración")
    PROJECT_NAME: str = Field(default="ADMS Reloj Checador", description="Nombre del proyecto")

    # Puertos y Red
    ADMS_SERVER_PORT: int = Field(default=8080, description="Puerto del proxy Nginx para ADMS")
    BACKEND_PORT: int = Field(default=8000, description="Puerto interno FastAPI")
    ADMS_DEFAULT_TIMEZONE: str = Field(default="America/Mexico_City", description="Zona horaria por defecto de terminales")

    # PostgreSQL
    POSTGRES_DB: str = Field(default="adms_db", description="Nombre de la base de datos")
    POSTGRES_USER: str = Field(default="adms_user", description="Usuario de PostgreSQL")
    POSTGRES_PASSWORD: str = Field(default="adms_secure_password_2026", description="Contraseña de PostgreSQL")
    POSTGRES_HOST: str = Field(default="db", description="Host de PostgreSQL")
    POSTGRES_PORT: int = Field(default=5432, description="Puerto de PostgreSQL")
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://adms_user:adms_secure_password_2026@db:5432/adms_db",
        description="URL asíncrona de conexión a PostgreSQL",
    )
    ADMS_RED_INTERNA: str = Field(
        default="172.28.0.0/16",
        description="Red interna de Docker. Una IP de aquí no es un reloj real: no se usa para amarrar IP fija.",
    )
    MIGRATION_DATABASE_URL: Optional[str] = Field(
        default=None,
        description="URL del DUEÑO de la base, solo para Alembic. La aplicación usa DATABASE_URL (rol sin privilegios).",
    )
    DATABASE_URL_SYNC: str = Field(
        default="postgresql://adms_user:adms_secure_password_2026@db:5432/adms_db",
        description="URL síncrona de PostgreSQL para Alembic",
    )

    # Redis y Celery
    REDIS_HOST: str = Field(default="redis", description="Host de Redis")
    REDIS_PORT: int = Field(default=6379, description="Puerto de Redis")
    REDIS_URL: str = Field(default="redis://redis:6379/0", description="URL de conexión a Redis")

    # Seguridad JWT
    SECRET_KEY: str = Field(
        default="09d25e094faa6ca2556c818166b7a9563b93f7099f6f0f4caa6cf63b88e8d3e7",
        description="Clave secreta para firma de tokens JWT",
    )
    ALGORITHM: str = Field(default="HS256", description="Algoritmo de firma JWT")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=43200, description="Expiración del token JWT en minutos (30 días)")

    # Criptografía Biometría (AES-256-GCM para Plantillas TMP)
    AES_SECRET_KEY: str = Field(
        default="603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4",
        description="Clave simétrica de 32 bytes (64 caracteres hex) para cifrar TMP",
    )

    # Doble verificación (Google Authenticator / TOTP)
    MFA_OBLIGATORIO_ADMIN: bool = Field(default=True, description="Administradores deben activar la doble verificación")
    MFA_EMISOR: str = Field(default="ADMS Airibuz", description="Nombre que muestra la app autenticadora")
    LOGIN_MAX_FALLIDOS: int = Field(default=5, description="Intentos fallidos antes de bloquear la cuenta")
    LOGIN_BLOQUEO_MINUTOS: int = Field(default=15, description="Minutos de bloqueo tras los intentos fallidos")

    # Usuario Administrador Inicial
    INITIAL_ADMIN_EMAIL: str = Field(default="admin@empresa.com", description="Email del admin inicial")
    INITIAL_ADMIN_PASSWORD: str = Field(default="PasswordSeguro123!", description="Password del admin inicial")
    # Control de Asistencia y Checadas
    ATTENDANCE_DEBOUNCE_SECONDS: int = Field(
        default=60,
        description="Umbral en segundos para descartar checadas duplicadas o rebotes biométricos consecutivos (AUD-001)",
    )

    # Sellado de tiempo RFC 3161 del registro electrónico de jornada (solo se envía un hash SHA-256)
    TSA_URLS: str = Field(
        default="https://freetsa.org/tsr,http://timestamp.digicert.com",
        description="Autoridades de sellado de tiempo RFC 3161, separadas por coma (se usa la primera que responda)",
    )
    REGISTRO_INICIO: date = Field(default=date(2027, 1, 4),
        description="Primer lunes en que cuentan los tiempos para nómina; antes no se puede activar el flujo")
    INTEGRITY_SEAL_HOUR: int = Field(default=0, description="Hora local (0-23) del sello diario de la bitácora")
    INTEGRITY_SEAL_MINUTE: int = Field(default=20, description="Minuto del sello diario de la bitácora")

    # Avisos operativos (reloj desconectado, respaldo, envío a nómina)
    ALERTA_RELOJ_MINUTOS: int = Field(default=15, description="Minutos sin reportarse para avisar que un reloj se desconectó")
    ALERTA_RESPALDO_HORAS: int = Field(default=26, description="Horas sin respaldo correcto para avisar")
    RESPALDOS_DIR: str = Field(default="/backups", description="Carpeta donde el servicio de respaldo deja ultimo_respaldo.json")
    # Correo opcional para los avisos; si SMTP_HOST está vacío solo se avisa en pantalla.
    SMTP_HOST: str = Field(default="")
    SMTP_PORT: int = Field(default=587)
    SMTP_USER: str = Field(default="")
    SMTP_PASSWORD: str = Field(default="")
    SMTP_FROM: str = Field(default="")
    SMTP_TLS: bool = Field(default=True, description="STARTTLS (puerto 587); para SSL directo usa el puerto 465")
    ALERTAS_EMAIL: str = Field(default="", description="Correos que reciben los avisos, separados por coma")
    CORS_ORIGINS: str = Field(default="*", description="Orígenes permitidos separados por coma; vacío = solo el mismo sitio")

    @property
    def es_produccion(self) -> bool:
        return self.ENVIRONMENT.strip().lower() in ("production", "produccion", "producción")

    def problemas_produccion(self) -> list:
        """Configuraciones inseguras que impiden arrancar en producción."""
        p = []
        if self.DEBUG:
            p.append("DEBUG=true (escribe datos personales y SQL en los logs)")
        if self.SECRET_KEY == _DEFAULT_SECRET or len(self.SECRET_KEY) < 32:
            p.append("SECRET_KEY es la de ejemplo o muy corta")
        if self.AES_SECRET_KEY == _DEFAULT_AES:
            p.append("AES_SECRET_KEY es la de ejemplo")
        if "adms_app" not in self.DATABASE_URL:
            p.append("DATABASE_URL no usa el rol sin privilegios adms_app")
        if self.CORS_ORIGINS.strip() == "*":
            p.append("CORS_ORIGINS='*' (debe ser vacío o el dominio)")
        return p

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )


settings = Settings()

if settings.es_produccion and settings.problemas_produccion():
    raise RuntimeError("Configuración insegura para producción: " + "; ".join(settings.problemas_produccion()))
