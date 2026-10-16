# Arquitectura Técnica del Sistema ADMS Reloj Checador (ZKTeco SilkFP-100TA)

## 1. Visión General del Sistema y Topología

El sistema es una solución empresarial de control de asistencia biométrico basada en el protocolo propietario PUSH/ADMS de ZKTeco. La arquitectura está diseñada para operar con alta concurrencia, tolerancia a fallos, procesamiento asíncrono, almacenamiento cifrado de datos biométricos sensibles e idempotencia estricta en el registro de checadas.

### 1.1 Diagrama de Arquitectura de Red y Flujo de Datos

```mermaid
flowchart TD
    subgraph LAN_Terminales ["Red Local de Terminales"]
        ZKTeco["ZKTeco SilkFP-100TA\nIP: 192.168.1.211\nSN: OMX6090086080100049"]
    end

    subgraph Perimetro ["Puerta de Entrada (Nginx Reverse Proxy :8080 / :443)"]
        Nginx["Nginx Gateway\n- /iclock/* -> FastAPI ADMS Engine\n- /api/* -> FastAPI REST API\n- /ws/* -> FastAPI WebSocket\n- / -> React 19 Frontend"]
    end

    subgraph Backend_Cluster ["Cluster Backend (FastAPI 0.115+ Asíncrono)"]
        ADMS_Router["FastAPI ADMS Engine\n(Endpoints /iclock/cdata, /iclock/getrequest, /iclock/devicecmd)"]
        REST_API["FastAPI REST & WebSocket API\n(JWT Auth, CRUD, WebSocket Broadcaster)"]
        Crypto_Engine["AES-256-GCM Engine\n(Cifrado de Plantillas TMP)"]
    end

    subgraph Data_Broker ["Capa de Datos en Tiempo Real y Mensajería"]
        Redis_Broker[("Redis 7.4\n- Broker Celery\n- Pub/Sub 'adms:events:attendance'\n- Cache de Estados")]
    end

    subgraph Background_Workers ["Capa de Tareas Asíncronas (Celery 5.4+)"]
        Celery_Worker["Celery Worker\n- Procesamiento de asistencias\n- Conciliación de turnos\n- Cálculo de retardos"]
        Celery_Beat["Celery Beat\n- Watchdog dispositivos (offline >90s)\n- Cierre diario de asistencia (00:05)"]
    end

    subgraph Persistence ["Almacenamiento Persistente"]
        PostgreSQL[("PostgreSQL 16\n- SQLAlchemy 2.0 Async\n- Índices únicos de idempotencia\n- Particionamiento futuro")]
    end

    subgraph Frontend_App ["Aplicación de Usuario (React 19 SPA)"]
        ReactApp["Frontend React 19\n- Vite + Tailwind CSS + shadcn/ui\n- Monitor en Vivo (WebSocket)\n- Gestión de Turnos y Personal\n- Reportes de Asistencia"]
    end

    ZKTeco -->|HTTP/1.1 POST/GET :8080| Nginx
    Nginx -->|Proxy pass| ADMS_Router
    Nginx -->|Proxy pass| REST_API
    Nginx -->|Proxy pass /ws| REST_API
    Nginx -->|Static files| ReactApp

    ADMS_Router -->|SQLAlchemy Async Write| PostgreSQL
    ADMS_Router -->|Publish Live Punch| Redis_Broker
    ADMS_Router -->|Cifra plantillas FP| Crypto_Engine
    ADMS_Router -->|Dispara tarea| Celery_Worker

    REST_API -->|Query/Mutate| PostgreSQL
    REST_API -->|Subscribe 'adms:events:attendance'| Redis_Broker
    REST_API -.->|Push WS events| ReactApp

    Celery_Worker -->|Lee y actualiza resúmenes| PostgreSQL
    Celery_Worker -->|Task queue| Redis_Broker
    Celery_Beat -->|Scheduled tasks| Redis_Broker
```

---

## 2. Estructura de Directorios del Monorepo

El repositorio `/home/jesus/proyectos/python/adms-airibuz` está organizado como un monorepo modular con separación estricta de responsabilidades:

