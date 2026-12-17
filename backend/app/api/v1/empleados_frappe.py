"""
Trabajadores enviados por Frappe (RRHH) → ADMS.

POST /api/v1/empleados  firmado con HMAC-SHA256 (X-Frappe-Timestamp, X-Frappe-Signature: sha256=…)
sobre `timestamp + "." + cuerpo`, con un secreto propio (distinto al de webhooks y reclamaciones).
Es idempotente: reenviar el mismo trabajador responde "sin_cambios".
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permission
from app.core.hoy import hoy_mx
from app.schemas.auth import UserProfile
from app.services import frappe_employees as svc
from app.services.app_settings import get_setting, set_setting
from app.services.corrections import verify_signature
from app.services.webhooks import decrypt_secret, encrypt_secret

router = APIRouter(tags=["Trabajadores desde Frappe"])

MAX_BODY = 2 * 1024 * 1024


def _err(code: int, codigo: str, mensaje: str, errores=None) -> JSONResponse:
    content = {"ok": False, "error": codigo, "mensaje": mensaje}
    if errores:
        content["errores"] = errores
    return JSONResponse(status_code=code, content=content)


class SecretIn(BaseModel):
    secreto: str = Field(..., min_length=16, max_length=200)


@router.put("/empleados/secreto")
async def put_employees_secret(payload: SecretIn, db: AsyncSession = Depends(get_db),
                               current_user: UserProfile = Depends(require_permission("employees", "update"))):
    """Secreto HMAC con el que Frappe firma el envío de trabajadores."""
    if current_user.role not in ("admin", "superadmin") and not getattr(current_user, "is_superadmin", False):
        raise HTTPException(status_code=403, detail="Solo un administrador cambia el secreto.")
    await set_setting(db, svc.KEY_SECRET, encrypt_secret(payload.secreto), current_user.full_name or current_user.username)
    await db.commit()
    return {"ok": True}


@router.get("/empleados/secreto")
async def get_employees_secret_status(db: AsyncSession = Depends(get_db),
                                      current_user: UserProfile = Depends(require_permission("employees", "read"))):
    return {"configurado": bool(await get_setting(db, svc.KEY_SECRET, None))}


@router.post("/empleados")
async def receive_employees(request: Request, db: AsyncSession = Depends(get_db)):
    enc = await get_setting(db, svc.KEY_SECRET, None)
    secret = decrypt_secret(enc) if enc else None
    if not secret:
        return _err(503, "no_configurado", "ADMS aún no tiene el secreto para recibir trabajadores.")
    body = await request.body()
    if len(body) > MAX_BODY:
        return _err(413, "muy_grande", "Cuerpo demasiado grande.")
    if not verify_signature(secret, request.headers.get("X-Frappe-Timestamp", ""), body,
                            request.headers.get("X-Frappe-Signature", "")):
        return _err(401, "firma_invalida", "Firma o marca de tiempo inválida.")
    try:
        data = json.loads(body)
    except ValueError:
        return _err(422, "datos_invalidos", "El cuerpo no es JSON válido.")
    if not isinstance(data, dict):
        return _err(422, "datos_invalidos", "Se esperaba un objeto JSON.")

    hoy = hoy_mx()
    esquema = data.get("esquema")

    if esquema == svc.SCHEMA_ONE:
        try:
            e = svc.EmpleadoFrappe.model_validate(data)
        except ValidationError as ex:
            return _err(422, "datos_invalidos", str(ex)[:1000])
        try:
            res = await svc.procesar(db, e, hoy)
        except svc.Rechazo as r:
            await db.rollback()
            return _err(r.status, r.codigo, r.mensaje, r.errores)
        await db.commit()
        return res

    if esquema == svc.SCHEMA_BULK:
        if data.get("evento") != "empleados.sincronizar" or not isinstance(data.get("empleados"), list):
            return _err(422, "datos_invalidos", "Se esperaba evento 'empleados.sincronizar' con la lista 'empleados'.")
        items = data["empleados"]
        if not items or len(items) > svc.MAX_BULK:
            return _err(422, "datos_invalidos", f"La lista debe tener entre 1 y {svc.MAX_BULK} trabajadores.")
        resultados = []
        for i, item in enumerate(items):
            emp_id = item.get("empleado_id") if isinstance(item, dict) else None
            try:
                e = svc.EmpleadoFrappe.model_validate(item)
            except ValidationError as ex:
                resultados.append({"ok": False, "indice": i, "empleado_id": emp_id, "status": 422,
                                   "error": "datos_invalidos", "mensaje": str(ex)[:500]})
                continue
            sp = await db.begin_nested()
            try:
                res = await svc.procesar(db, e, hoy)
                await sp.commit()
                resultados.append({"indice": i, **res})
            except svc.Rechazo as r:
                await sp.rollback()
                resultados.append({"ok": False, "indice": i, "empleado_id": e.empleado_id, "status": r.status,
                                   "error": r.codigo, "mensaje": r.mensaje, "errores": r.errores})
        await db.commit()
        cuenta = lambda a: sum(1 for x in resultados if x.get("accion") == a)  # noqa: E731
        return {"ok": all(x.get("ok") for x in resultados), "total": len(resultados),
                "creados": cuenta("creado"), "actualizados": cuenta("actualizado"), "bajas": cuenta("baja"),
                "sin_cambios": cuenta("sin_cambios"), "errores": sum(1 for x in resultados if not x.get("ok")),
                "resultados": resultados}

    return _err(422, "esquema", f"Esquema esperado: {svc.SCHEMA_ONE} o {svc.SCHEMA_BULK}")
