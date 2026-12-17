"""
Crea (o actualiza) el superadministrador de una instalación nueva y elimina la cuenta de ejemplo
admin@empresa.com que siembra la migración 0015.

    docker compose -f docker-compose.prod.yml exec backend python scripts/crear_admin.py

Pide correo, nombre y contraseña (no se muestran ni se guardan en el historial). En el primer inicio de sesión
el sistema obliga a configurar Google Authenticator.
"""
import asyncio
import getpass
import sys
import uuid

from sqlalchemy import delete, select

from app.core.database import AsyncSessionLocal
from app.core.security import get_password_hash, validate_password_strength
from app.models.user_profile import UserProfileModel
from app.services import mfa

EJEMPLO = "admin@empresa.com"


def preguntar() -> tuple:
    correo = input("Correo del administrador: ").strip().lower()
    if "@" not in correo or correo == EJEMPLO:
        sys.exit("Escribe un correo real (no admin@empresa.com).")
    nombre = input("Nombre completo: ").strip() or correo
    while True:
        clave = getpass.getpass("Contraseña (mín. 12 caracteres, mayúsculas, minúsculas y números): ")
        ok, motivo = validate_password_strength(clave)
        if ok and len(clave) < 12:
            ok, motivo = False, "Usa al menos 12 caracteres."
        if not ok:
            print(motivo)
            continue
        if getpass.getpass("Repite la contraseña: ") != clave:
            print("No coinciden.")
            continue
        return correo, nombre, clave


async def main() -> None:
    correo, nombre, clave = preguntar()
    async with AsyncSessionLocal() as db:
        u = (await db.execute(select(UserProfileModel).where(UserProfileModel.username == correo))).scalar_one_or_none()
        if u is None:
            u = UserProfileModel(id=uuid.uuid4(), username=correo)
            db.add(u)
        u.full_name = nombre
        u.role = "superadmin"
        u.is_superadmin = True
        u.can_view_sensitive = True
        u.is_active = True
        u.hashed_password = get_password_hash(clave)
        mfa.desactivar(u)          # configurará Google Authenticator en su primer inicio de sesión
        mfa.registrar_exito(u)
        borrados = (await db.execute(delete(UserProfileModel).where(UserProfileModel.username == EJEMPLO))).rowcount
        await db.commit()
    print(f"Listo: {correo} es superadministrador.")
    if borrados:
        print(f"Se eliminó la cuenta de ejemplo {EJEMPLO}.")
    print("Al entrar por primera vez te pedirá escanear el código QR con Google Authenticator.")


if __name__ == "__main__":
    asyncio.run(main())
