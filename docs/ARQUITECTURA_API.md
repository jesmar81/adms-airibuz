# Especificación Técnica de Arquitectura y Catálogo de APIs
## Sistema ADMS Reloj Checador — ZKTeco SilkFP-100TA Gateway

Este documento describe formalmente la arquitectura interna, la especificación de endpoints del protocolo crudo ZKTeco ADMS/PUSH, la suite de endpoints REST API v1, el canal reactivo de WebSockets y los mecanismos de seguridad criptográfica e idempotencia del sistema.

---

## Contenido

1. [Arquitectura de Integración y Flujo de Datos](#1-arquitectura-de-integración-y-flujo-de-datos)
2. [Protocolo Crudo ZKTeco ADMS / PUSH (Capa de Hardware)](#2-protocolo-crudo-zkteco-adms--push-capa-de-hardware)
3. [Catálogo de Endpoints REST API v1](#3-catálogo-de-endpoints-rest-api-v1)
4. [Canal de Telemetría WebSocket en Tiempo Real](#4-canal-de-telemetría-websocket-en-tiempo-real)
5. [Criptografía y Protección de Datos Biométricos (AES-256-GCM)](#5-criptografía-y-protección-de-datos-biométricos-aes-256-gcm)
6. [Mecanismo de Idempotencia Estricta e Integridad Transaccional](#6-mecanismo-de-idempotencia-estricta-e-integridad-transaccional)

---

## 1. Arquitectura de Integración y Flujo de Datos

El sistema implementa una arquitectura orientada a servicios desacoplados mediante contenedores Docker:

```mermaid
sequenceDiagram
    autonumber
    actor Empleado
    participant Terminal as SilkFP-100TA (ADMS)
    participant Nginx as Nginx Gateway (:8080)
    participant FastAPI as FastAPI Core (:8000)
    participant Redis as Redis 7 Pub/Sub
    participant Postgres as PostgreSQL 16
    participant Celery as Celery Worker / Beat
    participant Browser as Frontend React 19 (UI)

    Empleado->>Terminal: Coloca huella en sensor SilkID
    Terminal->>Nginx: HTTP POST /iclock/cdata?table=ATTLOG&Stamp=9999
    Nginx->>FastAPI: Proxy Pass
    FastAPI->>Postgres: INSERT AttendanceLog ON CONFLICT DO NOTHING
    Postgres-->>FastAPI: ID generado o ignorado si es duplicado
    alt Marcaje Nuevo
        FastAPI->>Redis: PUBLISH adms:events:attendance {pin, punch_time, alias...}
        FastAPI->>Redis: Encolar tarea Celery process_punch
        Redis-->>Browser: Retransmisión WebSocket /api/v1/ws/attendances
        Note over Browser: Actualización reactiva de UI + Campanada sonora
    end
    FastAPI-->>Nginx: HTTP 200 OK text/plain "OK\n"
    Nginx-->>Terminal: HTTP 200 OK "OK\n"
```

---

## 2. Protocolo Crudo ZKTeco ADMS / PUSH (Capa de Hardware)

Las terminales ZKTeco implementan una variante propietaria del protocolo HTTP/1.1 denominada PUSH/ADMS. El microcódigo envía transacciones de texto plano sin formato JSON ni XML, utilizando parámetros Query String y cuerpos tabulados (`\t`).

### 2.1. Handshake Inicial
- **Ruta**: `GET /iclock/cdata`
- **Query Parameters**:
  - `SN` (Obligatorio, string): Número de serie de la terminal física (ej. `OMX6090086080100049`).
  - `options` (Opcional, string): Valor `all`.
  - `pushver` (Opcional, string): Versión del protocolo en el firmware (ej. `2.2.14`).
  - `language` (Opcional, string): Código de idioma configurado (ej. `97`).
- **Encabezados HTTP de Respuesta Obligatorios**:
  - `Content-Type: text/plain; charset=utf-8`
  - `Date: <RFC 1123 GMT Date>` (Crucial para la sincronización horaria de la terminal).
  - `Connection: close`
- **Cuerpo de Respuesta**:
  ```text
  GET OPTION FROM: <SN>
  Stamp=9999
  OpStamp=9999
  ErrorDelay=30
  Delay=10
  TransTimes=00:00;14:05
  TransInterval=1
  TransFlag=TransData AttLog OpLog AttPhoto EnrollUser EnrollFP ChgUser ChgFP
  TimeZone=-06:00
  SyncTime=1
  Realtime=1
  Encrypt=0
  ```

---

### 2.2. Subida de Asistencias (ATTLOG)
- **Ruta**: `POST /iclock/cdata`
- **Query Parameters**:
  - `SN` (Obligatorio, string): Número de serie.
  - `table` (Obligatorio, string): Literal `ATTLOG`.
  - `Stamp` (Opcional, string): Indicador secuencial (habitualmente `9999`).
- **Cuerpo del Request**:
  Texto plano donde cada línea representa una marcación, delimitada por tabuladores (`\t`):
  ```text
  PIN\tYYYY-MM-DD HH:MM:SS\tstatus\tverify_mode\tworkcode\treserved1\treserved2
  ```
  *Ejemplo real capturado de terminal:*
  ```text
  27\t2026-09-15 13:45:02\t0\t1\t0\t0\t0
  ```
  - `status`: `0` = Entrada, `1` = Salida, `2` = Salida a comer, `3` = Entrada de comer, `4` = Entrada extra, `5` = Salida extra.
  - `verify_mode`: `1` = Huella digital, `2` = Contraseña, `3` = Tarjeta RFID, `15` = Rostro.
- **Respuesta**: HTTP 200 `text/plain` con cuerpo `OK\n`.

---

### 2.3. Subida de Usuarios y Huellas (OPERLOG)
- **Ruta**: `POST /iclock/cdata`
- **Query Parameters**:
  - `SN` (Obligatorio, string): Número de serie.
  - `table` (Obligatorio, string): Literal `OPERLOG`.
  - `OpStamp` (Opcional, string): Habitualmente `9999`.
- **Cuerpo del Request**:
  Líneas multilínea que contienen prefijos `USER` o `FP`:
  ```text
  USER PIN=27\tName=JESUS MARCOS RAMIREZ VE\tPri=14\tPasswd=972175\tCard=\tGrp=1\tTZ=0001000000000000\tVerify=-1
  FP PIN=9\tFID=5\tSize=1928\tValid=1\tTMP=TOVTUzIxAAAFpqkECAUHCc7QAAApp5EBAAAAhU...
  ```
- **Tratamiento en Servidor**:
  - `USER`: Upsert en la tabla `biometric_users`.
  - `FP`: El campo `TMP` contiene la plantilla biométrica propietaria ZKFP. El backend extrae el valor y lo cifra inmediatamente mediante **AES-256-GCM** antes de insertarlo en la tabla `fingerprints`.
- **Respuesta**: HTTP 200 `text/plain` con cuerpo `OK\n`.

---

### 2.4. Polling Periódico y Telemetría de Hardware
- **Ruta**: `GET /iclock/getrequest`
- **Query Parameters**:
  - `SN` (Obligatorio, string): Número de serie.
  - `INFO` (Opcional, string): Cadena de telemetría de hardware enviada por el reloj:
    ```text
    Ver 2.0.18-20151224,64,283,2976,192.168.1.211,10,-1,0,0,101
    ```
    - Formato: `[pushver, user_count, fp_count, txn_count, ip_address, ...]`
- **Respuesta**:
  - Si no hay comandos encolados para este dispositivo: `OK\n`.
  - Si existe un comando encolado pendiente en estado `PENDING`:
    ```text
    C:<cmd_id>:<cmd_text>\n
    ```
    *Ejemplos:*
    - `C:100:INFO\n`
    - `C:103:REBOOT\n`
    - `C:108:DATA UPDATE USERINFO PIN=268\tName=ALMA NATALIA\tPri=0\tPasswd=\tCard=\tGrp=1\tTZ=0001000000000000\n`
    - `C:109:ENROLL_FP PIN=268\tFID=8\tRETRY=3\tOVERWRITE=1\n`

---

### 2.5. Confirmación de Ejecución de Comandos
- **Ruta**: `POST /iclock/devicecmd`
- **Query Parameters**:
  - `SN` (Obligatorio, string): Número de serie.
- **Cuerpo del Request**:
  Confirmación del resultado de la directiva enviada previamente:
  ```text
  ID=108&Return=0&CMD=DATA
  ```
  O en comandos de auditoría (`INFO`), con datos anexos:
  ```text
  ID=100&Return=0&CMD=INFO
  ~DeviceName=SilkFP-100TA
  MAC=00:17:61:10:03:3a
  TransactionCount=2979
  FPCount=283
  UserCount=64
  FWVersion=Ver 8.0.1.2-20160414
  PushVersion=Ver 2.0.18-20151224
  ```
- **Tratamiento**: El backend actualiza el estado del comando a `CONFIRMED` (si `Return == 0`) o `FAILED`, actualiza los metadatos de hardware de la terminal en la base de datos y responde `OK\n`.

---

## 3. Catálogo de Endpoints REST API v1

Todos los endpoints administrativos residen bajo el prefijo `/api/v1` y requieren autenticación Bearer JWT, excepto el endpoint de login.

### 3.1. Autenticación (`/api/v1/auth`)

#### `POST /api/v1/auth/login`
- **Descripción**: Autenticación de administradores.
- **Request Body**:
  ```json
  {
    "username": "admin@empresa.com",
    "password": "PasswordSeguro123!"
  }
  ```
- **Response (200 OK)**:
  ```json
  {
    "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
    "token_type": "bearer",
    "expires_in": 28800,
    "user": {
      "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
      "username": "admin@empresa.com",
      "full_name": "Administrador General",
      "role": "admin"
    }
  }
  ```

#### `GET /api/v1/auth/me`
- **Descripción**: Obtiene los datos del perfil y rol del token actual.

---

### 3.2. Gestión de Terminales (`/api/v1/devices`)

#### `GET /api/v1/devices`
- **Descripción**: Lista terminales registradas, su estado de conectividad y contadores de hardware.
- **Query Params**: `status` (`online`/`offline`/`syncing`), `search` (filtro por alias o SN).
- **Response**: Array de objetos de dispositivo con `sn`, `alias`, `status`, `ip_address`, `last_seen`, etc.

#### `GET /api/v1/devices/{id}`
- **Descripción**: Detalle de una terminal específica por UUID.

#### `PATCH /api/v1/devices/{id}`
- **Descripción**: Actualiza el alias comercial o la zona horaria del dispositivo.
- **Request Body**:
  ```json
  {
    "alias": "Checador Principal Planta 1",
    "timezone": "America/Mexico_City"
  }
  ```

#### `POST /api/v1/devices/{id}/commands`
- **Descripción**: Encola una directiva hacia la terminal para ser despachada en su próximo sondeo.
- **Request Body**:
  ```json
  {
    "command_type": "REBOOT",
    "custom_cmd": null
  }
  ```
  *(Valores admitidos para `command_type`: `INFO`, `REBOOT`, `CHECK`, `CLEAR LOG`).*

---

### 3.3. Personal y Enrolamiento Remoto (`/api/v1/users`)

#### `GET /api/v1/users`
- **Descripción**: Consulta paginada de usuarios biométricos con lista de dedos enrolados (`enrolled_fids`).
- **Query Params**: `device_id`, `search`, `page` (default 1), `limit` (default 20).

#### `POST /api/v1/users`
- **Descripción**: Crea un colaborador en la base de datos y encola automáticamente `DATA UPDATE USERINFO` para descargarse en el reloj físico.
- **Request Body**:
  ```json
  {
    "device_id": "4b68e0d2-9721-4cf4-a6a3-f5b9d3b0e123",
    "pin": "268",
    "name": "Alma Natalia Arredondo Villegas",
    "priv": 0,
    "passwd": "",
    "card": "",
    "group_no": 1,
    "tz_mask": "0001000000000000"
  }
  ```

#### `POST /api/v1/users/{pin}/enroll-fingerprint`
- **Descripción**: Encola la directiva de enrolamiento remoto `ENROLL_FP` para calibrar la huella en el sensor SilkID.
- **Request Body**:
  ```json
  {
    "device_id": "4b68e0d2-9721-4cf4-a6a3-f5b9d3b0e123",
    "fid": 8,
    "retry": 3,
    "overwrite": 1
  }
  ```

#### `DELETE /api/v1/users/{pin}?device_id={uuid}`
- **Descripción**: Desactiva al empleado en el sistema y encola `DATA DELETE USERINFO` para borrarlo del reloj físico.

---

### 3.4. Asistencias Históricas (`/api/v1/attendances`)

#### `GET /api/v1/attendances`
- **Descripción**: Consulta paginada del log de checadas con alias de dispositivo y nombres resueltos.
- **Query Params**: `pin`, `device_id`, `start_date`, `end_date`, `page`, `limit`.

---

### 3.5. Turnos Laborales (`/api/v1/shifts`)

#### `GET /api/v1/shifts`
- **Descripción**: Listado de plantillas de horarios laborales.

#### `POST /api/v1/shifts`
- **Descripción**: Crea una nueva plantilla de turno.
- **Request Body**:
  ```json
  {
    "nombre": "Turno Matutino Regular",
    "hora_entrada": "08:00:00",
    "hora_salida": "17:00:00",
    "tolerancia_minutos": 10,
    "retardo_mayor_minutos": 30,
    "dias_laborales": [1, 2, 3, 4, 5],
    "is_active": true
  }
  ```

#### `POST /api/v1/shifts/assign`
- **Descripción**: Asocia un turno laboral a un empleado a partir de una fecha determinada.
- **Request Body**:
  ```json
  {
    "user_id": "e6a05844-325d-4cb0-a5fb-39cfbc789012",
    "shift_id": "1b084931-eeb9-4089-8d48-3563a6f44567",
    "start_date": "2026-09-01",
    "end_date": null
  }
  ```

---

### 3.6. Reportes y Pre-Nómina (`/api/v1/reports`)

#### `GET /api/v1/reports/summaries`
- **Descripción**: Consulta el concentrado de asistencia consolidado (horas trabajadas, retardos y estatus).
- **Query Params**: `fecha_inicio`, `fecha_fin`, `pin`, `status`, `page`, `limit`.

#### `POST /api/v1/reports/recalculate`
- **Descripción**: Dispara una tarea Celery asíncrona para recalcular las incidencias de un rango de fechas.
- **Request Body**:
  ```json
  {
    "fecha_inicio": "2026-09-01",
    "fecha_fin": "2026-09-15",
    "employee_pins": null
  }
  ```

---

## 4. Canal de Telemetría WebSocket en Tiempo Real

Para el Mission Control y la auditoría reactiva sin sondeos repetitivos, el Gateway Nginx enruta conexiones WebSocket persistentes:
- **Ruta WS**: `ws://<HOST>:8080/api/v1/ws/attendances` (alias `/ws/attendances`).

### Arquitectura Pub/Sub Interna:
1. El backend FastAPI recibe un marcaje válido en `POST /iclock/cdata`.
2. Publica un mensaje JSON en el canal Redis `adms:events:attendance`.
3. El endpoint WebSocket mantiene un hilo de escucha asíncrono con `redis.pubsub()`.
4. El mensaje es reenviado de inmediato a todos los clientes web conectados.

### Formato del Mensaje Emitido:
```json
{
  "id": "7ca656f4-c923-4211-a8cf-4a1122334455",
  "pin": "27",
  "employee_name": "JESUS MARCOS RAMIREZ VE",
  "punch_time": "2026-09-21T08:04:12+00:00",
  "status": 0,
  "status_label": "Entrada",
  "verify_mode": 1,
  "verify_label": "Huella Digital",
  "device_alias": "Terminal SilkFP Acceso Principal"
}
```

---

## 5. Criptografía y Protección de Datos Biométricos (AES-256-GCM)

Las huellas dactilares ZKTeco se transmiten como cadenas Base64 en el campo `TMP` del protocolo `OPERLOG`. Almacenar estas plantillas en texto plano representaría un riesgo crítico de privacidad y violaría la legislación de protección de datos personales.

El sistema implementa el algoritmo estándar **AES-256-GCM** (*Galois/Counter Mode*), que provee simultáneamente confidencialidad y verificación de autenticidad criptográfica:

```text
Estructura del Payload Cifrado (Codificado en Base64 final):
┌─────────────────────────┬──────────────────────────────────────────┬─────────────────────────┐
│   12 Bytes Nonce / IV   │            Ciphertext (TMP)              │  16 Bytes Auth Tag GCM  │
└─────────────────────────┴──────────────────────────────────────────┴─────────────────────────┘
```

1. **Generación de Nonce**: Para cada plantilla se genera un vector de inicialización criptográficamente seguro de 12 bytes mediante `os.urandom(12)`. Jamás se reutiliza un nonce con la misma clave.
2. **Cifrado y Tag de Autenticación**: Se cifra la plantilla en memoria y se calcula un *Authentication Tag* de 16 bytes (128 bits).
3. **Persistencia Segura**: El nonce, el ciphertext y el tag se concatenan y codifican en Base64 para guardarse en la columna `template_encrypted` de la tabla `fingerprints`.
4. **Descifrado y Validación de Integridad**: Si una plantilla sufre cualquier alteración física o manipulación no autorizada en la base de datos, el método `decrypt_template()` lanza una excepción `CryptoError (InvalidTag)`, impidiendo la inyección de plantillas fraudulentas.

---

## 6. Mecanismo de Idempotencia Estricta e Integridad Transaccional

Debido a la naturaleza de las redes industriales o sucursales con caídas esporádicas de internet, las terminales ZKTeco reintentan el envío de bloques `ATTLOG` cuando una respuesta HTTP no llega dentro de su tiempo límite de espera.

Para evitar la duplicación de marcajes y errores en el cálculo de nómina, el sistema implementa una política de **idempotencia estricta** en dos niveles:

### 6.1. Restricción Unívoca en Asistencias (Nivel Hardware)
En el esquema de la base de datos PostgreSQL, la tabla `attendance_logs` cuenta con un índice único compuesto:
```sql
CREATE UNIQUE INDEX uq_attendance_device_pin_time 
ON attendance_logs (device_id, pin, punch_time);
```
En el backend, cada marcaje se procesa mediante una sentencia atómica `ON CONFLICT DO NOTHING`:
```python
stmt = (
    insert(AttendanceLog)
    .values(...)
    .on_conflict_do_nothing(index_elements=["device_id", "pin", "punch_time"])
    .returning(AttendanceLog.id)
)
```
- Si la combinación `(device_id, pin, punch_time)` ya existe, PostgreSQL descarta la inserción silenciosamente sin arrojar error y no genera eventos duplicados en WebSockets ni tareas redundantes en Celery.
- El servidor responde `OK\n` al reloj checador, permitiéndole limpiar su búfer de retransmisión.

### 6.2. Upsert Determinista en Pre-Nómina (Nivel Consolidación)
La tabla de resúmenes de jornada `attendance_summaries` está gobernada por la clave única `(fecha, employee_pin)`:
```sql
CREATE UNIQUE INDEX uq_summary_fecha_pin 
ON attendance_summaries (fecha, employee_pin);
```
Cuando Celery re-evalúa una jornada o un administrador presiona el botón "Recalcular Asistencias", el motor ejecuta un `ON CONFLICT DO UPDATE`:
- Actualiza los valores de entrada, salida, horas trabajadas y minutos de retardo.
- Garantiza que cada empleado tenga exactamente un registro diario consolidado en la pre-nómina, sin importar cuántas veces se recalculen los datos.
