# Despliegue en producción

Instalación limpia en el servidor de la planta: base vacía, sin trabajadores ni relojes. Los relojes y los
trabajadores se dan de alta después.

Probado el 17 de diciembre de 2026 en una copia aislada:
- instalación desde cero;
- creación del administrador y su primer inicio de sesión;
- segunda corrida (actualización) con respaldo previo automático;
- restauración de un respaldo diario.

## Qué cambia respecto a desarrollo

| | Desarrollo (`docker-compose.yml`) | Producción (`docker-compose.prod.yml`) |
|---|---|---|
| Código | Montado desde la carpeta (`./backend:/app`) | Dentro de la imagen |
| Modo | `DEBUG=true`: el SQL va a los logs | `DEBUG=false`. El sistema **no arranca** con DEBUG, con claves de ejemplo o con CORS abierto |
| Base y Redis | Puertos en 127.0.0.1 | Sin puertos publicados; Redis con contraseña |
| Entrada | Un solo puerto 8080 para todo | **8080 solo relojes** (`/iclock/`); **8081 solo pantalla web** para Caddy |
| Documentación de la API | `/api/docs` | Oculta |
| Sesión | 30 días | 12 horas |
| Contraseña de ejemplo | Funciona | Rechazada |
| Administradores | Doble verificación obligatoria | Doble verificación obligatoria |

## Requisitos del servidor

- Linux con Docker y Docker Compose v2, `git`, `curl` y `python3` (o `openssl`).
- IP fija dentro de la red de los relojes.
- Caddy (en el mismo servidor o en otro) y el DNS de `adm.airibuz.net` apuntando a Caddy.
- Hora del servidor sincronizada (NTP).

## Instalación

```bash
git clone git@github.com:jesmar81/adms-airibuz.git
cd adms-airibuz
./scripts/instalar_produccion.sh
```

El script hace todo en orden:

1. Crea `.env` desde `.env.production.example` con **claves aleatorias nuevas** (base, rol de la aplicación, Redis,
   sesiones y cifrado). Si `.env` ya existe, lo usa.
2. Construye las imágenes y levanta la base.
3. Si ya había datos, saca un respaldo `pre_actualizacion_*.dump` antes de migrar.
4. Aplica las migraciones y pone la contraseña del rol sin privilegios `adms_app`.
5. Levanta todo y verifica:
   - la pantalla web responde;
   - el puerto de relojes solo atiende `/iclock/`.
6. Si no hay administrador real, pide correo, nombre y contraseña (mínimo 12 caracteres), y borra la cuenta de
   ejemplo `admin@empresa.com`.

En el primer inicio de sesión, el sistema obliga a escanear el QR con **Google Authenticator** y muestra
**10 códigos de recuperación**. Imprímelos y guárdalos.

**Guarda una copia de `.env` fuera del servidor**, en especial `AES_SECRET_KEY`. Sin ella, las huellas y la doble
verificación de un respaldo no se pueden descifrar.

Para actualizar después: `git pull && ./scripts/instalar_produccion.sh`. No borra datos y saca un respaldo antes.

## Caddy (HTTPS)

Copia el bloque de `deploy/Caddyfile.ejemplo` al Caddyfile y recarga Caddy (`caddy reload`). Caddy obtiene el
certificado solo.

- **Caddy en este mismo servidor:** `reverse_proxy 127.0.0.1:8081`. Es el valor por defecto; no hay que cambiar nada.
- **Caddy en otro servidor:**
  1. Pon `ADMS_WEB_BIND=<IP de este servidor>` en `.env`.
  2. Usa `reverse_proxy <IP>:8081` en Caddy.
  3. En el firewall, abre el 8081 **solo** para la IP de Caddy.

Caddy responde 404 a `/iclock/`, así que los relojes nunca pasan por internet.

## Relojes

En cada reloj (menú Comunicación → Servidor en la nube / ADMS):

| Campo | Valor |
|---|---|
| Dirección del servidor | IP del servidor dentro de la planta |
| Puerto | `8080` |
| HTTPS | Apagado (el reloj no lo soporta; ver "Red" abajo) |

Al conectarse, el reloj aparece **en cuarentena** en Terminales. Autorízalo desde la pantalla. La primera IP de la
que llega queda amarrada: si después llega otro equipo con el mismo número de serie desde otra IP, se rechaza.

## Red y firewall

- Puerto **8080**: solo desde la red de relojes. Pon `ADMS_RELOJES_BIND=<IP del servidor en esa red>` en `.env`, o
  restringe el puerto en el firewall.
- Puerto **8081**: solo Caddy.
- Ningún otro puerto del sistema queda publicado.
- Recomendado:
  - una VLAN para relojes y servidor;
  - reserva DHCP (IP fija) para cada reloj.

## Respaldos

- **Diarios a las 02:30**, en la carpeta `RESPALDOS_CARPETA` (por defecto `./backups`, con permisos 700).
- **Se conservan 15 días** (`RESPALDO_DIAS`).
- Si no hay respaldo correcto en 26 horas, aparece un aviso en la pantalla (y llega por correo si configuras SMTP).
- Copia la carpeta a otro equipo o a almacenamiento externo. Si se daña el disco del servidor, se pierden los
  respaldos que estén en él.

### Restaurar un respaldo

```bash
DC="docker compose -f docker-compose.prod.yml"
$DC stop backend celery_worker celery_beat
$DC exec -T db psql -U adms_user -d postgres -c "DROP DATABASE adms_db" -c "CREATE DATABASE adms_db"
$DC exec -T db pg_restore -U adms_user -d adms_db --exit-on-error < backups/adms_AAAAMMDD_HHMMSS.dump
./scripts/instalar_produccion.sh        # pone la contraseña de adms_app y levanta todo
```

Haz un simulacro antes de arrancar (en una base de prueba, como `adms_restore`). Un respaldo que nunca se ha
restaurado no está probado.

## Doble verificación

| Situación | Qué hacer |
|---|---|
| Cambió de celular | Seguridad → Mi Cuenta → Cambiar de celular. Pide la contraseña y un código actual |
| Perdió el celular | Entra con un código de recuperación y luego cambia de celular |
| Perdió el celular y los códigos | Otro administrador: Seguridad → Usuarios → **Restablecer 2FA** |
| Cuenta bloqueada por 5 intentos fallidos | Se desbloquea sola en 15 minutos, o con **Restablecer 2FA** |

## Lista de arranque

1. Correr `instalar_produccion.sh` y crear el administrador.
2. Entrar y configurar Google Authenticator.
3. En Cumplimiento → Parámetros, capturar los datos del patrón:
   - razón social, RFC, registro patronal y domicilio;
   - responsable y correo de datos personales.
4. Crear los turnos.
5. Importar a los trabajadores, desde Excel o desde Frappe.
6. Imprimir los avisos de privacidad y recabar las firmas de consentimiento (Cumplimiento → Privacidad).
7. Conectar y autorizar los relojes y enrolar las huellas. Solo se pueden enrolar los trabajadores que ya firmaron.
8. Capturar los secretos de Frappe (webhook, reclamaciones y trabajadores).
9. Hacer un simulacro de restauración.
10. El flujo de nómina se activa a partir del **4 de enero de 2027**.
