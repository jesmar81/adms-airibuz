from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.adms.router import router as adms_router
from app.api.v1.api_router import api_v1_router
from app.core.config import settings
from app.core.redis import close_redis_pool, get_redis_pool

logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("adms.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gestión del ciclo de vida de la aplicación FastAPI."""
    logger.info(f"Iniciando {settings.PROJECT_NAME} en entorno {settings.ENVIRONMENT}...")
    try:
        get_redis_pool()
        logger.info("Pool de conexiones a Redis inicializado.")
    except Exception as e:
        logger.warning(f"No se pudo inicializar pool de Redis al arrancar: {e}")

    yield

    logger.info("Apagando servicios...")
    await close_redis_pool()
    logger.info("Pool de Redis liberado.")


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Motor del Protocolo ADMS/PUSH para ZKTeco SilkFP-100TA con FastAPI, Celery y PostgreSQL",
    version="1.0.0",
    lifespan=lifespan,
    # En producción no se publica la documentación interactiva de la API.
    docs_url=None if settings.es_produccion else "/api/docs",
    redoc_url=None if settings.es_produccion else "/api/redoc",
    openapi_url=None if settings.es_produccion else "/api/openapi.json",
)

# Configuración CORS
_origenes = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
if _origenes:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origenes,
        allow_credentials="*" not in _origenes,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

# Montar Rutas del Motor ADMS (/iclock/cdata, /iclock/getrequest, /iclock/devicecmd)
app.include_router(adms_router)

# Montar Rutas de la API REST y WebSockets (/api/v1/*)
app.include_router(api_v1_router)


@app.get("/health", tags=["Health"])
async def health_check():
    """Endpoint de salud del servicio backend."""
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "environment": settings.ENVIRONMENT,
    }


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Excepción no manejada en {request.method} {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Error interno del servidor", "type": type(exc).__name__},
    )
