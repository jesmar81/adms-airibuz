# Desglose de Tareas Técnicas (Roadmap de Implementación)
## Sistema ADMS Reloj Checador (ZKTeco SilkFP-100TA)

Este documento contiene la planificación técnica detallada organizada por fases secuenciales. Cada tarea define responsable, precondiciones, archivos a intervenir, descripción técnica paso a paso y criterios de aceptación verificables.

---

## Matriz de Fases y Dependencias

```mermaid
flowchart LR
    Fase1["Fase 1: Infraestructura y Docker"] --> Fase2["Fase 2: DB y Modelos SQLAlchemy"]
    Fase2 --> Fase3["Fase 3: Motor ADMS SilkFP-100TA"]
    Fase3 --> Fase4["Fase 4: Celery y Lógica de Negocio"]
    Fase4 --> Fase5["Fase 5: REST API y WebSocket"]
    Fase5 --> Fase6["Fase 6: Frontend React 19"]
    Fase6 --> Fase7["Fase 7: Pruebas E2E e Integración"]
```

---

## Fase 1: Infraestructura Base y Entorno Docker

### TASK-P1-01: Configuración de Variables de Entorno y Git
- **Responsable:** DevOps / Backend Developer
- **Precondición:** Ninguna
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/.env.example`
  - `/home/jesus/proyectos/python/adms-airibuz/.gitignore`
- **Descripción:**
  - Crear archivo `.env.example` con configuraciones para:
    - PostgreSQL (`POSTGRES_DB=adms_db`, `POSTGRES_USER=adms_user`, `POSTGRES_PASSWORD`, `DATABASE_URL`)
    - Redis (`REDIS_URL=redis://redis:6379/0`)
    - JWT (`SECRET_KEY`, `ALGORITHM=HS256`, `ACCESS_TOKEN_EXPIRE_MINUTES=480`)
    - Criptografía Biometría (`AES_SECRET_KEY` de 32 bytes hex)
    - Configuración ADMS (`ADMS_DEFAULT_TIMEZONE=America/Mexico_City`, `ADMS_SERVER_PORT=8080`)
  - Crear `.gitignore` excluyendo `.env`, `__pycache__`, `node_modules`, `dist`, `.pytest_cache`, volúmenes de datos.
- **Criterio de Aceptación:**
  - Variables documentadas y con valores por defecto seguros para desarrollo local.

---

### TASK-P1-02: Definición de Dockerfiles y Docker Compose
- **Responsable:** DevOps
- **Precondición:** TASK-P1-01
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/docker-compose.yml`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/Dockerfile`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/Dockerfile.celery`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/Dockerfile`
  - `/home/jesus/proyectos/python/adms-airibuz/nginx/Dockerfile`
- **Descripción:**
  - Escribir `docker-compose.yml` orquestando los 6 servicios: `db` (Postgres 16 Alpine), `redis` (Redis 7.4 Alpine), `backend` (FastAPI con Uvicorn), `celery_worker`, `celery_beat`, `frontend` (Nginx sirviendo build Vite), `nginx` (Gateway en puerto 8080).
  - Multi-stage build para frontend (Node 22 -> Nginx Alpine).
  - Python 3.12 slim para backend y celery con dependencias de sistema necesarias para compilar drivers si hiciera falta (`gcc`, `libpq-dev`).
- **Criterio de Aceptación:**
  - `docker compose config` valida sintaxis sin errores.

---

