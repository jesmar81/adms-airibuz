# ADMS Reloj Checador — ZKTeco SilkFP-100TA Gateway & Time Attendance System

[![Python](https://img.shields.io/badge/Python-3.12%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB.svg)](https://react.dev/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791.svg)](https://www.postgresql.org/)
[![Redis](https://img.shields.io/badge/Redis-7-DC382D.svg)](https://redis.io/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED.svg)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-Proprietary-green.svg)](#)

Sistema integral de control de asistencia de grado empresarial para terminales biométricas **ZKTeco SilkFP-100TA** (y terminales compatibles con los protocolos ZK PUSH / ADMS, TimeWorks y ZKTime Platinum). Proporciona un gateway HTTP inverso de alto rendimiento, decodificación del protocolo PUSH en crudo, canal de telemetría WebSocket en tiempo real, consolidación determinista de turnos laborales con tolerancia y cifrado militar **AES-256-GCM** para la protección de plantillas biométricas dactilares.

---

## Tabla de Contenidos

1. [Descripción General](#descripción-general)
2. [Arquitectura del Sistema](#arquitectura-del-sistema)
3. [Stack Tecnológico](#stack-tecnológico)
4. [Instalación y Despliegue en 1 Paso](#instalación-y-despliegue-en-1-paso)
5. [Credenciales por Defecto y Accesos](#credenciales-por-defecto-y-accesos)
6. [URLs y Puertos del Ecosistema](#urls-y-puertos-del-ecosistema)
7. [Comandos Operativos de Mantenimiento](#comandos-operativos-de-mantenimiento)
8. [Estructura del Repositorio](#estructura-del-repositorio)
9. [Documentación Complementaria](#documentación-complementaria)

---

## Descripción General

Los sistemas legados de ZKTeco (como *TimeWorks*, *WDMS* o *ZKTime Platinum*) dependen habitualmente de infraestructuras obsoletas, licenciamiento restrictivo y bases de datos monolíticas sin soporte moderno en la nube.

**ADMS Reloj Checador** fue diseñado desde cero para sustituir estos sistemas mediante:
- **Listener ADMS / PUSH Nativo**: Capacidad para recibir transacciones `ATTLOG` (asistencias) y `OPERLOG` (altas y huellas) directamente desde terminales físicas a través del protocolo HTTP plano de ZKTeco.
- **Idempotencia Estricta**: Prevención absoluta de registros duplicados en checadas concurrentes mediante restricciones compuestas en PostgreSQL (`device_id`, `pin`, `punch_time`).
- **Enrolamiento Biométrico Remoto**: Interfaz de enrolamiento asistido con visualizador de 10 dedos (SilkID) y calibración en 3 toques enviando directivas `ENROLL_FP`.
- **Criptografía AES-256-GCM**: Cifrado simétrico autenticado de cada plantilla dactilar ZKFP (`TMP`) previo a su almacenamiento en base de datos.
- **Mission Control en Tiempo Real**: Feed de marcajes en vivo mediante WebSockets con latencia sub-100ms y campanada sonora web configurable.
- **Motor Determinista de Pre-Nómina**: Consolidación automática de jornadas con tolerancia de gracia (10 min), retardo mayor y exportación a Excel / CSV con BOM UTF-8.

---

## Arquitectura del Sistema

```mermaid
flowchart TD
    subgraph Hardware["Terminales Biométricas"]
        ZK["ZKTeco SilkFP-100TA<br/>(Protocolo PUSH / ADMS)"]
    end

    subgraph Perímetro["Perímetro y Gateway"]
        NGINX["Nginx Gateway (:8080)<br/>adms_gateway"]
    end

    subgraph BackendCluster["Capa de Servicios Backend"]
        FASTAPI["FastAPI Engine (:8000)<br/>adms_backend"]
        CELERY_W["Celery Workers (x4)<br/>adms_celery_worker"]
        CELERY_B["Celery Beat (Cron)<br/>adms_celery_beat"]
    end

    subgraph Almacenamiento["Persistencia y Mensajería"]
        PG[("PostgreSQL 16<br/>adms_postgres")]
        REDIS[("Redis 7 Pub/Sub & Broker<br/>adms_redis")]
    end

    subgraph FrontendApp["Frontend SPA"]
        REACT["React 19 + Tailwind CSS<br/>adms_frontend"]
    end

    ZK -->|HTTP POST /iclock/cdata| NGINX
    ZK -->|HTTP GET /iclock/getrequest| NGINX
    REACT -->|HTTP REST /api/v1| NGINX
    REACT -->|WebSocket /api/v1/ws/attendances| NGINX

    NGINX -->|Proxy /iclock/ y /api/| FASTAPI
    NGINX -->|Proxy /| REACT

    FASTAPI -->|Lectura / Escritura Asyncpg| PG
    FASTAPI -->|Eventos Pub/Sub adms:events:attendance| REDIS
    FASTAPI -->|Encolar Tareas de Jornada| REDIS

    CELERY_W -->|Consumir Tareas| REDIS
    CELERY_W -->|Consolidar Resúmenes| PG
    CELERY_B -->|Schedules Periódicos| REDIS
```

---

## Stack Tecnológico

| Capa | Tecnología | Propósito |
| :--- | :--- | :--- |
| **Gateway / Reverse Proxy** | Nginx 1.25 Alpine | Terminación HTTP en `:8080`, enrutamiento de `/iclock/`, `/api/`, WebSockets y Frontend SPA. |
| **Backend REST & ADMS** | FastAPI 0.115+ (Python 3.12) | Servidor asíncrono ASGI, parsing de tramas PUSH y seguridad JWT. |
| **Base de Datos** | PostgreSQL 16 Alpine | Motor relacional con índices únicos de idempotencia y extensiones UUID. |
| **ORM / Acceso a BD** | SQLAlchemy 2.0 + Asyncpg | Mapeo objeto-relacional asíncrono de alto desempeño y migraciones con Alembic. |
| **Caché y Broker** | Redis 7 Alpine | Bus de eventos Pub/Sub para streaming en vivo y cola Celery. |
| **Procesamiento en Segundo Plano** | Celery 5.4 + Celery Beat | Motor determinista de cálculo de nómina y monitoreo periódico de terminales. |
| **Frontend Web** | React 19, TypeScript, Vite | Panel administrativo SPA, Mission Control, diseño modular shadcn/ui. |
| **Estilos y UI** | Tailwind CSS 3.4, Lucide Icons | Interfaz moderna en modo oscuro, animaciones fluidas y diseño responsivo. |
| **Criptografía** | PyCryptodome / Cryptography (AES-GCM) | Cifrado militar con autenticación de integridad de 128 bits para plantillas biométricas. |

---

## Instalación y Despliegue en 1 Paso

### Prerrequisitos
- **Docker Engine** 24.0 o superior instalado.
- **Docker Compose** v2.20 o superior.
- Puertos libres en el host: `8080` (Gateway Nginx), `8000` (FastAPI Docs opcional), `5432` (PostgreSQL), `6379` (Redis).

### Despliegue Inmediato

1. **Clonar o situarse en el directorio del proyecto**:
   ```bash
   cd /home/jesus/proyectos/python/adms-airibuz
   ```

2. **Inicializar variables de entorno**:
   Si no existe un archivo `.env`, se puede copiar el ejemplo:
   ```bash
   cp .env.example .env
   ```

3. **Construir y levantar el cluster completo con Docker Compose**:
   ```bash
   docker compose up -d --build
   ```

4. **Verificar el estado de salud de los 7 contenedores**:
   ```bash
   docker compose ps
   ```
   *Todos los servicios (`adms_postgres`, `adms_redis`, `adms_backend`, `adms_celery_worker`, `adms_celery_beat`, `adms_frontend`, `adms_gateway`) deben figurar en estado `Up` o `healthy`.*

5. **Aplicar migraciones de base de datos** (si no se aplicaron automáticamente al arranque):
   ```bash
   docker compose exec backend alembic upgrade head
   ```

---

## Credenciales por Defecto y Accesos

El sistema incluye una cuenta administrativa predeterminada inicializada en la configuración:

| Parámetro | Valor por Defecto |
| :--- | :--- |
| **Usuario / Email** | `admin@empresa.com` |
| **Contraseña** | `PasswordSeguro123!` |
| **Rol** | Administrador General (`admin`) |

> [!WARNING]
> En entornos de producción, cambie inmediatamente la contraseña inicial y regenere las claves `SECRET_KEY` y `AES_SECRET_KEY` en el archivo `.env`.

---

## URLs y Puertos del Ecosistema

Toda la plataforma se encuentra unificada a través del Gateway Nginx en el puerto **`8080`**:

| Servicio / Endpoint | URL de Acceso | Descripción |
| :--- | :--- | :--- |
| **Frontend Web SPA** | [http://localhost:8080](http://localhost:8080) | Panel de control general, Mission Control, RRHH y Nómina. |
| **Listener ADMS / PUSH** | `http://<IP_HOST>:8080/iclock/cdata` | Dirección a configurar en los relojes checadores ZKTeco. |
| **Interactive API Docs (Swagger)** | [http://localhost:8080/api/docs](http://localhost:8080/api/docs) o [http://localhost:8000/api/docs](http://localhost:8000/api/docs) | Documentación interactiva OpenAPI de los endpoints REST v1. |
| **ReDoc API Documentation** | [http://localhost:8080/api/redoc](http://localhost:8080/api/redoc) | Especificación OpenAPI en formato técnico ReDoc. |
| **Canal WebSocket de Asistencia** | `ws://localhost:8080/api/v1/ws/attendances` | Streaming continuo de checadas para clientes reactivos. |
| **Healthcheck Backend** | [http://localhost:8080/health](http://localhost:8080/health) | Estado del servicio backend y verificación de dependencias. |

---

## Comandos Operativos de Mantenimiento

### Inspección de Logs en Vivo
```bash
# Ver logs de todo el cluster
docker compose logs -f

# Ver logs exclusivos del Listener ADMS y peticiones del reloj ZKTeco
docker compose logs -f gateway backend

# Ver logs de tareas de Celery (consolidación de jornadas y cálculo de pre-nómina)
docker compose logs -f celery_worker celery_beat
```

### Gestión de Base de Datos y Migraciones (Alembic)
```bash
# Ejecutar migraciones pendientes a la última versión
docker compose exec backend alembic upgrade head

# Crear una nueva revisión de migración tras modificar modelos SQLAlchemy
docker compose exec backend alembic revision --autogenerate -m "nombre_del_cambio"

# Ver historial de migraciones aplicadas
docker compose exec backend alembic history
```

### Ejecución de Suites de Pruebas Automatizadas
El backend cuenta con una batería completa de pruebas unitarias y de integración que validan el protocolo PUSH, el parser y el cifrado:
```bash
# Ejecutar pruebas dentro del contenedor de backend
docker compose exec backend pytest -v

# Ejecutar pruebas con reporte de cobertura
docker compose exec backend pytest --cov=app -v
```

### Reinicio y Detención del Sistema
```bash
# Reiniciar un servicio específico (ej. backend)
docker compose restart backend

# Detener los contenedores preservando datos de Postgres y Redis
docker compose down

# Detener y purgar volúmenes de datos (RESET COMPLETO DE FÁBRICA)
docker compose down -v
```

---

## Estructura del Repositorio

```text
adms-airibuz/
├── .env.example                  # Plantilla de variables de configuración
├── docker-compose.yml            # Definición del cluster multi-contenedor
├── README.md                     # Documentación general y arranque rápido
├── PROTOCOLO_ADMS_CRUDO.md       # Evidencia y capturas de paquetes de red reales
├── docs/                         # Documentación técnica y manuales de usuario
│   ├── MANUAL_RRHH.md            # Guía operativa para Recursos Humanos y Nómina
│   ├── GUIA_CONFIGURACION_ZKTECO.md # Manual técnico para terminales SilkFP-100TA
│   └── ARQUITECTURA_API.md       # Catálogo REST v1, WebSockets y Protocolo PUSH
├── backend/                      # Núcleo del servidor FastAPI + Celery
│   ├── alembic/                  # Versionado de esquemas PostgreSQL
│   ├── app/
│   │   ├── api/
│   │   │   ├── adms/             # Handshake, Parser y Command Builder ZKTeco
│   │   │   └── v1/               # Controladores REST (/devices, /users, etc.)
│   │   ├── core/                 # Configuración, Criptografía AES y Redis Pool
│   │   ├── models/               # Modelos SQLAlchemy 2.0
│   │   ├── schemas/              # Validación Pydantic v2
│   │   └── workers/              # Tareas programadas y distribuidas Celery
│   ├── requirements.txt          # Dependencias Python
│   └── tests/                    # Tests unitarios y de integración
├── frontend/                     # Aplicación SPA React 19
│   ├── src/
│   │   ├── api/                  # Clientes Axios / Fetch tipados
│   │   ├── components/           # Componentes UI (Visualizador huellas, Tablas)
│   │   ├── pages/                # Vistas principales (Dashboard, Live, etc.)
│   │   └── types/                # Interfaces y tipos TypeScript
│   └── package.json              # Dependencias de Node.js
└── nginx/                        # Configuración del Gateway HTTP
    ├── conf.d/adms.conf          # Reglas de proxy reverso y WebSockets
    └── nginx.conf                # Configuración global del worker Nginx
```

---

## Documentación Complementaria

Para información especializada, consulte los documentos correspondientes en la carpeta `docs/`:
- **Manual de Operación de Recursos Humanos**: Instrucciones para gestión de personal, enrolamiento remoto de huellas digitales, turnos e incidencias (`docs/MANUAL_RRHH.md`).
- **Guía de Conexión de Terminales ZKTeco**: Parametrización en pantalla física del reloj SilkFP-100TA y resolución del desfase de zona horaria (`docs/GUIA_CONFIGURACION_ZKTECO.md`).
- **Especificación Técnica y Arquitectura de API**: Especificación detallada de endpoints ADMS, REST v1, WebSockets y algoritmos criptográficos (`docs/ARQUITECTURA_API.md`).
