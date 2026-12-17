# Prompt para construir la integración ADMS ↔ Frappe

> **Actualización 17-dic-2026 — flujo y contrato vigentes (prevalecen sobre el prompt de abajo):**
> - Al **publicar** la semana (lunes) ADMS envía `prenomina.tiempos` + `prenomina.incidencias` (versión N, `periodo.estado = "publicado"`). Frappe las muestra pero **no paga** todavía.
> - Una corrección durante el plazo llega como versión N+1 con `reemplaza_version = N`.
> - Al **cerrar** (miércoles 09:00, o el siguiente día hábil si es festivo; un administrador puede extender el plazo) llega `prenomina.cierre` `{esquema, evento, periodo_id, version, documento_sha256, cerrada_en, periodo}`. Solo entonces la nómina toma la semana. ADMS no manda el cierre hasta que Frappe confirmó con 2xx los datos de esa versión.
> - Encabezado de tiempos/incidencias: `periodo_id`, `version`, `reemplaza_version`, `documento_sha256`, `periodo{…, estado, publicado_at, reclamaciones_hasta, cierre_programado}`. La lista es `empleados` (no `trabajadores`). Las incidencias van **dentro de cada empleado** (`empleados[].incidencias[]`). Cada checada es `{checada_id, hora, origen, sentido}` con `sentido` = código numérico del reloj.
> - Reclamaciones: solo mientras `periodo.estado == "publicado"` y antes de `periodo.reclamaciones_hasta` (no 15 días). Errores de ADMS: 409 `semana_no_publicada | semana_cerrada | plazo_vencido`, 422 `documento_no_coincide`.
> - `correccion.resuelta` usa `Idempotency-Key: correccion:<solicitud_id>:resuelta`.

Copia todo lo que está dentro del bloque y pégalo en el asistente o al desarrollador que trabaje en Frappe.

````text
Necesito que construyas en mi sistema de nómina (hecho en Frappe) una app llamada `adms_integration`
que reciba la pre-nómina semanal de mi reloj checador (sistema "ADMS") por webhooks firmados,
la guarde de forma auditable, la muestre al trabajador en su portal y aplique a nómina SOLO las
incidencias. Más adelante el trabajador podrá pedir correcciones desde Frappe (Fase 2).

CONTEXTO
- Empresa en México, 14 trabajadores, nómina SEMANAL de lunes a domingo.
- ADMS es la fuente de verdad del tiempo (registro electrónico de jornada, LFT/STPS). Frappe NO recalcula
  tiempos: solo los guarda, los muestra y convierte incidencias a dinero.
- Todos los tiempos vienen en MINUTOS ENTEROS. Fechas en hora de México (-06:00). dia_semana: 1=lunes … 7=domingo.

======================================================================
FASE 1 — RECEPCIÓN DE WEBHOOKS (ADMS → Frappe)
======================================================================

1) ENDPOINT
   `adms_integration.api.recibir`, POST, `@frappe.whitelist(allow_guest=True, methods=["POST"])`.
   URL final: https://<mi-frappe>/api/method/adms_integration.api.recibir
   La autenticación es la firma HMAC (no usar sesión). Límite de cuerpo: 10 MB.

2) CABECERAS QUE ENVÍA ADMS
   Content-Type: application/json; charset=utf-8
   X-ADMS-Event: prenomina.tiempos | prenomina.incidencias | ping
   X-ADMS-Delivery: <uuid de la entrega>
   X-ADMS-Timestamp: <segundos unix>
   X-ADMS-Signature: sha256=<hex>
   Idempotency-Key: <periodo_id>:<version>:<evento>      (no viene en "ping")

3) VERIFICACIÓN (en este orden, ANTES de parsear el JSON)
   - body = frappe.request.get_data()  (bytes crudos, sin modificar)
   - esperado = "sha256=" + HMAC_SHA256(secreto, ts_bytes + b"." + body).hexdigest()
   - comparar con hmac.compare_digest; rechazar si no coincide → HTTP 401
   - rechazar si |ahora - ts| > 300 s → HTTP 401
   - el secreto se guarda en un campo Password del DocType "ADMS Settings" (nunca en código ni en logs)
   - evento "ping": responder 200 {"ok": true} sin guardar nada más

4) IDEMPOTENCIA Y RESPUESTA
   - Si ya existe una "ADMS Recepcion" con ese Idempotency-Key → responder 200 {"ok": true, "duplicado": true}.
   - Guardar la recepción y responder 200 de inmediato; procesar con frappe.enqueue (cola "long").
   - ADMS reintenta si no recibe 2xx en 30 s (a los 1, 5, 15, 60, 180, 360, 720 y 1440 min).
   - Si la firma es válida pero el procesamiento falla, igual responder 200 y dejar la recepción en
     estatus "error" con el detalle, para corregir y reprocesar desde Frappe (botón "Reprocesar").