```text
/home/jesus/proyectos/python/adms-airibuz/
├── .env.example
├── .gitignore
├── README.md
├── ARCHITECTURE.md
├── TASKS.md
├── PROTOCOLO_ADMS_CRUDO.md
├── docker-compose.yml
├── docker-compose.override.yml.example
├── nginx/
│   ├── Dockerfile
│   ├── nginx.conf
│   └── conf.d/
│       └── adms.conf
├── backend/
│   ├── Dockerfile
│   ├── Dockerfile.celery
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/
│   └── app/
│       ├── __init__.py
│       ├── main.py
│       ├── core/
│       │   ├── __init__.py
│       │   ├── config.py             # Pydantic Settings (.env)
│       │   ├── database.py           # AsyncEngine & async_sessionmaker
│       │   ├── security.py           # JWT auth, hashing passlib
│       │   ├── redis.py              # Async redis connection pool
│       │   └── crypto.py             # AES-256-GCM para TMP biométricos
│       ├── models/
│       │   ├── __init__.py
│       │   ├── base.py               # DeclarativeBase y mixins de auditoría
│       │   ├── device.py             # Modelo devices
│       │   ├── user.py               # Modelo biometric_users
│       │   ├── fingerprint.py        # Modelo fingerprints
│       │   ├── attendance.py         # Modelo attendance_logs
│       │   ├── shift.py              # Modelo shifts y user_shifts
│       │   ├── summary.py            # Modelo attendance_summaries
│       │   └── command.py            # Modelo device_commands
│       ├── schemas/
│       │   ├── __init__.py
│       │   ├── auth.py
│       │   ├── device.py
│       │   ├── user.py
│       │   ├── fingerprint.py
│       │   ├── attendance.py
│       │   ├── shift.py
│       │   ├── summary.py
│       │   └── command.py
│       ├── api/
│       │   ├── __init__.py
│       │   ├── deps.py               # Inyección de dependencias (DB, current_user)
│       │   ├── v1/
│       │   │   ├── __init__.py
│       │   │   ├── api_router.py
│       │   │   ├── auth.py
│       │   │   ├── devices.py
│       │   │   ├── users.py
│       │   │   ├── attendances.py
│       │   │   ├── shifts.py
│       │   │   ├── summaries.py
│       │   │   ├── commands.py
│       │   │   └── websocket.py      # WS endpoint para feed en tiempo real
│       │   └── adms/
│       │       ├── __init__.py
│       │       ├── router.py          # /iclock/cdata, getrequest, devicecmd
│       │       ├── parser.py          # Parsers de TABs: ATTLOG, OPERLOG, INFO
│       │       ├── handshake.py       # Generador de opciones PUSH y TimeZone
│       │       └── command_builder.py # Ensamblador de comandos C:<ID>:<CMD>
│       ├── workers/
│       │   ├── __init__.py
│       │   ├── celery_app.py
│       │   ├── tasks/
│       │   │   ├── __init__.py
│       │   │   ├── attendance_processor.py
│       │   │   ├── summary_calculator.py
│       │   │   └── device_monitor.py
│       │   └── schedulers.py
│       └── tests/
│           ├── __init__.py
│           ├── conftest.py
│           ├── test_adms_parser.py
│           ├── test_adms_endpoints.py
│           ├── test_attendance_summary.py
│           └── test_api.py
└── frontend/
    ├── Dockerfile
    ├── package.json
    ├── vite.config.ts
    ├── tsconfig.json
    ├── tailwind.config.ts
    ├── postcss.config.js
    ├── components.json               # Configuración shadcn/ui
    ├── index.html
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── index.css
        ├── api/
        │   ├── client.ts             # Axios / Fetch client con interceptor JWT
        │   ├── auth.ts
        │   ├── devices.ts
        │   ├── attendances.ts
        │   ├── users.ts
        │   ├── shifts.ts
        │   └── summaries.ts
        ├── hooks/
        │   ├── useAuth.ts
        │   ├── useWebSocket.ts       # Hook para suscripción WS en vivo
        │   └── useLiveAttendances.ts
        ├── components/
        │   ├── ui/                   # Componentes shadcn/ui (Button, Card, Dialog...)
        │   ├── layout/
        │   │   ├── Header.tsx
        │   │   ├── Sidebar.tsx
        │   │   └── DashboardLayout.tsx
        │   ├── live/
        │   │   ├── LiveFeed.tsx
        │   │   └── AttendanceCard.tsx
        │   ├── devices/
        │   │   ├── DeviceTable.tsx
        │   │   ├── DeviceStatusBadge.tsx
        │   │   └── DeviceCommandModal.tsx
        │   ├── users/
        │   │   ├── UserTable.tsx
        │   │   └── UserEnrollModal.tsx
        │   ├── shifts/
        │   │   ├── ShiftTable.tsx
        │   │   └── ShiftAssignModal.tsx
        │   └── reports/
        │       ├── SummaryFilter.tsx
        │       ├── SummaryTable.tsx
        │       └── ExportButtons.tsx
        ├── pages/
        │   ├── Login.tsx
        │   ├── Dashboard.tsx
        │   ├── DevicesPage.tsx
        │   ├── UsersPage.tsx
        │   ├── ShiftsPage.tsx
        │   └── ReportsPage.tsx
        └── types/
            └── index.ts
```

---

## 3. Especificación Rigurosa del Protocolo ADMS (ZKTeco SilkFP-100TA)

Basado en la evidencia empírica inmutable de `PROTOCOLO_ADMS_CRUDO.md`:

### 3.1 Parámetros de Red y Transporte
- **User-Agent:** `iClock Proxy/1.09`
- **Conexión:** `HTTP/1.1`, header `Connection: close`. Una conexión TCP por transacción.
- **Content-Type de respuesta:** Estrictamente `text/plain; charset=utf-8`.
- **Cuerpo de respuesta:** `OK` o lista de directivas clave-valor (según el endpoint).

### 3.2 Endpoint 1: Handshake Inicial (`GET /iclock/cdata`)
- **Frecuencia:** Al encender el reloj, reconectar la red o reiniciar el servicio ADMS.
- **Request:**
  ```http
  GET /iclock/cdata?SN=OMX6090086080100049&options=all&pushver=2.2.14&language=97 HTTP/1.1
  Host: 192.168.1.75:8080
  User-Agent: iClock Proxy/1.09
  Connection: close
  Accept: */*
  ```
- **Procesamiento:**
  1. Registrar o actualizar dispositivo en tabla `devices`:
     - `sn = "OMX6090086080100049"`
     - `pushver = "2.2.14"`
     - `last_seen = now()`
     - `status = "online"`
  2. Generar encabezado HTTP `Date` exacto en formato RFC 1123 (GMT/UTC):
     `Date: Fri, 18 Sep 2026 16:09:00 GMT`
  3. Emitir directivas en el body `text/plain`. Para forzar la zona horaria correcta en el SilkFP-100TA (que carece de selector de zona en menú y default es Beijing +8), el backend **debe** responder con la directiva `TimeZone=-06:00` y flags de sincronización:
- **Response HTTP 200:**
  ```http
  HTTP/1.1 200 OK
  Content-Type: text/plain
  Date: Fri, 18 Sep 2026 16:09:00 GMT
  Connection: close

  GET OPTION FROM: OMX6090086080100049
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

### 3.3 Endpoint 2: Carga de Asistencias (`POST /iclock/cdata?table=ATTLOG`)
- **Query Params:** `SN=<sn>&table=ATTLOG&Stamp=9999`
- **Request:**
  ```http
  POST /iclock/cdata?SN=OMX6090086080100049&table=ATTLOG&Stamp=9999 HTTP/1.1
  Host: 192.168.1.75:8080
  User-Agent: iClock Proxy/1.09
  Content-Length: 33

  27	2026-09-15 13:45:02	0	1	0	0	0
  ```
- **Estructura de Línea (delimitada por `\t`):**
  | Posición | Campo | Tipo | Ejemplo | Descripción |
  |---|---|---|---|---|
  | 0 | PIN | String | `27` | Identificador del empleado en el reloj |
  | 1 | punch_time | Timestamp | `2026-09-15 13:45:02` | Fecha y hora local del evento |
  | 2 | status | Integer | `0` | 0=Check-In, 1=Check-Out, 2=Break-Out, 3=Break-In, 4=OT-In, 5=OT-Out |
  | 3 | verify_mode | Integer | `1` | 1=Huella, 2=Password, 3=Tarjeta RFID, 15=Rostro |
  | 4 | workcode | Integer/String | `0` | Código de trabajo / proyecto |
  | 5 | reserved1 | Integer | `0` | Reservado ZKTeco |
  | 6 | reserved2 | Integer | `0` | Reservado ZKTeco |

- **Reglas de Procesamiento:**
  1. Parsear fecha local asumiendo la zona horaria del dispositivo (`devices.timezone`, ej. `America/Mexico_City`).
  2. Convertir a `TIMESTAMPTZ` UTC para inserción en `attendance_logs`.
  3. Ejecutar inserción idempotente con `ON CONFLICT (device_id, pin, punch_time) DO NOTHING`.
  4. Si la fila se insertó efectivamente (no duplicada):
     - Publicar payload JSON en canal Redis `adms:events:attendance`.
     - Encolar tarea Celery `process_punch.delay(log_id)`.
  5. Actualizar `devices.last_seen = now()` y `devices.status = 'online'`.
  6. Responder HTTP 200 con cuerpo exacto `OK`.

---

### 3.4 Endpoint 3: Carga de Usuarios y Huellas (`POST /iclock/cdata?table=OPERLOG`)
- **Query Params:** `SN=<sn>&table=OPERLOG&OpStamp=9999`
- **Request con Usuarios (`USER`):**
  ```http
  POST /iclock/cdata?SN=OMX6090086080100049&table=OPERLOG&OpStamp=9999 HTTP/1.1
  Host: 192.168.1.75:8080
  User-Agent: iClock Proxy/1.09
  Content-Length: 99

  USER PIN=27	Name=JESUS MARCOS RAMIREZ VE	Pri=14	Passwd=972175	Card=	Grp=1	TZ=0001000000000000	Verify=-1
  ```
  - Formato: Pares `Clave=Valor` separados por tabulador `\t`.
  - Campos: `PIN`, `Name` (hasta 31+ chars), `Pri` (0=Normal, 14=Superadmin), `Passwd`, `Card`, `Grp`, `TZ`, `Verify`.
  - Acción: Upsert en `biometric_users` en base a `(device_id, pin)`.

- **Request con Huellas (`FP`):**
  ```http
  POST /iclock/cdata?SN=OMX6090086080100049&table=OPERLOG&OpStamp=9999 HTTP/1.1
  Host: 192.168.1.75:8080
  User-Agent: iClock Proxy/1.09
  Content-Length: 2600

  FP PIN=9	FID=5	Size=1928	Valid=1	TMP=TOVTUzIxAAAFpqkECAUHCc7QAAApp5E...
  ```
  - Formato: Pares `Clave=Valor` separados por tabulador `\t`.
  - Campos: `PIN`, `FID` (0 a 9), `Size` (bytes de la plantilla), `Valid` (1 o 0), `TMP` (cadena Base64 de la plantilla ZKFP).
  - Cifrado Obligatorio: La cadena `TMP` debe cifrarse mediante AES-256-GCM antes de guardarse en `fingerprints.template_encrypted`.
  - Upsert en `fingerprints` en base a `(biometric_user_id, fid)`.
- **Response:** HTTP 200 con cuerpo `OK`.

---

### 3.5 Endpoint 4: Sondeo de Comandos (`GET /iclock/getrequest`)
- **Frecuencia:** Cada 15 a 30 segundos.
- **Variante con INFO (Telemetría de Hardware):**
  `GET /iclock/getrequest?SN=OMX6090086080100049&INFO=Ver%202.0.18-20151224,64,283,2976,192.168.1.211,10,-1,0,0,101`
  - Parser de INFO:
    1. `PushVersion`: `Ver 2.0.18-20151224`
    2. `UserCount`: `64`
    3. `FPCount`: `283`
    4. `TransactionCount`: `2976` (Contador incremental)
    5. `IP`: `192.168.1.211`
  - Acción: Actualiza `devices` con `user_count`, `fp_count`, `txn_count`, `ip_address`, `last_seen=now()`.

- **Variante sin INFO (Idle Polling):**
  `GET /iclock/getrequest?SN=OMX6090086080100049`

- **Despacho de Comandos:**
  El servidor busca el comando más antiguo con `state = 'pending'` para el `device_id`:
  - **Si no hay comandos pendientes:**
    ```http
    HTTP/1.1 200 OK
    Content-Type: text/plain

    OK
    ```
  - **Si hay comando pendiente:**
    El servidor cambia el estado a `state = 'sent'`, guarda `sent_at = now()`, y responde:
    ```http
    HTTP/1.1 200 OK
    Content-Type: text/plain

    C:<cmd_id>:<cmd_text>
    ```

#### Comandos Validados en SilkFP-100TA:
1. **Auditoría de Firmware y Estado:**
   `C:100:INFO`
2. **Alta / Actualización de Usuario:**
   `C:108:DATA UPDATE USERINFO PIN=268	Name=Alma Natalia Arredondo Villegas	Pri=0	Passwd=	Card=	Grp=1	TZ=0001000000000000`
3. **Enrolamiento Remoto de Huella en Terminal:**
   `C:109:ENROLL_FP PIN=268	FID=8	RETRY=3	OVERWRITE=1`
   *(Requiere al usuario en el sensor colocando 3 veces el dedo; el reloj sube la plantilla por OPERLOG al finalizar).*
4. **Consulta de Usuario:**
   `C:110:DATA QUERY USERINFO PIN=268`
5. **Baja de Usuario:**
   `C:112:DATA DELETE USERINFO PIN=11`
6. **Reinicio Remoto:**
   `C:103:REBOOT`
7. **Limpieza Segura de Logs Transmitidos:**
   `C:118:CLEAR LOG`
8. **Restauración / Inyección Masiva de Plantilla Biométrica:**
   `C:121:DATA UPDATE FINGERTMP PIN=268	FID=8	Size=1128	Valid=1	TMP=<base64>`

---

### 3.6 Endpoint 5: Confirmación de Ejecución de Comandos (`POST /iclock/devicecmd`)
- **Request:**
  ```http
  POST /iclock/devicecmd?SN=OMX6090086080100049 HTTP/1.1
  Host: 192.168.1.75:8080
  User-Agent: iClock Proxy/1.09
  Content-Length: 26

  ID=108&Return=0&CMD=DATA
  ```
- **Procesamiento:**
  1. Extraer `ID` (mapea a `device_commands.cmd_id`).
  2. Extraer `Return` (0 = Éxito, <0 = Error).
  3. Extraer payload complementario si viene adjunto (ej. respuesta a `C:100:INFO` devuelve pares `~DeviceName=SilkFP-100TA\nMAC=00:17:61:10:03:3a...`).
  4. Actualizar `device_commands`:
     - `state = 'confirmed'` si `Return == 0` else `'failed'`
     - `return_code = int(Return)`
     - `response_payload = body`
     - `confirmed_at = now()`
  5. Si el comando era `INFO`, actualizar `firmware`, `mac`, etc. en `devices`.
  6. Responder HTTP 200 con cuerpo `OK`.

---

## 4. Modelo Entidad-Relación en PostgreSQL (SQLAlchemy 2.0 Async)

El esquema implementa llaves foráneas con eliminación en cascada donde corresponde, campos de auditoría (`created_at`, `updated_at`), índices optimizados para reportes de asistencias por rango de fecha y PIN, e índices únicos para idempotencia irrestricta.

### 4.1 Diagrama Entidad-Relación (ERD)

```mermaid
erDiagram
    devices ||--o{ biometric_users : "posee"
    devices ||--o{ attendance_logs : "registra"
    devices ||--o{ device_commands : "recibe"
    biometric_users ||--o{ fingerprints : "tiene"
    biometric_users ||--o{ user_shifts : "asignado"
    shifts ||--o{ user_shifts : "aplica_a"
    biometric_users ||--o{ attendance_summaries : "consolida"
    shifts ||--o{ attendance_summaries : "evalua"

    devices {
        uuid id PK
        string sn UK "Unique, index"
        string alias
        string ip_address
        string timezone "Default: America/Mexico_City"
        string firmware
        string pushver
        string device_name
        string mac
        integer user_count
        integer fp_count
        integer txn_count
        timestamptz last_seen "Index"
        enum status "'online', 'offline', 'rebooting'"
        timestamptz created_at
        timestamptz updated_at
    }

    biometric_users {
        uuid id PK
        uuid device_id FK
        string pin "Index, UK junto a device_id"
        string name
        integer priv "0=Normal, 14=Admin"
        string passwd
        string card
        integer group_no
        string tz_mask
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }

    fingerprints {
        uuid id PK
        uuid biometric_user_id FK "Cascade"
        integer fid "0..9, UK junto a biometric_user_id"
        integer size
        integer valid
        text template_encrypted "AES-256-GCM"
        timestamptz created_at
        timestamptz updated_at
    }

    attendance_logs {
        uuid id PK
        uuid device_id FK
        string pin "Index"
        timestamptz punch_time "Index, UK (device_id, pin, punch_time)"
        integer status "0=In, 1=Out, etc"
        integer verify_mode "1=FP, 2=PW, 3=Card"
        string workcode
        text raw_line
        boolean processed "Index"
        timestamptz created_at
    }

    shifts {
        uuid id PK
        string nombre
        time hora_entrada
        time hora_salida
        integer tolerancia_minutos "Default 10"
        integer retardo_mayor_minutos "Default 30"
        jsonb dias_laborales "[1,2,3,4,5]"
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }

    user_shifts {
        uuid id PK
        uuid biometric_user_id FK
        uuid shift_id FK
        date start_date
        date end_date
        timestamptz created_at
    }

    attendance_summaries {
        uuid id PK
        date fecha "Index, UK junto a employee_pin"
        string employee_pin "Index"
        uuid biometric_user_id FK
        uuid shift_id FK
        timestamptz entrada
        timestamptz salida
        numeric horas_trabajadas
        integer retardo_minutos
        enum status "'normal', 'retardo', 'falta', 'incidencia', 'dia_libre', 'justificado'"
        text notes
        timestamptz calculated_at
    }

    device_commands {
        uuid id PK
        integer cmd_id "Index sequence"
        uuid device_id FK
        text cmd_text
        enum state "'pending', 'sent', 'confirmed', 'failed'"
        integer return_code
        text response_payload
        timestamptz sent_at
        timestamptz confirmed_at
        timestamptz created_at
    }
```

---

### 4.2 Código Python de Modelos Declarativos SQLAlchemy 2.0 Async

Este código representa la implementación técnica canónica que residirá en `backend/app/models/`:

```python
# backend/app/models/base.py
import uuid
from datetime import datetime, timezone
from sqlalchemy import DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class TimestampMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
```

```python
# backend/app/models/device.py
import enum
from datetime import datetime
from typing import List, Optional
from sqlalchemy import String, Integer, DateTime, Enum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin

class DeviceStatus(str, enum.Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    REBOOTING = "rebooting"

class Device(Base, TimestampMixin):
    __tablename__ = "devices"

    sn: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    alias: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    timezone: Mapped[str] = mapped_column(String(50), default="America/Mexico_City", nullable=False)
    firmware: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    pushver: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    device_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    mac: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    user_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fp_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    txn_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    status: Mapped[DeviceStatus] = mapped_column(
        Enum(DeviceStatus, name="device_status_enum"), default=DeviceStatus.OFFLINE, nullable=False
    )

    users: Mapped[List["BiometricUser"]] = relationship(back_populates="device", cascade="all, delete-orphan")
    attendance_logs: Mapped[List["AttendanceLog"]] = relationship(back_populates="device")
    commands: Mapped[List["DeviceCommand"]] = relationship(back_populates="device", cascade="all, delete-orphan")
```

```python
# backend/app/models/user.py
import uuid
from typing import List, Optional
from sqlalchemy import String, Integer, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin

class BiometricUser(Base, TimestampMixin):
    __tablename__ = "biometric_users"

    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pin: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    priv: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # 0: User, 14: SuperAdmin
    passwd: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    card: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    group_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    tz_mask: Mapped[str] = mapped_column(String(50), default="0001000000000000", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        UniqueConstraint("device_id", "pin", name="uq_device_user_pin"),
    )

    device: Mapped["Device"] = relationship(back_populates="users")
    fingerprints: Mapped[List["Fingerprint"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    summaries: Mapped[List["AttendanceSummary"]] = relationship(back_populates="user")
    user_shifts: Mapped[List["UserShift"]] = relationship(back_populates="user", cascade="all, delete-orphan")
```

```python
# backend/app/models/fingerprint.py
import uuid
from sqlalchemy import Integer, Text, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin

class Fingerprint(Base, TimestampMixin):
    __tablename__ = "fingerprints"

    biometric_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("biometric_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fid: Mapped[int] = mapped_column(Integer, nullable=False)  # 0..9
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    valid: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    template_encrypted: Mapped[str] = mapped_column(Text, nullable=False)  # AES-256-GCM cipher payload

    __table_args__ = (
        UniqueConstraint("biometric_user_id", "fid", name="uq_user_fingerprint_fid"),
    )

    user: Mapped["BiometricUser"] = relationship(back_populates="fingerprints")
```

```python
# backend/app/models/attendance.py
import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Integer, DateTime, Boolean, Text, ForeignKey, UniqueConstraint, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base

class AttendanceLog(Base):
    __tablename__ = "attendance_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pin: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    punch_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # 0: In, 1: Out, etc.
    verify_mode: Mapped[int] = mapped_column(Integer, default=1, nullable=False)  # 1: FP, 2: PW, etc.
    workcode: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    raw_line: Mapped[str] = mapped_column(Text, nullable=False)
    processed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("device_id", "pin", "punch_time", name="uq_device_pin_punch_time"),
        Index("ix_attendance_pin_punch_time", "pin", "punch_time"),
    )

    device: Mapped["Device"] = relationship(back_populates="attendance_logs")
```

```python
# backend/app/models/shift.py
import uuid
from datetime import time, date
from typing import List, Optional
from sqlalchemy import String, Integer, Time, Boolean, Date, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin

class Shift(Base, TimestampMixin):
    __tablename__ = "shifts"

    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    hora_entrada: Mapped[time] = mapped_column(Time, nullable=False)
    hora_salida: Mapped[time] = mapped_column(Time, nullable=False)
    tolerancia_minutos: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    retardo_mayor_minutos: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    dias_laborales: Mapped[list] = mapped_column(JSONB, default=[1, 2, 3, 4, 5], nullable=False)  # 1=Lun .. 7=Dom
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user_shifts: Mapped[List["UserShift"]] = relationship(back_populates="shift")
    summaries: Mapped[List["AttendanceSummary"]] = relationship(back_populates="shift")

class UserShift(Base, TimestampMixin):
    __tablename__ = "user_shifts"

    biometric_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("biometric_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    shift_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shifts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    user: Mapped["BiometricUser"] = relationship(back_populates="user_shifts")
    shift: Mapped["Shift"] = relationship(back_populates="user_shifts")
```

```python
# backend/app/models/summary.py
import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from sqlalchemy import String, Integer, Date, DateTime, Numeric, Enum, Text, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base

class SummaryStatus(str, enum.Enum):
    NORMAL = "normal"
    RETARDO = "retardo"
    FALTA = "falta"
    INCIDENCIA = "incidencia"
    DIA_LIBRE = "dia_libre"
    JUSTIFICADO = "justificado"

class AttendanceSummary(Base):
    __tablename__ = "attendance_summaries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fecha: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    employee_pin: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    biometric_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("biometric_users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    shift_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shifts.id", ondelete="SET NULL"), nullable=True
    )
    entrada: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    salida: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    horas_trabajadas: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    retardo_minutos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[SummaryStatus] = mapped_column(
        Enum(SummaryStatus, name="summary_status_enum"), default=SummaryStatus.NORMAL, nullable=False
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint("fecha", "employee_pin", name="uq_fecha_employee_pin"),
    )

    user: Mapped[Optional["BiometricUser"]] = relationship(back_populates="summaries")
    shift: Mapped[Optional["Shift"]] = relationship(back_populates="summaries")
```

```python
# backend/app/models/command.py
import enum
import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import String, Integer, Text, DateTime, Enum, ForeignKey, Sequence
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base

class CommandState(str, enum.Enum):
    PENDING = "pending"
    SENT = "sent"
    CONFIRMED = "confirmed"
    FAILED = "failed"

cmd_id_seq = Sequence("device_cmd_id_seq")

class DeviceCommand(Base):
    __tablename__ = "device_commands"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cmd_id: Mapped[int] = mapped_column(
        Integer, cmd_id_seq, server_default=cmd_id_seq.next_value(), index=True, nullable=False
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cmd_text: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[CommandState] = mapped_column(
        Enum(CommandState, name="command_state_enum"), default=CommandState.PENDING, nullable=False, index=True
    )
    return_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    response_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    device: Mapped["Device"] = relationship(back_populates="commands")
```

---

## 5. Contratos de API REST (Backend FastAPI ↔ Frontend React 19)

Todas las respuestas de error siguen el estándar RFC 7807 (`application/problem+json`).
La autenticación se realiza vía header `Authorization: Bearer <JWT_TOKEN>`.

### 5.1 Autenticación (`/api/v1/auth`)

#### `POST /api/v1/auth/login`
- **Request Body (`application/json`):**
  ```json
  {
    "username": "admin@empresa.com",
    "password": "PasswordSeguro123!"
  }
  ```
- **Response 200 OK:**
  ```json
  {
    "access_token": "eyJhbGciOiJIUzI1NiIs...",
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
- **Response 200 OK:** Perfil del usuario autenticado.

---

### 5.2 Dispositivos Biométricos (`/api/v1/devices`)

#### `GET /api/v1/devices`
- **Query Params:** `status` (opcional: `online`, `offline`), `search` (alias o SN).
- **Response 200 OK:**
  ```json
  [
    {
      "id": "b8f0f09d-09aa-4038-a15e-e47137f7dc8d",
      "sn": "OMX6090086080100049",
      "alias": "Checador Puerta Principal",
      "ip_address": "192.168.1.211",
      "timezone": "America/Mexico_City",
      "firmware": "Ver 8.0.1.2-20160414",
      "pushver": "2.2.14",
      "device_name": "SilkFP-100TA",
      "mac": "00:17:61:10:03:3a",
      "user_count": 64,
      "fp_count": 283,
      "txn_count": 2976,
      "last_seen": "2026-09-18T16:08:45Z",
      "status": "online"
    }
  ]
  ```

#### `PATCH /api/v1/devices/{id}`
- **Request Body:**
  ```json
  {
    "alias": "Entrada Planta 1",
    "timezone": "America/Mexico_City"
  }
  ```

#### `POST /api/v1/devices/{id}/commands`
- **Propósito:** Encolar un comando arbitrario o predefinido (`REBOOT`, `CHECK`, `CLEAR LOG`, `INFO`).
- **Request Body:**
  ```json
  {
    "command_type": "REBOOT"
  }
  ```
- **Response 202 Accepted:**
  ```json
  {
    "cmd_id": 125,
    "state": "pending",
    "cmd_text": "REBOOT",
    "created_at": "2026-09-18T16:10:00Z"
  }
  ```

---

### 5.3 Personal y Enrolamiento (`/api/v1/users`)

#### `GET /api/v1/users`
- **Query Params:** `device_id`, `search`, `page`, `limit`.
- **Response 200 OK:**
  ```json
  {
    "total": 65,
    "page": 1,
    "limit": 20,
    "items": [
      {
        "id": "a1b2c3d4-0000-0000-0000-000000000001",
        "device_id": "b8f0f09d-09aa-4038-a15e-e47137f7dc8d",
        "pin": "268",
        "name": "Alma Natalia Arredondo Villegas",
        "priv": 0,
        "card": "",
        "group_no": 1,
        "is_active": true,
        "fingerprints_count": 1,
        "enrolled_fids": [8]
      }
    ]
  }
  ```

#### `POST /api/v1/users`
- **Request Body:**
  ```json
  {
    "device_id": "b8f0f09d-09aa-4038-a15e-e47137f7dc8d",
    "pin": "269",
    "name": "Carlos Mendoza Lopez",
    "priv": 0,
    "passwd": "",
    "card": "12345678"
  }
  ```
- **Acción Backend:** Guarda en PostgreSQL y crea comando `C:<ID>:DATA UPDATE USERINFO PIN=269\tName=Carlos Mendoza Lopez\tPri=0\tPasswd=\tCard=12345678\tGrp=1\tTZ=0001000000000000` para que el reloj lo descargue en el siguiente sondeo.

#### `POST /api/v1/users/{pin}/enroll-fingerprint`
- **Request Body:**
  ```json
  {
    "device_id": "b8f0f09d-09aa-4038-a15e-e47137f7dc8d",
    "fid": 8,
    "retry": 3,
    "overwrite": 1
  }
  ```
- **Acción Backend:** Encola comando `C:<ID>:ENROLL_FP PIN=269\tFID=8\tRETRY=3\tOVERWRITE=1`.

#### `DELETE /api/v1/users/{pin}`
- **Acción Backend:** Marca usuario inactivo en BD y encola `C:<ID>:DATA DELETE USERINFO PIN=269` en el reloj.

---

### 5.4 Asistencias y Feed en Vivo (`/api/v1/attendances`)

#### `GET /api/v1/attendances`
- **Query Params:** `start_date`, `end_date`, `pin`, `device_id`, `page`, `limit`.
- **Response 200 OK:**
  ```json
  {
    "total": 1250,
    "page": 1,
    "limit": 50,
    "items": [
      {
        "id": "e9a8f234-1111-2222-3333-444455556666",
        "pin": "27",
        "employee_name": "JESUS MARCOS RAMIREZ VE",
        "punch_time": "2026-09-18T13:45:02-06:00",
        "status": 0,
        "status_label": "Entrada",
        "verify_mode": 1,
        "verify_label": "Huella",
        "device_alias": "Checador Puerta Principal"
      }
    ]
  }
  ```

#### WebSocket Feed en Tiempo Real: `ws://host/api/v1/ws/attendances`
- **Conexión:** Frontend conecta vía WebSocket con token JWT en query param `?token=...`.
- **Mensaje Push transmitido al checar (formato JSON):**
  ```json
  {
    "event": "ATTENDANCE_PUNCH",
    "data": {
      "id": "e9a8f234-1111-2222-3333-444455556666",
      "pin": "27",
      "employee_name": "JESUS MARCOS RAMIREZ VE",
      "punch_time": "2026-09-18T13:45:02-06:00",
      "status": 0,
      "status_label": "Entrada",
      "verify_mode": 1,
      "device_alias": "Checador Puerta Principal"
    }
  }
  ```

---

### 5.5 Turnos y Horarios (`/api/v1/shifts`)

#### `GET /api/v1/shifts`
- **Response 200 OK:**
  ```json
  [
    {
      "id": "f5e4d3c2-b1a0-9876-5432-10fedcba9876",
      "nombre": "Turno Matutino Estándar",
      "hora_entrada": "08:00:00",
      "hora_salida": "17:00:00",
      "tolerancia_minutos": 10,
      "retardo_mayor_minutos": 30,
      "dias_laborales": [1, 2, 3, 4, 5],
      "is_active": true
    }
  ]
  ```

#### `POST /api/v1/shifts`
- **Request Body:**
  ```json
  {
    "nombre": "Turno Vespertino",
    "hora_entrada": "14:00:00",
    "hora_salida": "22:00:00",
    "tolerancia_minutos": 15,
    "retardo_mayor_minutos": 30,
    "dias_laborales": [1, 2, 3, 4, 5]
  }
  ```

#### `POST /api/v1/shifts/assign`
- **Request Body:**
  ```json
  {
    "user_id": "a1b2c3d4-0000-0000-0000-000000000001",
    "shift_id": "f5e4d3c2-b1a0-9876-5432-10fedcba9876",
    "start_date": "2026-09-01",
    "end_date": null
  }
  ```

---

### 5.6 Reportes y Consolidaciones (`/api/v1/reports`)

#### `GET /api/v1/reports/summaries`
- **Query Params:** `fecha_inicio`, `fecha_fin`, `pin`, `status`, `page`, `limit`.
- **Response 200 OK:**
  ```json
  {
    "total": 120,
    "page": 1,
    "limit": 30,
    "items": [
      {
        "id": "c1d2e3f4-5555-6666-7777-888899990000",
        "fecha": "2026-09-18",
        "employee_pin": "27",
        "employee_name": "JESUS MARCOS RAMIREZ VE",
        "shift_name": "Turno Matutino Estándar",
        "entrada": "2026-09-18T08:05:12-06:00",
        "salida": "2026-09-18T17:02:40-06:00",
        "horas_trabajadas": 8.95,
        "retardo_minutos": 0,
        "status": "normal",
        "notes": null
      }
    ]
  }
  ```

#### `POST /api/v1/reports/recalculate`
- **Request Body:**
  ```json
  {
    "fecha_inicio": "2026-09-01",
    "fecha_fin": "2026-09-18",
    "employee_pins": ["27", "268"]
  }
  ```
- **Response 202 Accepted:** Dispara tarea Celery `recalculate_summaries_range.delay(...)`.

#### `GET /api/v1/reports/export`
- **Query Params:** Mismos que summaries + `format=xlsx|csv`.
- **Response:** Archivo binario para descarga directa.

---

## 6. Arquitectura del Motor Celery y Lógica de Negocio

El sistema ejecuta dos procesos Celery:
1. **Celery Worker:** Consume colas de tareas transaccionales inmediatas y de cálculo intensivo.
2. **Celery Beat:** Planificador periódico (cron interno).

### 6.1 Algoritmo de Cálculo Diario de Asistencia (`summary_calculator.py`)

Para cada empleado activo y cada fecha evaluada:
1. **Determinar Turno Aplicable:**
   Buscar en `user_shifts` la regla activa para la fecha. Si no tiene turno asignado, clasificar checadas sin regla (`incidencia`).
2. **Verificar Día Laborable:**
   Si el día de la semana (1=Lunes .. 7=Domingo) no está en `shift.dias_laborales`, registrar estado `dia_libre` (a menos que existan marcas, en cuyo caso es tiempo extra/incidencia).
3. **Buscar Marcas de Entrada y Salida:**
   - Intervalo de entrada: `[hora_entrada - 2 horas, hora_entrada + 3 horas]`. Se toma la **primera marca válida** como `entrada`.
   - Intervalo de salida: `[hora_salida - 1 hora, hora_salida + 4 horas]`. Se toma la **última marca válida** como `salida`.
4. **Evaluación de Asistencia:**
   - **Caso Falta:** Si no existe ninguna marca en toda la jornada -> `status = FALTA`, `horas_trabajadas = 0`.
   - **Caso Retardo:**
     - Si `entrada > (hora_entrada + tolerancia_minutos)`:
       `retardo_minutos = (entrada - hora_entrada).total_seconds() / 60`.
       `status = RETARDO`.
     - Si `entrada <= (hora_entrada + tolerancia_minutos)`:
       `retardo_minutos = 0`.
       `status = NORMAL`.
   - **Caso Incidencia:**
     - Si hay `entrada` pero no hay `salida` (o viceversa).
     - Si `retardo_minutos > shift.retardo_mayor_minutos`.
5. **Cálculo de Horas Efectivas:**
   `horas_trabajadas = (salida - entrada).total_seconds() / 3600.0`.
6. **Guardado Idempotente:**
   Upsert en `attendance_summaries` con clave `(fecha, employee_pin)`.

### 6.2 Monitor de Dispositivos (`device_monitor.py`)
- **Frecuencia:** Cada 60 segundos vía Celery Beat.
- **Lógica:**
  ```sql
  UPDATE devices
  SET status = 'offline'
  WHERE status = 'online'
    AND (last_seen IS NULL OR last_seen < NOW() - INTERVAL '90 seconds');
  ```

---

## 7. Seguridad, Criptografía y Configuración de Red

### 7.1 Cifrado de Plantillas Biométricas (AES-256-GCM)
Las plantillas dactilares (`TMP`) contienen vectores biométricos sensibles.
- El módulo `backend/app/core/crypto.py` implementa cifrado simétrico con `AES-256-GCM` utilizando una llave derivada de 32 bytes (`AES_SECRET_KEY`).
- Cada registro almacena un string estructurado: `base64(iv:tag:ciphertext)`.
- En ninguna circunstancia se almacenan plantillas dactilares en texto plano en la base de datos.

### 7.2 Configuración Nginx (`nginx/conf.d/adms.conf`)

El gateway Nginx gestiona tanto las conexiones HTTP planas de los terminales físicos en el puerto 8080 como las conexiones HTTPS seguras y WebSockets de la interfaz web administrativa:

```nginx
upstream backend_api {
    server backend:8000;
}

upstream frontend_app {
    server frontend:80;
}

server {
    listen 8080 default_server;
    server_name _;

    # Logs específicos para depuración de protocolo ADMS
    access_log /var/log/nginx/adms_access.log combined;
    error_log /var/log/nginx/adms_error.log warn;

    client_max_body_size 50M;

    # Endpoints de ZKTeco SilkFP-100TA
    location /iclock/ {
        proxy_pass http://backend_api;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 120s;
        proxy_send_timeout 120s;
    }

    # API REST administrativa
    location /api/ {
        proxy_pass http://backend_api;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }

    # WebSocket Feed en Vivo
    location /api/v1/ws/ {
        proxy_pass http://backend_api;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "Upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 3600s;
    }

    # Frontend React 19 SPA
    location / {
        proxy_pass http://frontend_app;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

---

## 8. Orquestación Docker Compose (`docker-compose.yml`)

El entorno unificado cuenta con 6 servicios interconectados:

```yaml
version: "3.9"

services:
  db:
    image: postgres:16-alpine
    container_name: adms_postgres
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-adms_db}
      POSTGRES_USER: ${POSTGRES_USER:-adms_user}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-adms_password}
    volumes:
      - pgdata:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-adms_user} -d ${POSTGRES_DB:-adms_db}"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7.4-alpine
    container_name: adms_redis
    restart: unless-stopped
    command: redis-server --appendonly yes
    volumes:
      - redisdata:/data
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5

  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    container_name: adms_backend
    restart: unless-stopped
    env_file: .env
    depends_on:
      db:
        condition: service_healthy
      redis:
        condition: service_healthy
    ports:
      - "8000:8000"

  celery_worker:
    build:
      context: ./backend
      dockerfile: Dockerfile.celery
    container_name: adms_celery_worker
    restart: unless-stopped
    command: celery -A app.workers.celery_app worker -l INFO -c 4
    env_file: .env
    depends_on:
      db:
        condition: service_healthy
      redis:
        condition: service_healthy

  celery_beat:
    build:
      context: ./backend
      dockerfile: Dockerfile.celery
    container_name: adms_celery_beat
    restart: unless-stopped
    command: celery -A app.workers.celery_app beat -l INFO
    env_file: .env
    depends_on:
      redis:
        condition: service_healthy

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    container_name: adms_frontend
    restart: unless-stopped

  nginx:
    build:
      context: ./nginx
      dockerfile: Dockerfile
    container_name: adms_nginx
    restart: unless-stopped
    ports:
      - "8080:8080"
    depends_on:
      - backend
      - frontend

volumes:
  pgdata:
  redisdata:
```