### TASK-P1-03: Configuración de Nginx Reverse Proxy
- **Responsable:** DevOps
- **Precondición:** TASK-P1-02
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/nginx/nginx.conf`
  - `/home/jesus/proyectos/python/adms-airibuz/nginx/conf.d/adms.conf`
- **Descripción:**
  - Configurar Nginx escuchando en el puerto 8080.
  - Enrutamiento:
    - `/iclock/` -> backend:8000 con `client_max_body_size 50M`, `proxy_read_timeout 120s`.
    - `/api/` -> backend:8000.
    - `/api/v1/ws/` -> backend:8000 con soporte de WebSockets (`Upgrade $http_upgrade`, `Connection "Upgrade"`).
    - `/` -> frontend:80.
- **Criterio de Aceptación:**
  - Nginx inicia y enruta correctamente las solicitudes sin alterar encabezados requeridos por ADMS.

---

## Fase 2: Persistencia, Modelos SQLAlchemy 2.0 Async y Migraciones Alembic

### TASK-P2-01: Configuración de Conexión Async PostgreSQL y Motor Criptográfico
- **Responsable:** Backend Developer
- **Precondición:** TASK-P1-01
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/core/config.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/core/database.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/core/crypto.py`
- **Descripción:**
  - Implementar configuración con Pydantic Settings v2.
  - Crear motor asíncrono con `create_async_engine(settings.DATABASE_URL, pool_size=20, max_overflow=10)` y `async_sessionmaker(expire_on_commit=False)`.
  - Crear módulo criptográfico `crypto.py` con `encrypt_template(template_str: str) -> str` y `decrypt_template(encrypted_payload: str) -> str` usando AES-256-GCM con IV único por operación (almacenando `base64(iv + tag + ciphertext)`).
- **Criterio de Aceptación:**
  - Pruebas unitarias confirmando que una cadena `TMP` de prueba se cifra y descifra fielmente, fallando si la llave o el tag son adulterados.

---

### TASK-P2-02: Implementación de Modelos Declarativos SQLAlchemy 2.0
- **Responsable:** Backend Developer
- **Precondición:** TASK-P2-01
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/models/base.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/models/device.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/models/user.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/models/fingerprint.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/models/attendance.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/models/shift.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/models/summary.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/models/command.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/models/__init__.py`
- **Descripción:**
  - Implementar los 8 modelos exactamente como se definen en la sección 4 de `ARCHITECTURE.md`.
  - Asegurar índice único `uq_device_pin_punch_time` en `attendance_logs(device_id, pin, punch_time)`.
  - Asegurar índice único `uq_device_user_pin` en `biometric_users(device_id, pin)`.
  - Asegurar índice único `uq_user_fingerprint_fid` en `fingerprints(biometric_user_id, fid)`.
  - Asegurar índice único `uq_fecha_employee_pin` en `attendance_summaries(fecha, employee_pin)`.
- **Criterio de Aceptación:**
  - Todos los modelos se importan en `__init__.py` sin dependencias circulares ni errores de tipado SQLAlchemy Mapped.

---

### TASK-P2-03: Inicialización de Alembic y Primera Migración DDL
- **Responsable:** Backend Developer
- **Precondición:** TASK-P2-02
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/alembic.ini`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/alembic/env.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/alembic/versions/`
- **Descripción:**
  - Configurar `env.py` con `target_metadata = Base.metadata` y soporte para `asyncio` (`run_migrations_online`).
  - Generar migración inicial `alembic revision --autogenerate -m "initial_adms_schema"`.
  - Verificar creación de secuencias (`device_cmd_id_seq`), tipos ENUM (`device_status_enum`, `summary_status_enum`, `command_state_enum`) y todos los índices únicos y foráneos.
- **Criterio de Aceptación:**
  - Migración ejecuta limpiamente contra PostgreSQL creando las 8 tablas y sus constraints.

---

## Fase 3: Motor del Protocolo ADMS para ZKTeco SilkFP-100TA

### TASK-P3-01: Parser de Payloads Crudos ADMS (ATTLOG, OPERLOG, INFO)
- **Responsable:** Backend Developer
- **Precondición:** TASK-P2-02
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/adms/parser.py`
- **Descripción:**
  - Implementar `parse_attlog_line(line: str) -> Optional[AttendanceRecord]`:
    - Divide por `\t`. Extrae `pin`, `punch_time_raw`, `status`, `verify_mode`, `workcode`. Valida formato fecha `YYYY-MM-DD HH:MM:SS`.
  - Implementar `parse_operlog(body: str) -> Tuple[List[UserRecord], List[FingerprintRecord]]`:
    - Itera líneas. Identifica prefijo `USER` o `FP`.
    - Para `USER`: parsea `PIN`, `Name`, `Pri`, `Passwd`, `Card`, `Grp`, `TZ`, `Verify`.
    - Para `FP`: parsea `PIN`, `FID`, `Size`, `Valid`, `TMP`.
  - Implementar `parse_info_string(info_str: str) -> DeviceInfoRecord`:
    - Descompone `Ver 2.0.18-20151224,64,283,2976,192.168.1.211,10,-1,0,0,101`.
    - Extrae `pushver`, `user_count`, `fp_count`, `txn_count`, `ip_address`.
