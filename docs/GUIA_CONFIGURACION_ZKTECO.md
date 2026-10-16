# Guía Técnica de Configuración para Terminales Físicas ZKTeco SilkFP-100TA
## Protocolo ZKTeco PUSH / ADMS (TimeWorks / ZKTime Platinum)

Esta guía técnica está destinada a ingenieros de campo, administradores de red y personal de soporte de TI encargados de la instalación, parametrización y puesta en marcha de terminales biométricas **ZKTeco SilkFP-100TA** (así como modelos compatibles de las series iClock, MB, IN y K con soporte de firmware PUSH/ADMS).

---

## Contenido de la Guía

1. [Topología de Red y Requisitos Previos](#1-topología-de-red-y-requisitos-previos)
2. [Configuración en la Pantalla del Reloj Checador (Menú Físico)](#2-configuración-en-la-pantalla-del-reloj-checador-menú-físico)
3. [El Ciclo de Vida del Handshake ZKTeco PUSH](#3-el-ciclo-de-vida-del-handshake-zkteco-push)
4. [Sincronización Horaria y Corrección del Desfase de Zona Horaria](#4-sincronización-horaria-y-corrección-del-desfase-de-zona-horaria)
5. [Auto-Registro de Dispositivos y Telemetría Periódica](#5-auto-registro-de-dispositivos-y-telemetría-periódica)
6. [Diagnóstico, Logs de Red y Troubleshooting de Campo](#6-diagnóstico-logs-de-red-y-troubleshooting-de-campo)

---

## 1. Topología de Red y Requisitos Previos

Las terminales ZKTeco operan bajo una arquitectura **Push**: la terminal es el cliente HTTP que inicia todas las conexiones hacia el servidor central. El servidor nunca abre conexiones TCP directas hacia el reloj, lo que permite atravesar routers y cortafuegos NAT sin necesidad de abrir puertos hacia la LAN donde reside el checador.

### 1.1. Requisitos de Infraestructura
- **Direccionamiento IP de la Terminal**: Se recomienda asignar una **IP Estática** o una reserva fija por DHCP en la red local.
- **Conectividad Saliente**: La terminal debe alcanzar la IP del host donde corre el Gateway Nginx en el puerto **`8080`**.
- **Protocolo de Transporte**: HTTP/1.1 plano (sin cifrado SSL/TLS en la capa de la terminal, ya que el firmware nativo SilkFP-100TA no soporta negociación TLS moderna). El perímetro seguro puede implementarse a nivel VPN o red LAN aislada de voz/datos/IoT.

---

## 2. Configuración en la Pantalla del Reloj Checador (Menú Físico)

Encienda el equipo ZKTeco SilkFP-100TA y acceda al menú de administración presionando la tecla **`[ M/OK ]`** (se requiere huella o contraseña de superadministrador si el equipo ya cuenta con personal enrolado).

```text
[ Menú Principal ]
   ├── Usuarios
   ├── Red ───► [ Configuración de Red ]
   │                ├── Ethernet (IP, Máscara, Gateway, DNS)
   │                └── Configuración Servidor en la Nube / ADMS ───► (Configurar aquí)
   ├── Sistema
   └── Datos
```

### 2.1. Configuración IP Local (Ethernet)
Navegue a: **`Red`** -> **`Ethernet`**:
- **Dirección IP**: Ej. `192.168.1.211`
- **Máscara de Subred**: Ej. `255.255.255.0`
- **Puerta de Enlace (Gateway)**: Ej. `192.168.1.1`
- **Servidor DNS**: Ej. `1.1.1.1` o el DNS interno de la empresa.

### 2.2. Configuración del Servidor ADMS / Servidor en la Nube
Navegue a: **`Red`** -> **`Config. Servidor en la Nube`** (en algunos firmwares aparece como **`Configuración ADMS`** o **`Configuración de Servidor Web`**):

| Parámetro en Pantalla | Valor Requerido | Justificación Técnica |
| :--- | :--- | :--- |
| **Habilitar Nombre de Dominio** | **NO** (Desactivado) | Evita problemas de resolución DNS en firmwares antiguos; se conecta directamente a la IP. Si cuenta con FQDN interno estable, puede activarlo. |
| **Dirección del Servidor** | **`<IP_DEL_GATEWAY>`** | IP del servidor donde corre Nginx (ej. `192.168.1.75`). |
| **Puerto del Servidor** | **`8080`** | Puerto de escucha del servicio `adms_gateway`. |
| **Habilitar Servidor Proxy** | **NO** (Desactivado) | La terminal contactará directamente al Gateway HTTP. |
| **Modo HTTPS / SSL** | **NO** (Desactivado) | El microcontrolador SilkFP utiliza HTTP plano. |

Una vez ajustados los valores, presione **`[ ESC ]`** repetidamente para salir y guardar los cambios.

---

## 3. El Ciclo de Vida del Handshake ZKTeco PUSH

Al encenderse o tras reconectar el cable de red, la terminal ejecuta la siguiente secuencia de diálogo HTTP:

```mermaid
sequenceDiagram
    autonumber
    participant ZK as Terminal SilkFP-100TA
    participant GW as Nginx Gateway (:8080)
    participant BE as FastAPI Backend
    participant DB as PostgreSQL 16

    Note over ZK: Arranque / Conexión de Red
    ZK->>GW: GET /iclock/cdata?SN=OMX6090086080100049&options=all&pushver=2.2.14&language=97
    GW->>BE: Proxy HTTP GET
    BE->>DB: Upsert Device (SN, Status=ONLINE, LastSeen=NOW)
    DB-->>BE: Confirmado
    BE-->>GW: HTTP 200 OK text/plain + Directivas Handshake + Header Date RFC 1123
    GW-->>ZK: Entrega Handshake
    Note over ZK: Ajusta TimeZone=-06:00, Stamp=9999, SyncTime=1

    Note over ZK: Descarga de Asistencias (Backlog o Tiempo Real)
    ZK->>GW: POST /iclock/cdata?SN=...&table=ATTLOG&Stamp=9999 (Body: PIN \t Fecha \t Status)
    GW->>BE: Proxy HTTP POST
    BE->>DB: Inserción Idempotente (ON CONFLICT DO NOTHING)
    BE-->>GW: HTTP 200 OK ("OK\n")
    GW-->>ZK: ACK "OK"

    Note over ZK: Polling de Órdenes y Telemetría
    ZK->>GW: GET /iclock/getrequest?SN=...&INFO=Ver 2.0.18,64,283,2976,192.168.1.211...
    GW->>BE: Proxy HTTP GET
    BE->>DB: Actualizar contadores hardware (users, fps, txns)
    BE-->>GW: HTTP 200 OK ("OK\n" o "C:<ID>:<CMD>\n")
    GW-->>ZK: Respuesta Polling
```

### 3.1. Cuerpo de Respuesta del Handshake Emitido por el Servidor
El motor FastAPI responde con el siguiente bloque estandarizado:
```text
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

## 4. Sincronización Horaria y Corrección del Desfase de Zona Horaria

### 4.1. El Problema del Firmware de Fábrica (+08:00 Beijing)
Los equipos ZKTeco SilkFP-100TA ensamblados de fábrica traen preconfigurada la zona horaria de China (`GMT+08:00`). En el menú físico de pantalla del terminal **no existe opción para configurar la zona horaria UTC**, lo que habitualmente provocaba que las checadas se grabaran con un desfase de +14 horas en México y Latinoamérica.

### 4.2. Inexistencia del Comando `SET TIME` en Protocolo PUSH
Las pruebas empíricas demostraron que enviar el comando `C:<ID>:SET TIME YYYY-MM-DD HH:MM:SS` al reloj devuelve `Return=0` pero es ignorado silenciosamente por el firmware.

### 4.3. Solución Implementada en el Servidor
La sincronización y ajuste horario se logra combinando dos elementos en la respuesta del Handshake:
1. **Directiva `TimeZone=-06:00`**: Instruye al reloj a aplicar el offset de México Central (o la zona definida en `ADMS_DEFAULT_TIMEZONE`).
2. **Encabezado HTTP `Date` en formato RFC 1123**: El backend incluye el encabezado estándar:
   ```http
   Date: Mon, 21 Sep 2026 14:45:00 GMT
   ```
   La terminal lee este encabezado HTTP, sincroniza su reloj interno y, al combinarlo con la directiva `TimeZone=-06:00`, las checadas subsiguientes se sellan con la hora local exacta.

### 4.4. Caso Especial: Batería RTC Agotada (Año 1970)
Si la batería de respaldo (pila tipo botón CR2032 interna del circuito RTC) del reloj está agotada, el equipo reiniciará en `1970-01-01` tras cualquier corte de suministro eléctrico.
- **Acción del Servidor**: El servidor detectará el reinicio al recibir el handshake inicial y corregirá la hora en la primera sincronización.
- **Recomendación Preventiva**: Sustituir la pila de litio CR2032 abriendo la cubierta posterior del equipo para evitar desajustes durante lapsos sin red.

---

## 5. Auto-Registro de Dispositivos y Telemetría Periódica

### 5.1. Auto-Registro Cero Toques
No es necesario dar de alta el número de serie en el panel web antes de encender el checador. En el momento en que una terminal física apunta a `http://<IP>:8080/iclock/cdata`, el sistema:
1. Extrae el parámetro `SN` (ej. `OMX6090086080100049`).
2. Comprueba si existe en la tabla `devices`. Si no existe, genera un nuevo UUID, crea el alias `Terminal OMX6090086080100049`, asigna la zona horaria por defecto y lo coloca en estado `ONLINE`.
3. Notifica en vivo al Dashboard web.

### 5.2. Telemetría en GET `/iclock/getrequest`
Cada ~20 segundos en reposo, el reloj envía su telemetría mediante la cadena `INFO`:
```text
GET /iclock/getrequest?SN=OMX6090086080100049&INFO=Ver%202.0.18-20151224,64,283,2976,192.168.1.211,10,-1,0,0,101
```
Campos decodificados automáticamente:
- `Ver 2.0.18-20151224`: Versión del firmware PUSH del reloj.
- `64`: Recuento de usuarios registrados en el equipo.
- `283`: Recuento de plantillas biométricas dactilares almacenadas.
- `2976`: Contador secuencial de transacciones históricas.
- `192.168.1.211`: Dirección IP local asignada a la terminal.

---

## 6. Diagnóstico, Logs de Red y Troubleshooting de Campo

### 6.1. Verificación Rápida con cURL
Para certificar que el servidor Gateway Nginx y FastAPI están respondiendo adecuadamente antes de conectar la terminal física, ejecute desde cualquier equipo de la red:

```bash
# Simulación de Handshake ZKTeco
curl -i "http://192.168.1.75:8080/iclock/cdata?SN=TEST100TA0001&options=all&pushver=2.2.14"
```

**Respuesta Esperada (`200 OK` con encabezado Date y directivas):**
```http
HTTP/1.1 200 OK
Server: nginx/1.25.5
Date: Mon, 21 Sep 2026 14:50:12 GMT
Content-Type: text/plain; charset=utf-8
Connection: close

GET OPTION FROM: TEST100TA0001
Stamp=9999
OpStamp=9999
...
TimeZone=-06:00
SyncTime=1
Realtime=1
```

### 6.2. Inspección de Logs en Vivo
En el servidor host, supervise la actividad con Docker Compose:

```bash
# Ver peticiones entrantes de las terminales ZKTeco
docker compose logs -f gateway

# Ver procesamiento de checadas y comandos en el backend
docker compose logs -f backend
```

### 6.3. Matriz de Resolución de Fallas Frecuentes

| Síntoma | Causa Probable | Solución |
| :--- | :--- | :--- |
| **El reloj figura siempre como OFFLINE en el panel.** | 1. Puerto `8080` bloqueado por el firewall del host.<br/>2. Dirección IP del servidor errónea en la pantalla del reloj checador.<br/>3. Gateway o máscara de red mal configurada en la terminal. | 1. Abrir puerto en el host: `sudo ufw allow 8080/tcp`.<br/>2. Comprobar que la IP del servidor sea la correcta.<br/>3. Ejecutar un `ping 192.168.1.211` desde el servidor para validar enlace físico. |
| **Las checadas no suben en tiempo real (solo al reiniciar).** | La directiva `Realtime=1` no fue aceptada o el reloj checador tiene saturación en cola. | Enviar orden de reinicio remoto `C:<ID>:REBOOT` desde el panel web de dispositivos para forzar la renegociación del handshake. |
| **La hora en la pantalla del reloj checador se atrasa o adelanta.** | El parámetro `TimeZone` no corresponde a la ubicación geográfica de la empresa. | Modificar `ADMS_DEFAULT_TIMEZONE` en el archivo `.env` del servidor y reiniciar el servicio `backend`. |
| **El empleado checa en el reloj pero no suena la campanada web.** | 1. Navegador web tiene silenciado el audio (política de autoplay de Chrome).<br/>2. El WebSocket se desconectó temporalmente. | 1. Hacer un clic en cualquier parte de la pantalla web para habilitar permisos de audio y verificar el botón "Campanada Activa".<br/>2. Presionar el botón "Reconectar WS" en Mission Control. |
