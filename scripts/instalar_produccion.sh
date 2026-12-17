#!/usr/bin/env bash
# Instala ADMS en un servidor NUEVO con la base vacía, o actualiza una instalación existente
# (vuelve a correr: construye, migra y reinicia sin borrar datos).
#
#   git clone git@github.com:jesmar81/adms-airibuz.git && cd adms-airibuz
#   ./scripts/instalar_produccion.sh
set -euo pipefail
cd "$(dirname "$0")/.."
DC="docker compose -f docker-compose.prod.yml"
clave() { python3 -c 'import secrets; print(secrets.token_hex(32))' 2>/dev/null || openssl rand -hex 32; }

# 1. Configuración: genera .env con claves aleatorias si no existe.
if [ ! -f .env ]; then
  echo "→ Generando .env con claves nuevas"
  umask 077
  PG=$(clave); APP=$(clave); RD=$(clave)
  sed -e "s/^POSTGRES_PASSWORD=__GENERAR__/POSTGRES_PASSWORD=$PG/" \
      -e "s/^ADMS_APP_PASSWORD=__GENERAR__/ADMS_APP_PASSWORD=$APP/" \
      -e "s/^REDIS_PASSWORD=__GENERAR__/REDIS_PASSWORD=$RD/" \
      -e "s/__POSTGRES_PASSWORD__/$PG/g; s/__ADMS_APP_PASSWORD__/$APP/g; s/__REDIS_PASSWORD__/$RD/g" \
      -e "s/^SECRET_KEY=__GENERAR__/SECRET_KEY=$(clave)/" \
      -e "s/^AES_SECRET_KEY=__GENERAR__/AES_SECRET_KEY=$(clave)/" \
      -e "s/__UID__/$(id -u)/; s/__GID__/$(id -g)/" \
      .env.production.example > .env
  echo "  Listo. Guarda una copia de .env (sobre todo AES_SECRET_KEY) FUERA de este servidor."
else
  echo "→ Usando el .env existente"
fi
grep -q "^[A-Z_]*=.*__[A-Z_]*__" .env && { echo "ERROR: .env todavía tiene valores __GENERAR__"; exit 1; }
grep -q "^ENVIRONMENT=production" .env || { echo "ERROR: .env no es de producción (ENVIRONMENT=production)"; exit 1; }
val() { grep -m1 "^$1=" .env | cut -d= -f2-; }
POSTGRES_USER=$(val POSTGRES_USER); POSTGRES_DB=$(val POSTGRES_DB); ADMS_APP_PASSWORD=$(val ADMS_APP_PASSWORD)
RESPALDOS_CARPETA=$(val RESPALDOS_CARPETA)

CARPETA="${RESPALDOS_CARPETA:-./backups}"
mkdir -p "$CARPETA" && chmod 700 "$CARPETA"

# 2. Imágenes, base y Redis.
echo "→ Construyendo imágenes"
$DC build
$DC up -d db redis
echo "→ Esperando a la base"
until $DC exec -T db pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null 2>&1; do sleep 2; done

# 3. Respaldo previo si ya hay datos, y migraciones.
if $DC exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select 1 from information_schema.tables where table_name='alembic_version'" | grep -q 1; then
  f="$CARPETA/pre_actualizacion_$(date +%Y%m%d_%H%M%S).dump"
  echo "→ Respaldo antes de migrar: $f"
  $DC exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "$f"
fi
echo "→ Migraciones"
$DC run --rm --no-deps backend alembic upgrade head

# 4. Contraseña del rol sin privilegios (idempotente).
$DC exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -q \
  -c "ALTER ROLE adms_app PASSWORD '$ADMS_APP_PASSWORD'"

# 5. Todo arriba y verificación.
$DC up -d
echo "→ Verificando"
for i in $(seq 1 30); do
  curl -fsS "http://127.0.0.1:8081/health" >/dev/null 2>&1 && break; sleep 2
done
curl -fsS "http://127.0.0.1:8081/health" >/dev/null && echo "  Pantalla web (8081): OK" || { echo "  ERROR: la pantalla web no responde"; $DC logs --tail 40 backend; exit 1; }
[ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/)" = "404" ] && echo "  Puerto de relojes (8080): OK, solo /iclock/"

# 6. Primer administrador (solo si sigue la cuenta de ejemplo o no hay superadministrador).
if $DC exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc \
   "select count(*) from user_profiles where is_superadmin and username <> 'admin@empresa.com'" | grep -qx 0; then
  echo "→ Crea el administrador"
  $DC exec backend python scripts/crear_admin.py
fi
echo
echo "Instalación lista. Siguiente: el bloque de deploy/Caddyfile.ejemplo en Caddy, y dar de alta los relojes."