- **Criterio de Aceptación:**
  - Pruebas unitarias contra las líneas extraídas literalmente de `PROTOCOLO_ADMS_CRUDO.md` pasan al 100%.

---

### TASK-P3-02: Generador de Handshake y Sincronización de Zona Horaria
- **Responsable:** Backend Developer
- **Precondición:** TASK-P3-01
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/adms/handshake.py`
- **Descripción:**
  - Implementar función `build_handshake_response(sn: str, timezone_offset: str = "-06:00") -> Response`:
    - Genera body de configuración con directivas ADMS completas:
      `GET OPTION FROM: {sn}\nStamp=9999\nOpStamp=9999\nErrorDelay=30\nDelay=10\nTransTimes=00:00;14:05\nTransInterval=1\nTransFlag=TransData AttLog OpLog AttPhoto EnrollUser EnrollFP ChgUser ChgFP\nTimeZone={timezone_offset}\nSyncTime=1\nRealtime=1\nEncrypt=0\n`
    - Genera encabezado `Date: <RFC 1123 UTC>` para forzar hora de referencia.
    - Setea `Content-Type: text/plain; charset=utf-8`.
- **Criterio de Aceptación:**
  - La respuesta HTTP devuelta contiene exactamente las opciones requeridas por el SilkFP-100TA descritas en la sección 8 de `PROTOCOLO_ADMS_CRUDO.md`.

---

### TASK-P3-03: Router ADMS: Endpoints `/iclock/cdata` (Handshake, ATTLOG, OPERLOG)
- **Responsable:** Backend Developer
- **Precondición:** TASK-P3-01, TASK-P3-02
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/adms/router.py`
- **Descripción:**
  - Endpoint `GET /iclock/cdata`:
    - Captura query params: `SN`, `options`, `pushver`, `language`.
    - Registra/actualiza `devices` (`last_seen=now()`, `status='online'`).
    - Retorna `build_handshake_response(sn)`.
  - Endpoint `POST /iclock/cdata`:
    - Captura query params: `SN`, `table`, `Stamp`, `OpStamp`.
    - Si `table == "ATTLOG"`:
      - Lee body como texto.
      - Para cada línea parseada: convierte hora local del dispositivo a UTC.
      - Inserta en `attendance_logs` con `ON CONFLICT (device_id, pin, punch_time) DO NOTHING`.
      - Si insertada: publica en Redis `adms:events:attendance` y encola tarea Celery `process_punch`.
    - Si `table == "OPERLOG"`:
      - Parsea líneas `USER`: realiza upsert en `biometric_users`.
      - Parsea líneas `FP`: cifra `TMP` con AES-256-GCM y realiza upsert en `fingerprints`.
    - Retorna `Response(content="OK", media_type="text/plain")`.
- **Criterio de Aceptación:**
  - Inserciones duplicadas de `ATTLOG` responden `OK` sin arrojar error 500 y sin duplicar filas en base de datos (idempotencia demostrada).

---

