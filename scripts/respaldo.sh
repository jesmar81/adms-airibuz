#!/bin/sh
# Respaldo diario de la base de ADMS en ./backups (montada en /backups).
# - Un archivo por día: adms_AAAAMMDD_HHMMSS.dump (formato custom de pg_dump, comprimido).
# - Se verifica que el archivo se pueda leer con pg_restore antes de darlo por bueno.
# - Se conservan solo los de los últimos RESPALDO_DIAS días (15 por omisión).
# - Deja /backups/ultimo_respaldo.json para que el sistema muestre el estado y avise si falla.
set -u
HORA="${RESPALDO_HORA:-02:30}"
DIAS="${RESPALDO_DIAS:-15}"
DIR=/backups
export PGPASSWORD="${POSTGRES_PASSWORD}"
umask 077

estado() {  # $1=ok|error  $2=archivo  $3=bytes  $4=mensaje
  printf '{"estado":"%s","archivo":"%s","bytes":%s,"mensaje":"%s","fecha":"%s","conservar_dias":%s}\n' \
    "$1" "$2" "${3:-0}" "$4" "$(date -Iseconds)" "$DIAS" > "$DIR/ultimo_respaldo.json.tmp" \
    && mv "$DIR/ultimo_respaldo.json.tmp" "$DIR/ultimo_respaldo.json"
}

respaldar() {
  f="adms_$(date +%Y%m%d_%H%M%S).dump"
  if pg_dump -h db -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -Fc -f "$DIR/$f.tmp" 2>"$DIR/.error"; then
    if pg_restore -l "$DIR/$f.tmp" >/dev/null 2>>"$DIR/.error"; then
      mv "$DIR/$f.tmp" "$DIR/$f"
      bytes=$(wc -c < "$DIR/$f" | tr -d ' ')
      estado ok "$f" "$bytes" "Respaldo verificado"
      echo "$(date -Iseconds) respaldo OK $f ($bytes bytes)"
    else
      rm -f "$DIR/$f.tmp"; estado error "$f" 0 "El archivo no se pudo verificar"
      echo "$(date -Iseconds) ERROR: respaldo no verificable"; cat "$DIR/.error"
    fi
  else
    rm -f "$DIR/$f.tmp"; estado error "$f" 0 "$(head -c 300 "$DIR/.error" | tr '"\n' "' ")"
    echo "$(date -Iseconds) ERROR en pg_dump"; cat "$DIR/.error"
  fi
  rm -f "$DIR/.error"
  # Retención: borra respaldos automáticos con más de DIAS días.
  find "$DIR" -maxdepth 1 -name 'adms_*.dump' -mmin +$((DIAS * 1440)) -print -delete
}

mkdir -p "$DIR"
# Al arrancar: si no hay respaldo de hoy, hacerlo de una vez.
ls "$DIR"/adms_"$(date +%Y%m%d)"_*.dump >/dev/null 2>&1 || respaldar
while true; do
  ahora=$(date +%s)
  objetivo=$(date -d "$(date +%Y-%m-%d) $HORA" +%s 2>/dev/null)
  [ "$objetivo" -le "$ahora" ] && objetivo=$((objetivo + 86400))
  sleep $((objetivo - ahora))
  respaldar
done
