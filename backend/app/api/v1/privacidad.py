"""Aviso de privacidad y consentimiento para la huella (LFPDPPP 2025)."""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permission
from app.api.v1.prenomina import get_company_data
from app.core.hoy import hoy_mx
from app.models.privacy_consent import PrivacyConsent
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.services import privacy as svc

router = APIRouter(prefix="/privacidad", tags=["Privacidad de datos"])


def _pdf(content: bytes, name: str) -> Response:
    return Response(content=content, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}"'})


async def _personas(db: AsyncSession, pins: Optional[List[str]] = None) -> List[BiometricUser]:
    """Un renglón por persona (el trabajador tiene uno por reloj)."""
    stmt = select(BiometricUser).where(BiometricUser.is_active.is_(True)).order_by(BiometricUser.pin, BiometricUser.created_at)
    if pins:
        stmt = stmt.where(BiometricUser.pin.in_(pins))
    vistos, out = set(), []
    for u in (await db.execute(stmt)).scalars().all():
        if u.pin not in vistos:
            vistos.add(u.pin)
            out.append(u)
    return sorted(out, key=lambda u: (len(u.pin), u.pin))


@router.get("/aviso")
async def aviso_info(db: AsyncSession = Depends(get_db),
                     _: UserProfile = Depends(require_permission("employees", "read"))):
    company = await get_company_data(db)
    faltan = [k for k in ("empresa_nombre", "centro_domicilio", "privacidad_correo") if not company.get(k)]
    return {"version": svc.AVISO_VERSION, "sha256": svc.aviso_hash(company), "datos_faltantes": faltan,
            "secciones": [{"titulo": t, "parrafos": ps} for t, ps in svc.aviso_secciones(company)]}


@router.get("/aviso.pdf")
async def aviso_pdf(db: AsyncSession = Depends(get_db),
                    _: UserProfile = Depends(require_permission("employees", "read"))):
    return _pdf(svc.build_pdf(await get_company_data(db)), f"aviso_privacidad_{svc.AVISO_VERSION}.pdf")


@router.get("/formatos.pdf")
async def consent_forms_pdf(
    pin: Optional[List[str]] = Query(None, description="PIN(es); vacío = todos los activos sin consentimiento vigente"),
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("employees", "read")),
):
    """Aviso + formato de consentimiento, uno por trabajador, para imprimir y firmar."""
    personas = await _personas(db, pin)
    if not pin:
        est = await svc.estados(db)
        personas = [u for u in personas if est.get(u.pin) is None or est[u.pin].estado != "otorgado"
                    or est[u.pin].aviso_version != svc.AVISO_VERSION]
    if not personas:
        raise HTTPException(status_code=404, detail="No hay trabajadores pendientes de firmar.")
    return _pdf(svc.build_pdf(await get_company_data(db), personas), "consentimientos_huella.pdf")


@router.get("/estado")
async def consent_status(db: AsyncSession = Depends(get_db),
                         _: UserProfile = Depends(require_permission("employees", "read"))):
    est = await svc.estados(db)
    personas = await _personas(db)
    filas = [{"pin": u.pin, "nombre": u.nombre_reloj or u.name, **(est.get(u.pin) or svc._estado_de(None)).as_dict()}
             for u in personas]
    return {"aviso_version": svc.AVISO_VERSION, "total": len(filas),
            "otorgados": sum(f["estado"] == "otorgado" for f in filas),
            "pendientes": sum(f["estado"] != "otorgado" for f in filas), "trabajadores": filas}


@router.get("/consentimientos/{pin}")
async def consent_history(pin: str, db: AsyncSession = Depends(get_db),
                          _: UserProfile = Depends(require_permission("employees", "read"))):
    rows = (await db.execute(select(PrivacyConsent).where(PrivacyConsent.pin == pin)
                             .order_by(PrivacyConsent.capturado_at.desc()))).scalars().all()
    return {"estado": (await svc.estado(db, pin)).as_dict(), "historial": [svc.out(c) for c in rows]}


class ConsentIn(BaseModel):
    pin: str = Field(..., max_length=30)
    tipo: str = Field(..., pattern="^(otorgado|revocado)$")
    biometrico_reloj: bool = False
    huella_documentos: bool = False
    fecha_firma: date
    observaciones: Optional[str] = Field(None, max_length=1000)


@router.post("/consentimientos", status_code=201)
async def register_consent(payload: ConsentIn, db: AsyncSession = Depends(get_db),
                           current_user: UserProfile = Depends(require_permission("employees", "update"))):
    """Captura el acuse de recibo y conformidad firmado. No hay revocación: los usos de la huella son necesarios para el registro de jornada."""
    try:
        res = await svc.registrar(db, pin=payload.pin, tipo=payload.tipo, biometrico_reloj=payload.biometrico_reloj,
                                  huella_documentos=payload.huella_documentos, fecha_firma=payload.fecha_firma,
                                  observaciones=payload.observaciones, actor=current_user.full_name or current_user.username,
                                  company=await get_company_data(db), hoy=hoy_mx())
    except svc.PrivacyError as e:
        await db.rollback()
        raise HTTPException(status_code=e.status, detail=e.mensaje)
    await db.commit()
    return res