### TASK-P3-04: Router ADMS: Sondeo de Comandos (`/iclock/getrequest`, `/iclock/devicecmd`)
- **Responsable:** Backend Developer
- **Precondición:** TASK-P3-03
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/adms/command_builder.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/adms/router.py`
- **Descripción:**
  - Endpoint `GET /iclock/getrequest`:
    - Si contiene param `INFO`: parsear telemetría y actualizar `devices(txn_count, fp_count, user_count, ip_address)`.
    - Actualizar `devices.last_seen = now()`.
    - Consultar en `device_commands` comando más antiguo con `state = 'pending'` para el `device_id`.
    - Si existe: marcar `state = 'sent'`, `sent_at = now()`, responder `C:<cmd_id>:<cmd_text>`.
    - Si no existe: responder `OK`.
  - Endpoint `POST /iclock/devicecmd`:
    - Parsea body `ID=<cmd_id>&Return=<return_code>&CMD=<cmd_name>`.
    - Busca comando por `cmd_id`: actualiza `return_code`, `confirmed_at = now()`, `state = 'confirmed'` (si Return==0) o `'failed'`.
    - Si comando fue `INFO`: parsear y actualizar hardware metadata en `devices`.
    - Responder `OK`.
- **Criterio de Aceptación:**
  - Encolar un comando en BD y comprobar que en el próximo `getrequest` se entrega en formato `C:<ID>:<CMD>`, y al recibir el `devicecmd` se marca como `confirmed`.

---

### TASK-P3-05: Suite de Pruebas Unitarias de Protocolo ADMS
- **Responsable:** Backend Developer
- **Precondición:** TASK-P3-04
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/tests/test_adms_parser.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/tests/test_adms_endpoints.py`
- **Descripción:**
  - Escribir tests con `pytest` y `httpx.AsyncClient` simulando las 118 transacciones reales observadas en `PROTOCOLO_ADMS_CRUDO.md`.
  - Probar handshake, lote ATTLOG individual y múltiple, lote OPERLOG con USER y FP (TMP cifrado), getrequest con INFO y respuesta a comandos.
- **Criterio de Aceptación:**
  - Todos los tests pasan con 100% de éxito.

---

## Fase 4: Motor de Tareas Asíncronas (Celery) y Lógica de Negocio

### TASK-P4-01: Configuración de Celery App y Broker Redis
- **Responsable:** Backend Developer
- **Precondición:** TASK-P2-01
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/core/redis.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/workers/celery_app.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/workers/schedulers.py`
- **Descripción:**
  - Inicializar cliente Redis asíncrono `redis.asyncio.Redis` para pub/sub.
  - Inicializar instancia Celery con `broker_url = settings.REDIS_URL`, `result_backend = settings.REDIS_URL`.
  - Configurar Celery Beat con tareas periódicas:
    - `device_monitor`: cada 60 segundos.
    - `daily_summary_calculator`: diario a las 00:05.
- **Criterio de Aceptación:**
  - Celery worker y Celery beat arrancan sin advertencias de configuración ni errores de conexión a Redis.

---

### TASK-P4-02: Tarea Asíncrona de Ingesta y Enriquecimiento de Checadas
- **Responsable:** Backend Developer
- **Precondición:** TASK-P4-01
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/workers/tasks/attendance_processor.py`
- **Descripción:**
  - Implementar tarea `process_punch(attendance_log_id: str)`:
    - Recupera registro de `attendance_logs`.
    - Asocia con `biometric_users` vía `pin` y `device_id`.
    - Si el usuario tiene turno asignado, evalúa si la checada actualiza la entrada o salida del resumen del día (`attendance_summaries`).
    - Marca `attendance_logs.processed = True`.
- **Criterio de Aceptación:**
  - Al insertarse un nuevo log, la tarea procesa el registro y actualiza el estado procesado en PostgreSQL.

---

### TASK-P4-03: Watchdog Periódico de Estado de Terminales
- **Responsable:** Backend Developer
- **Precondición:** TASK-P4-01
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/workers/tasks/device_monitor.py`
- **Descripción:**
  - Tarea periódica `check_device_heartbeats()`:
    - Ejecuta `UPDATE devices SET status = 'offline' WHERE status = 'online' AND (last_seen IS NULL OR last_seen < NOW() - INTERVAL '90 seconds')`.
    - Emite evento a Redis si algún reloj pasa a offline para notificar a la UI.
- **Criterio de Aceptación:**
  - Un dispositivo con última conexión mayor a 90 segundos cambia a `offline` automáticamente tras la ejecución del cron.

---

### TASK-P4-04: Motor de Consolidación de Asistencias, Turnos y Retardos
- **Responsable:** Backend Developer
- **Precondición:** TASK-P4-02
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/workers/tasks/summary_calculator.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/tests/test_attendance_summary.py`
- **Descripción:**
  - Implementar `calculate_daily_summary(fecha: date, employee_pin: Optional[str] = None)`:
    - Sigue el algoritmo detallado en la sección 6.1 de `ARCHITECTURE.md`.
    - Evalúa `hora_entrada + tolerancia_minutos` -> determina `retardo_minutos` y status `NORMAL` o `RETARDO`.
    - Evalúa falta si no hay marcas en día laboral -> `FALTA`.
    - Evalúa inconsistencias (solo entrada o solo salida) -> `INCIDENCIA`.
    - Realiza inserción/actualización idempotente en `attendance_summaries`.
  - Escribir pruebas unitarias cubriendo: checada puntual, retardo de 12 minutos, falta sin checadas, día libre sin checada, checada única incompleta.
