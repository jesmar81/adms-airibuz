# Integración de la pre-nómina con el sistema de nómina (Frappe)

Cuando se **cierra** una semana en ADMS, el sistema:

1. recalcula todos los días de la semana,
2. congela una **versión inmutable** del documento con su huella SHA-256,
3. envía **dos webhooks** firmados a cada destino configurado (Cumplimiento → Integración con nómina).

| Evento | Para qué sirve |
|---|---|
| `prenomina.tiempos` | La semana completa por trabajador: horario programado, checadas, minutos laborados, retardos, salidas anticipadas, extra. Es lo que el trabajador consulta en su portal de nómina. |
| `prenomina.incidencias` | Solo lo que **mueve dinero**: descuentos (tiempo no laborado, faltas, permisos sin goce, incapacidades) y pagos (horas extra dobles y triples, prima dominical, descanso o festivo laborado). |

Los dos eventos de una misma versión llevan el mismo `documento_sha256`.

## Petición HTTP

```
POST <url configurada>
Content-Type: application/json; charset=utf-8
X-ADMS-Event: prenomina.incidencias
X-ADMS-Delivery: 2a5b8de4-...            (id único de la entrega)
X-ADMS-Timestamp: 1797367483             (segundos unix)
X-ADMS-Signature: sha256=<hex>
Idempotency-Key: <periodo_id>:<version>:<evento>
Authorization: token api_key:api_secret  (si se configuró como cabecera extra)
```

- **Respuesta esperada:** cualquier 2xx. Cualquier otra respuesta o un timeout de 30 s se reintenta a los 1, 5, 15, 60, 180, 360, 720 y 1440 minutos. Después del último intento la entrega queda en `error` y se puede reenviar desde ADMS.
- **Idempotencia:** el mismo `Idempotency-Key` puede llegar más de una vez, por reintentos o reenvío manual. Si ya lo procesaste, responde 200 sin volver a aplicarlo.
- **Botón «Probar»:** manda un evento `ping` con la misma firma.

## Verificación de la firma (obligatoria)

`firma = HMAC-SHA256(secreto, "<X-ADMS-Timestamp>.<cuerpo crudo>")`

El cuerpo se firma tal como llega, byte por byte. Verifica la firma **antes** de parsear el JSON y rechaza timestamps con más de 5 minutos de diferencia.

Ejemplo de endpoint en una app de Frappe:

```python
# adms_integration/api.py
import hashlib, hmac, json, time
import frappe

@frappe.whitelist(allow_guest=True, methods=["POST"])
def recibir():
    req = frappe.request
    body = req.get_data()                      # bytes crudos
    ts = req.headers.get("X-ADMS-Timestamp", "")
    sig = req.headers.get("X-ADMS-Signature", "")
    secret = frappe.conf.get("adms_webhook_secret").encode()

    expected = "sha256=" + hmac.new(secret, ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig) or abs(time.time() - int(ts or 0)) > 300:
        frappe.throw("Firma inválida", frappe.AuthenticationError)

    key = req.headers.get("Idempotency-Key")
    if frappe.db.exists("ADMS Recepcion", {"idempotency_key": key}):
        return {"ok": True, "duplicado": True}

    data = json.loads(body)
    evento = req.headers.get("X-ADMS-Event")
    # ... guardar `data` y aplicar según `evento` y `data["reemplaza_version"]` ...
    frappe.get_doc({"doctype": "ADMS Recepcion", "idempotency_key": key, "evento": evento,
                    "documento_sha256": data.get("documento_sha256")}).insert(ignore_permissions=True)
    frappe.db.commit()
    return {"ok": True}
```

URL a configurar en ADMS: `https://<tu-frappe>/api/method/adms_integration.api.recibir`. Con `allow_guest=True` la firma HMAC es la autenticación. Si prefieres el token de Frappe, quita `allow_guest`, agrega la cabecera `Authorization: token api_key:api_secret` en ADMS y verifica la firma de todos modos.

## Versiones y correcciones

- La primera vez que se cierra una semana se genera la `version: 1` con `reemplaza_version: null`.
- Si RH reabre la semana (requiere un motivo) y la vuelve a cerrar, llega la `version: 2` con `reemplaza_version: 1`. **Debes sustituir por completo** lo recibido de la versión anterior de ese `periodo.id`; no sumes las dos.
- Las versiones anteriores nunca se modifican. Se pueden consultar en `GET /api/v1/payroll-periods/{id}/versiones/{n}`.

## Esquema `adms.prenomina.v1`

Todos los tiempos son **minutos enteros**. Las fechas usan la hora local de México (`-06:00`).

### Común a los dos eventos