5) DOCTYPES
   a) ADMS Settings (Single):
      webhook_secret (Password), adms_base_url (Data), adms_api_key (Password, para Fase 2),
      tolerancia_timestamp_seg (Int, 300), tabla hija de mapeo concepto → componente de nómina
      (concepto Data, salary_component Link, aplica Check).
   b) ADMS Recepcion (registro inmutable, sin editar ni borrar, solo System Manager puede leer):
      idempotency_key (único), delivery_id, evento, periodo_id, version, reemplaza_version,
      documento_sha256, body_sha256 (sha256 del cuerpo crudo calculado por Frappe), cuerpo (Long Text/JSON,
      solo lectura), recibido_en, estatus (recibido | aplicado | reemplazado | error | requiere_ajuste), error.
   c) ADMS Semana: periodo_id (único), nombre, fecha_inicio, fecha_fin, version_vigente,
      documento_sha256, estatus.
   d) ADMS Tiempo Diario (de prenomina.tiempos), uno por trabajador y día:
      employee (Link), periodo_id, version, fecha, dia_semana, turno, estatus, tipo_incidencia,
      horario_programado (JSON: entrada, salida, tolerancia_minutos, comida{inicio,fin,minutos},
      descanso{inicio,fin,minutos}), entrada, salida,
      minutos_programados, minutos_laborados, minutos_comida, minutos_retardo, minutos_salida_anticipada,
      minutos_no_laborados, minutos_permiso_con_goce, minutos_extra_autorizados, minutos_extra_dobles,
      minutos_extra_triples, es_festivo, es_domingo, folio_imss, notas, alertas_legales (JSON),
      tabla hija Checadas (checada_id, hora, origen [dispositivo|manual], sentido),
      tabla hija Pausas (tipo [comida|descanso], salida, regreso, minutos, permitidos, exceso).
   e) ADMS Incidencia (de prenomina.incidencias), una por renglón:
      employee, periodo_id, version, fecha, concepto, clave_externa, nombre, tipo
      (deduccion | percepcion | informativo), unidad (minutos | dias | eventos), cantidad, referencia,
      vigente (Check), aplicada_en (link al documento de nómina que la usó).

6) EMPATAR TRABAJADORES
   - Agregar a Employee el campo personalizado `adms_pin` (Data, único).
   - Empatar por `pin` → Employee.adms_pin; si no hay, por `numero_trabajador` → Employee.employee_number.
   - Si no se encuentra, NO omitir en silencio: la recepción queda en "error" listando los PIN sin empatar.

7) VERSIONES (MUY IMPORTANTE)
   - version 1 llega con reemplaza_version = null.
   - Si RH reabre y vuelve a cerrar la semana en ADMS, llega version N con reemplaza_version = N-1.
     Hay que SUSTITUIR por completo lo de ese periodo_id: marcar lo anterior como no vigente
     (vigente=0, estatus "reemplazado") y cargar lo nuevo. NUNCA sumar versiones.
   - Si la versión anterior ya se usó en una nómina timbrada/cerrada, no tocar esa nómina:
     marcar "requiere_ajuste", notificar a RRHH y dejar que el ajuste se haga en la siguiente nómina.
   - Los dos eventos de una misma versión traen el mismo documento_sha256; guardar ambos ligados.

8) REGLAS DE DINERO (solo con prenomina.incidencias)
   - prenomina.tiempos es INFORMATIVO (detalle para el trabajador). No usar sus minutos para descontar:
     se descontaría dos veces.
   - Aplicar solo los conceptos con tipo "deduccion" o "percepcion" y con mapeo activo en ADMS Settings.
     Si usas Frappe HRMS, generar un "Additional Salary" por trabajador, concepto y semana (suma de la
     semana), con referencia a sus ADMS Incidencia; si es nómina propia, el equivalente.
   - Conceptos:
       TIEMPO_NO_LABORADO       deducción  minutos  (retardo fuera de tolerancia completo + salida anticipada)
       FALTA_INJUSTIFICADA      deducción  días
       PERMISO_SIN_GOCE         deducción  días
       INCAPACIDAD              deducción  días     (referencia = folio IMSS)
       HORAS_EXTRA_DOBLES       percepción minutos
       HORAS_EXTRA_TRIPLES      percepción minutos
       PRIMA_DOMINICAL          percepción días
       DESCANSO_LABORADO        percepción días
       FESTIVO_LABORADO         percepción días
       VACACIONES, PERMISO_CON_GOCE, FALTA_JUSTIFICADA, RETARDO, PERMISO_CON_GOCE_MINUTOS → informativos,
       NO mueven dinero. PERMISO_CON_GOCE_MINUTOS es tiempo PAGADO: no descontarlo.
   - Cálculo sugerido (que RRHH lo confirme y quede configurable):
       valor_minuto = salario_diario / minutos_programados de ese día (de ADMS Tiempo Diario)
       TIEMPO_NO_LABORADO = minutos × valor_minuto
       HORAS_EXTRA_DOBLES = minutos × valor_minuto × 2 ; TRIPLES = × 3
       FALTA / PERMISO_SIN_GOCE = días × salario_diario
       PRIMA_DOMINICAL = días × salario_diario × 0.25
       DESCANSO_LABORADO y FESTIVO_LABORADO = días × salario_diario × 2 (adicional al salario del día)
     Redondear a centavos solo al final de la suma semanal por concepto.