- **Criterio de Aceptación:**
  - Todos los escenarios de negocio son clasificados correctamente en las pruebas unitarias.

---

## Fase 5: API REST Administrativa y Streaming en Tiempo Real

### TASK-P5-01: Autenticación JWT y Dependencias de Seguridad
- **Responsable:** Backend Developer
- **Precondición:** TASK-P2-01
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/core/security.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/schemas/auth.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/deps.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/v1/auth.py`
- **Descripción:**
  - Endpoints `POST /api/v1/auth/login` y `GET /api/v1/auth/me`.
  - Generación y verificación de tokens JWT con claims de usuario y expiración.
  - Dependencia `get_current_active_user` inyectable en todas las rutas protegidas.
- **Criterio de Aceptación:**
  - Login con credenciales válidas retorna token JWT utilizable en endpoints protegidos.

---

### TASK-P5-02: Endpoints de Gestión de Dispositivos y Comandos Remotos
- **Responsable:** Backend Developer
- **Precondición:** TASK-P5-01, TASK-P3-04
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/schemas/device.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/schemas/command.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/v1/devices.py`
- **Descripción:**
  - `GET /api/v1/devices`: Listado de terminales con estado, métricas y última conexión.
  - `PATCH /api/v1/devices/{id}`: Modificación de alias y timezone.
  - `POST /api/v1/devices/{id}/commands`: Encola comandos (`REBOOT`, `CHECK`, `CLEAR LOG`, `INFO`).
  - `GET /api/v1/devices/{id}/commands`: Historial de comandos enviados y sus estados de retorno.
- **Criterio de Aceptación:**
  - Comandos solicitados vía REST aparecen en cola `device_commands` y son servidos en el siguiente ciclo PUSH del dispositivo.

---

### TASK-P5-03: Endpoints de Personal y Enrolamiento Remoto
- **Responsable:** Backend Developer
- **Precondición:** TASK-P5-01, TASK-P3-04
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/schemas/user.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/v1/users.py`
- **Descripción:**
  - `GET /api/v1/users`: Listado paginado de usuarios biométricos, huellas enroladas (FIDs) y estado.
  - `POST /api/v1/users`: Alta de empleado. Genera comando `DATA UPDATE USERINFO` para propagar al reloj.
  - `DELETE /api/v1/users/{pin}`: Baja de empleado. Genera comando `DATA DELETE USERINFO PIN={pin}`.
  - `POST /api/v1/users/{pin}/enroll-fingerprint`: Solicita enrolamiento interactivo en el sensor del reloj (`ENROLL_FP PIN={pin} FID={fid} RETRY=3 OVERWRITE=1`).
- **Criterio de Aceptación:**
  - Al dar de alta un usuario o solicitar enrolamiento, se encolan las directivas PUSH correspondientes.

---

### TASK-P5-04: Endpoints de Turnos, Asignaciones y Reportes
- **Responsable:** Backend Developer
- **Precondición:** TASK-P5-01, TASK-P4-04
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/schemas/shift.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/schemas/summary.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/v1/shifts.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/v1/summaries.py`
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/v1/attendances.py`
- **Descripción:**
  - CRUD completo para `shifts` (horarios, tolerancias, días laborales).
  - Asignación de turno a empleado (`user_shifts`).
  - Consulta de logs crudos `GET /api/v1/attendances` con filtros por PIN, fecha y dispositivo.
  - Consulta de resúmenes `GET /api/v1/reports/summaries` con filtros por fecha, estado y empleado.
  - Recalculación manual `POST /api/v1/reports/recalculate`.
  - Exportación `GET /api/v1/reports/export` a formato CSV y Excel.
- **Criterio de Aceptación:**
  - Reportes exportables descargan datos consistentes con los resúmenes calculados.

---

### TASK-P5-05: WebSocket Broadcaster para Feed de Asistencias en Vivo
- **Responsable:** Backend Developer
- **Precondición:** TASK-P5-01, TASK-P4-01
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/app/api/v1/websocket.py`
- **Descripción:**
  - Endpoint `WebSocket /api/v1/ws/attendances`:
    - Valida token JWT recibido en query string o handshake.
    - Se suscribe al canal Redis `adms:events:attendance`.
    - Reenvía asíncronamente los mensajes a todos los clientes web conectados.
    - Gestión de desconexiones limpias y reconexión resiliente.