```json
{
  "esquema": "adms.prenomina.v1",
  "evento": "prenomina.incidencias",
  "documento_sha256": "1a3a6729…",
  "reemplaza_version": null,
  "periodo": {"id": "392caf2a-…", "nombre": "Semana 2026-12-07 al 2026-12-13", "tipo": "semanal",
              "fecha_inicio": "2026-12-07", "fecha_fin": "2026-12-13", "version": 1, "dia_inicio_semana": 1},
  "reglas": {"tolerancia": "...", "tiempo_no_laborado": "...", "horas_extra": "...", "unidad_tiempo": "minutos"},
  "empleados": [ ... ]
}
```

### `prenomina.incidencias`

Cada empleado trae `pin`, `numero_trabajador`, `nombre`, `rfc`, `curp`, `nss` y:

```json
"incidencias": [
  {"fecha": "2026-12-08", "concepto": "TIEMPO_NO_LABORADO", "clave_externa": "DED-TNL", "nombre": "...",
   "tipo": "deduccion", "unidad": "minutos", "cantidad": 20, "referencia": null},
  {"fecha": "2026-12-09", "concepto": "FALTA_INJUSTIFICADA", "tipo": "deduccion", "unidad": "dias", "cantidad": 1},
  {"fecha": "2026-12-11", "concepto": "HORAS_EXTRA_DOBLES", "tipo": "percepcion", "unidad": "minutos", "cantidad": 120}
],
"resumen_incidencias": [{"concepto": "TIEMPO_NO_LABORADO", "cantidad": 46, ...}, ...]
```

Además viene el catálogo `conceptos`. `clave_externa` es la clave que se captura en ADMS para cada concepto de tu nómina.

| Concepto | Tipo | Unidad | Cuándo se genera |
|---|---|---|---|
| `TIEMPO_NO_LABORADO` | deducción | minutos | Retardo fuera de tolerancia (el retraso **completo**) más la salida anticipada, menos el tiempo repuesto autorizado. |
| `FALTA_INJUSTIFICADA` | deducción | días | Día laboral sin checadas y sin justificación. |
| `PERMISO_SIN_GOCE` | deducción | días | Permiso sin goce. |
| `INCAPACIDAD` | deducción | días | Incapacidad del IMSS (`referencia` = folio). |
| `HORAS_EXTRA_DOBLES` / `HORAS_EXTRA_TRIPLES` | percepción | minutos | Extra **autorizado**, clasificado por semana según los arts. 66 y 68 de la LFT. |
| `PRIMA_DOMINICAL` | percepción | días | Domingo laborado. |
| `DESCANSO_LABORADO` / `FESTIVO_LABORADO` | percepción | días | Arts. 73 y 75 de la LFT. |
| `VACACIONES`, `PERMISO_CON_GOCE`, `FALTA_JUSTIFICADA`, `RETARDO` | informativo | días/eventos | No mueven dinero; sirven de soporte. |
| `PERMISO_CON_GOCE_MINUTOS` | informativo | minutos | Parte del día cubierta por un permiso con goce ("Terminar jornada" con goce). Ya NO está en `TIEMPO_NO_LABORADO`: no la descuentes. |

**Importante:** los descuentos y pagos se aplican **solo** con las incidencias; `prenomina.tiempos` es el detalle de la jornada para mostrarlo al trabajador.

### `prenomina.tiempos`

Cada empleado trae `totales` (minutos programados, laborados, no laborados, extra dobles y triples, faltas, retardos) y `dias[]`. Cada día incluye:

- `fecha`, `dia_semana`, `turno`, `horario_programado` (`entrada`, `salida`, `tolerancia_minutos`)
- `entrada`, `salida`, `checadas[]` (`hora`, `origen`: `dispositivo`/`manual`, `sentido`)
- `minutos_programados`, `minutos_laborados`, `minutos_retardo`, `minutos_salida_anticipada`, `minutos_no_laborados`, `minutos_permiso_con_goce`
- `minutos_extra_autorizados`, `minutos_extra_dobles`, `minutos_extra_triples`
- `estatus` (`normal`, `retardo`, `incidencia`, `falta`, `justificado`, `dia_libre`, `festivo`…), `tipo_incidencia`, `alertas_legales[]`

Además trae `limites_legales`: los topes de la semana que se aplicaron, como la jornada máxima de 48/46/44/42/40 h.

## Consulta por API (alternativa o conciliación)

El sistema de nómina también puede **jalar** los datos con un usuario o llave de ADMS con permiso `payroll:export`:

```
GET /api/v1/payroll-periods/{id}/prenomina?evento=prenomina.incidencias[&version=n]
```

Devuelve exactamente el mismo cuerpo que el webhook.