9) PORTAL DEL TRABAJADOR
   - Página "Mis tiempos" donde cada trabajador ve SOLO lo suyo (permiso por Employee.user_id):
     semana seleccionable; por día: horario programado, entrada, comida (salida/regreso), descanso
     (salida/regreso), salida, otras checadas, laborado, retardo, no laborado, extra, estatus; totales
     de la semana; incidencias que afectan su recibo; versión y documento_sha256 de la semana.
   - Formato de minutos como h:mm. Marcar checadas manuales con "*".

10) PRUEBAS QUE DEBEN PASAR
   - Firma inválida → 401. Timestamp viejo (>300 s) → 401. Ping → 200 sin registros.
   - Mismo Idempotency-Key dos veces → un solo registro, segunda respuesta "duplicado".
   - Versión 2 reemplaza a la 1: los totales de la semana son los de la 2, no la suma.
   - PIN sin empatar → recepción en "error" con la lista.
   - Una semana con TIEMPO_NO_LABORADO y con datos en tiempos genera UN solo descuento.
   - Incluye un script de prueba que firme un JSON de ejemplo con el secreto y lo envíe al endpoint.

======================================================================
FASE 2 — SOLICITUDES DE CORRECCIÓN (Frappe → ADMS)  [el lado de ADMS se construye en paralelo]
======================================================================

Objetivo: el trabajador, desde su portal, reclama una checada o un día; la solicitud viaja firmada a
ADMS con el hash de lo que reclama; RRHH la resuelve en ADMS; ADMS devuelve el resultado.

1) En el portal, botón "Solicitar corrección" en cada día de "Mis tiempos". Solo para días con
   fecha dentro de los últimos 15 días naturales. Campos: tipo (checada_faltante | checada_incorrecta |
   incidencia | otro), hora_propuesta (opcional), sentido_propuesto (entrada | salida | salida_comida |
   regreso_comida | salida_descanso | regreso_descanso, opcional), motivo (obligatorio, mín. 10 caracteres).

2) DocType "ADMS Solicitud Correccion": solicitud_id (uuid), employee, pin, fecha, tipo, hora_propuesta,
   sentido_propuesto, motivo, solicitado_por (usuario), solicitado_en, periodo_id, version,
   documento_sha256, checada_id (si reclama una checada concreta), folio_adms, estatus
   (borrador | enviada | recibida | aprobada | rechazada | error), resuelto_por, resuelto_en, comentario,
   resolucion_sha256. Inmutable una vez enviada.

3) Envío a ADMS: POST {adms_base_url}/api/v1/correcciones con JSON:
   {"esquema":"adms.correccion.v1","solicitud_id":"…","pin":"…","numero_trabajador":"…","fecha":"AAAA-MM-DD",
    "tipo":"…","hora_propuesta":"HH:MM"|null,"sentido_propuesto":"…"|null,"motivo":"…",
    "solicitado_por":"<nombre del trabajador>","solicitado_en":"<ISO-8601 -06:00>",
    "referencia":{"periodo_id":"…","version":N,"documento_sha256":"…","checada_id":"…"|null}}
   Cabeceras: Content-Type JSON, X-Frappe-Timestamp (unix), X-Frappe-Signature: sha256=HMAC_SHA256(
   secreto_correcciones, ts + "." + cuerpo_crudo), Idempotency-Key: solicitud_id.
   Usa un SEGUNDO secreto (campo Password "correcciones_secret" en ADMS Settings), distinto al de los webhooks.
   Respuesta esperada 202 {"folio": "…"} → guardar folio_adms y estatus "recibida". Reintentar con backoff
   si no hay 2xx.

4) Respuesta de ADMS: llegará al MISMO endpoint `recibir` con X-ADMS-Event: correccion.resuelta y cuerpo
   {"esquema":"adms.correccion.v1","solicitud_id":"…","folio":"…","estatus":"aprobada|rechazada",
    "resuelto_por":"…","resuelto_en":"…","comentario":"…","resolucion_sha256":"…",
    "nueva_version":N|null}
   Verificar firma igual que en la Fase 1, actualizar la solicitud y notificar al trabajador.
   Si hay nueva_version, la semana corregida llegará como prenomina.* versión N (regla de reemplazo).

ENTREGABLES
- App instalable con los DocTypes, el endpoint, el procesamiento en cola, la página del portal,
  permisos, pruebas y un README con: URL a configurar en ADMS, dónde poner los secretos y cómo reprocesar.
- No guardar secretos en el repositorio. No registrar cuerpos completos en los logs de error.
````

## Después, en ADMS

1. **Cumplimiento → Integración con nómina → Agregar destino:** la URL del endpoint, el mismo secreto que pusiste en *ADMS Settings* y los eventos `prenomina.tiempos` y `prenomina.incidencias`.
2. Pulsa **Probar**: Frappe debe responder 200 al `ping`.
3. En el catálogo de conceptos de ADMS, captura la `clave_externa` de cada concepto de tu nómina.
4. Cierra una semana de prueba y revisa en Frappe que llegue una sola vez y que no descuente dos veces.