- **Criterio de Aceptación:**
  - Al publicar un evento de prueba en Redis, los clientes conectados al WebSocket reciben el JSON en menos de 100 ms.

---

## Fase 6: Frontend React 19 + Vite + Tailwind CSS + shadcn/ui

### TASK-P6-01: Inicialización de Proyecto Frontend y Componentes Base
- **Responsable:** Frontend Developer
- **Precondición:** TASK-P1-02
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/package.json`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/vite.config.ts`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/tailwind.config.ts`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/index.css`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/components/ui/`
- **Descripción:**
  - Configurar proyecto Vite con React 19, TypeScript, Tailwind CSS v4/v3 y Lucide React.
  - Instalar componentes de UI base (Button, Card, Dialog, Table, Badge, DropdownMenu, Tabs, Input, Select, Toast).
  - Crear layout principal responsive con Sidebar colapsable y Header de usuario.
- **Criterio de Aceptación:**
  - Aplicación compila y ejecuta con hot-reload sin advertencias de React 19.

---

### TASK-P6-02: Cliente HTTP API, Gestión de Estado y Autenticación
- **Responsable:** Frontend Developer
- **Precondición:** TASK-P6-01, TASK-P5-01
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/api/client.ts`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/api/auth.ts`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/hooks/useAuth.ts`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/pages/Login.tsx`
- **Descripción:**
  - Configurar Axios/Fetch con interceptor que adjunta `Authorization: Bearer <token>` y redirige al login en caso de 401.
  - Implementar pantalla de Login con validación de formularios y almacenamiento seguro del token (en memoria/cookie segura).
  - Rutas protegidas (`ProtectedRoute`) usando React Router.
- **Criterio de Aceptación:**
  - El usuario puede iniciar sesión, almacenar credenciales y acceder a las vistas protegidas.

---

### TASK-P6-03: Dashboard y Feed de Asistencia en Tiempo Real (WebSocket)
- **Responsable:** Frontend Developer
- **Precondición:** TASK-P6-02, TASK-P5-05
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/hooks/useWebSocket.ts`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/components/live/AttendanceCard.tsx`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/components/live/LiveFeed.tsx`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/pages/Dashboard.tsx`
- **Descripción:**
  - Implementar hook `useWebSocket` con autoreconexión y buffer de eventos.
  - Vista de Dashboard con:
    - Tarjetas métricas (Total de checadas hoy, empleados puntuales, retardos, faltas, relojes online/offline).
    - Feed vertical en vivo de checadas en tiempo real con animación de entrada (muestra nombre, hora local, foto/avatar genérico, tipo de checada).
- **Criterio de Aceptación:**
  - Cada evento transmitido por el WebSocket aparece al instante en la parte superior del feed sin recargar la página.

---

### TASK-P6-04: Módulo de Monitoreo de Dispositivos y Comandos
- **Responsable:** Frontend Developer
- **Precondición:** TASK-P6-02, TASK-P5-02
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/components/devices/DeviceTable.tsx`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/components/devices/DeviceCommandModal.tsx`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/pages/DevicesPage.tsx`
- **Descripción:**
  - Tabla de relojes checadores con estado online/offline visual (badge verde/rojo pulsante), IP, firmware, conteo de huellas y usuarios, último sondeo.
  - Modal de ejecución de comandos interactivo:
    - Botones de acción rápida: `Reiniciar Reloj`, `Auditar INFO`, `Sincronizar Hora`, `Limpiar Logs`.
    - Historial en vivo del estado del comando (`Pendiente` -> `Enviado` -> `Confirmado / Return=0`).
- **Criterio de Aceptación:**
  - Un administrador puede lanzar el comando de reinicio o auditoría y ver cómo progresa su estado hasta la confirmación.

---

### TASK-P6-05: Módulo de Personal, Turnos y Enrolamiento Remoto Asistido
- **Responsable:** Frontend Developer
- **Precondición:** TASK-P6-02, TASK-P5-03, TASK-P5-04
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/pages/UsersPage.tsx`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/components/users/UserEnrollModal.tsx`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/pages/ShiftsPage.tsx`
- **Descripción:**
  - Gestión de empleados: tabla de usuarios con buscador por nombre o PIN, botón de alta rápida y asignación de turno.
  - Modal de Enrolamiento Biométrico:
    - Selector visual de dedo (manos izquierda y derecha con números FID 0 a 9).
    - Indicador de estado para enrolamiento remoto con instrucciones: "Acérquese al reloj checador y coloque el dedo en el sensor 3 veces".
    - Polling o notificación en vivo cuando el reloj sube la plantilla por OPERLOG.
  - Pantalla de configuración de Turnos (horarios de entrada, salida, tolerancia y días laborales).
- **Criterio de Aceptación:**
  - Flujo visual claro para enrolar una huella en el SilkFP-100TA de forma 100% remota desde la interfaz web.

---

### TASK-P6-06: Módulo de Reportes, Filtros y Exportación de Asistencias
- **Responsable:** Frontend Developer
- **Precondición:** TASK-P6-02, TASK-P5-04
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/components/reports/SummaryFilter.tsx`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/components/reports/SummaryTable.tsx`
  - `/home/jesus/proyectos/python/adms-airibuz/frontend/src/pages/ReportsPage.tsx`
- **Descripción:**
  - Tabla de resúmenes de asistencia con badges de estado (`Puntual`, `Retardo`, `Falta`, `Incidencia`).
  - Filtros por rango de fechas (selector de fecha dual), empleado (autocompletado) y estado.
  - Botón de recalcular asistencia para corregir retroactivamente fechas modificadas.
  - Botones de exportación a CSV y Excel con descarga directa en el navegador.
- **Criterio de Aceptación:**
  - El usuario puede filtrar el reporte de asistencia por rango y descargar el archivo XLSX/CSV con las columnas calculadas.

---

## Fase 7: Verificación Integral E2E, Idempotencia y Certificación SilkFP-100TA

### TASK-P7-01: Prueba de Carga e Idempotencia con Inyección de Backlog de Tráfico Real
- **Responsable:** Backend Developer & DevOps
- **Precondición:** Fases 1 a 5 completas
- **Archivos:**
  - `/home/jesus/proyectos/python/adms-airibuz/backend/tests/test_e2e_playback.py`
- **Descripción:**
  - Escribir script de reproducción que simule el envío de las 2,976 checadas históricas observadas en `capture.log`.
  - Enviar el mismo lote 3 veces consecutivas para verificar que:
    1. El servidor responde HTTP 200 `OK` a todas las peticiones sin retardos.
    2. En `attendance_logs` solo existen exactamente las marcas únicas.
    3. Ningún registro se duplica ni causa error de constraint no controlado.
- **Criterio de Aceptación:**
  - Cero duplicados en base de datos; tiempo de procesamiento del lote < 5 segundos.

---

### TASK-P7-02: Verificación en Vivo con Terminal ZKTeco SilkFP-100TA
- **Responsable:** Arquitecto de Software & Backend Developer
- **Precondición:** Entorno Docker desplegado en red local
- **Descripción:**
  - Conectar el terminal físico `192.168.1.211` al servidor `192.168.1.75:8080`.
  - Monitorear logs de Nginx y FastAPI.
  - Realizar checada con PIN 27 (Jesus Marcos Ramirez).
  - Verificar:
    1. Registro recibido y guardado con fecha local correcta (respetando `-06:00`).
    2. Notificación en vivo reflejada en la interfaz de React 19 mediante WebSocket.
    3. Resumen diario generado en `attendance_summaries`.
    4. Comando de reinicio o alta ejecutado y confirmado con `Return=0`.
- **Criterio de Aceptación:**
  - Certificación completa de extremo a extremo con el hardware real.
