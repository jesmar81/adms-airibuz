# Protocolo ADMS/PUSH real — ZKTeco SilkFP-100TA (documento crudo)

Fuente: tráfico real capturado, sin resumir. Pares completos request/response en `capture.log` (581K, 118 requests).
Este documento copia ejemplos literales y da conteos exactos. Para bodies gigantes (plantillas `TMP`) se muestra 1 línea y se indica `capture.log`.

## 0. Setup de captura (reproducible)

- Reloj: `192.168.1.211`, `SN=OMX6090086080100049`, `User-Agent: iClock Proxy/1.09`
- Servidor fake: `192.168.1.75:8080` (misma LAN)
- Terminal: `Server Address=192.168.1.75`, `Server Port=8080`, `Enable Domain Name=OFF`, `Enable Proxy Server=OFF`, HTTP plano
- Proxy: `mitmdump` en modo regular (no reverse), addon responde `200 OK text/plain` a todo para evitar reintentos:
  `mitmdump --listen-host 0.0.0.0 --listen-port 8080 -s ./adms_capture.py --set stream_large_bodies=50m --set block_global=false "~u iclock"`
- `stream_large_bodies=50m`: bodies <50MB quedan en memoria para logueo completo. Con valores chicos el body llega vacío/streameado.
- Filtro display `~u iclock` (cubre cdata/getrequest/devicecmd/fdata). El addon loguea igual todo a `capture.log`.
- Nota fecha: el reloj venía con fecha mala (backlog 2018-2019 y 1970-01-01). Tras corregir, marcas buenas `2026-09-15 13:42:10 / 13:43:20 / 13:45:02`.

## 1. Conteo observado

- Total: `118` requests
- `1x GET cdata (SN&language&options&pushver)` — handshake
- `28x POST cdata (SN&Stamp&table)` — `table=ATTLOG`, `Stamp=9999`
- `49x POST cdata (OpStamp&SN&table)` — `table=OPERLOG`, `OpStamp=9999`
- `4x GET getrequest (INFO&SN)` + `36x GET getrequest (SN)` — polling
- `0x POST devicecmd` — no observado (el fake nunca envió comandos)
- `0x * fdata` — no observado
- `table` values vistos: `ATTLOG`, `OPERLOG`
- `pushver=2.2.14`, `language=97`
- Respuesta del fake a todo: `200 OK`, `Content-Type: text/plain`, body `OK`. En `getrequest`, `OK` = sin comandos.

Transporte común: `HTTP/1.1`, `Host: 192.168.1.75:8080`, `User-Agent: iClock Proxy/1.09`, `Connection: close`, `Accept: */*`, una conexión TCP por request.

## 2. Handshake — `GET /iclock/cdata?SN=...&options=all`

Raw literal:

```
=====2026-09-15T13:33:50 FROM 192.168.1.211:59732 =====
>>> GET http://192.168.1.75:8080/iclock/cdata?SN=OMX6090086080100049&options=all&pushver=2.2.14&language=97
>>> HTTP/HTTP/1.1
>>> HEADERS:
Host: 192.168.1.75:8080
User-Agent: iClock Proxy/1.09
Connection: close
Accept: */*
>>> BODY len=0:

<<< 200 OK
<<< HEADERS:
Content-Type: text/plain
<<< BODY:
OK
```

## 3. Asistencias — `POST /iclock/cdata?SN=...&table=ATTLOG&Stamp=9999`

Formato body: una línea por marca, campos separados por TAB:
`PIN<TAB>YYYY-MM-DD HH:MM:SS<TAB>0<TAB>1<TAB>0<TAB>0<TAB>0`
Lotes: 1 línea (tiempo real) o N líneas (backlog). `Content-Length` = len exacto. `Stamp=9999` siempre en esta captura.

Raw literales con fecha ya corregida (PIN 27 = misma persona, 3 marcas):

```
=====2026-09-15T13:45:19 FROM 192.168.1.211:59838 =====
>>> POST http://192.168.1.75:8080/iclock/cdata?SN=OMX6090086080100049&table=ATTLOG&Stamp=9999
>>> HTTP/HTTP/1.1
>>> HEADERS:
Host: 192.168.1.75:8080
User-Agent: iClock Proxy/1.09
Connection: close
Accept: */*
Content-Length: 33
>>> BODY len=33:
27	2026-09-15 13:45:02	0	1	0	0	0

<<< 200 OK
<<< HEADERS:
Content-Type: text/plain
<<< BODY:
OK
```

Otras dos del mismo PIN:
- `27\t2026-09-15 13:42:10\t0\t1\t0\t0\t0` (33 bytes)
- `27\t2026-09-15 13:43:20\t0\t1\t0\t0\t0` (33 bytes)

Backlog previo incluía fechas `2018-10-01..2019-04-02` y `1970-01-01/1970-01-04` (ver `capture.log`).

## 4. Altas/huellas — `POST /iclock/cdata?SN=...&table=OPERLOG&OpStamp=9999`

`49` posts, `OpStamp=9999`. Body mezcla líneas `USER` (64 en total) y `FP` (283 en total). Sin líneas `OPLOG` en esta captura.

Formato `USER` (TAB-separated, una línea por usuario):
`USER PIN=<n>\tName=<...>\tPri=<n>\tPasswd=<...>\tCard=\tGrp=1\tTZ=...\tVerify=-1...`

Raw (primera línea del body, body completo de 64 líneas en `capture.log`):
```
USER PIN=27	Name=JESUS MARCOS RAMIREZ VE	Pri=14	Passwd=972175	Card=	Grp=1	TZ=0001000000000000	Verify=-1
```

Formato `FP` (TAB-separated, TMP = plantilla base64 larga, 872–2104 bytes según `Size=`):
`FP PIN=<n>\tFID=<0-9>\tSize=<n>\tValid=1\tTMP=<base64>`

Muestra truncada (full en `capture.log`, ej. body de 10138 bytes con 6 plantillas PIN 9/186/188):
```
FP PIN=9	FID=5	Size=1928	Valid=1	TMP=TOVTUzIxAAAFpqkECAUHCc7QAAApp5EBAAAAhUsvj6a4AH4PgwBUAJirYwCcAGoPtAAXp0kKQACcAKQN5KbLAKAPawD0ATaoTABrAPUPEAB8phUPXABGADwNYqZaAZkIVwCdAQ2joABqAZwPKgBUp5AP1gBpAUgPCqdDAYsPlAAiABiptADpAJkPQQCKpg0NywDxAOcPYaZ7AHIPNwBKAG+rKACWAOwNSwBcpoMPTABSALUOdaZDAHgOHADwAd2pVgA6AHoO2wBJpnoGUQB1AcsIWKYdAHwNAQGmAYSpWQCrAPEPeADIppoPoQALAV4PV6aMAPIOWQDbAU6pogBwAIgPowBhpv8OEADiAB8P/KYIAZwO+wDSAQao8wAvAZoPjQBcp9YLsAArAEkNRaZuAe0LSgDlAPuqv+K+dztgfZFTk38ucXm1el8JoFmDFDesyfjAcqzQXwU2g0sKNOsTSpOfSYaB+2CH8iv+l6t3OIMojYQjcJBqxEaNMDCE1sP85xFzB6qXFLS3+VIF1v0rD3JXj/Fm/UYNo4STIB6g9Xq1A698zdfnpQ6e7YrXijMh0HZtg6V/QIA4rhR7gYShjkv/J1qbDnaG9XmUfuRdgIGVA1Z9AgKeKdLvOIMVB5wPCqoeivsDASHgOzuufIFOBEaHZPLXX3v3aYklk48ANKHj/RZ6moJ7BmbyrIrxkm2DnBsgoXpHmghaf57swCj4CzYEd/MmB4bdIJguBnt9/GjIza54tZsqCTsRrHb47t3LUw6uFzqhoOFhGnbkvIW0IbMH/7+t/3U7JeoAA04u3wXFRAGlwcD9CACIzgb5Z/7BVggAQsgGxJttBwCgHhA7hcWjASEXCX8FxWMZpf5GEgAVLDE7xWQ/VcBD/xPFFjJRwcD8wkpEgf/F8AcAVTh9wKgPBfs4AEvB/1CG/seiAVU+d1sJxW1F3MNFwlUMALBDBYn+wMBUwQfFSlXSbFcPAFJRNfxS5sH/wVsHAI9Vbllq/w0AjlhDwsQqwVH/wQ8ArGT/5irARcBlEcVPbUsqwP79Uf86wUyhAVFt9P3COEcCpkhuaVhsD8WidiqKwcGEwMAE/8atAapzE//AgFXEogHYeRdoBMViedGIFwABhek6wMVmw/47//7AhcFh7RUAVIzxQTor+lhj/sHBwV/MAIIoAv3/RkwMxX+V23bDdGcHAPKTbNLAwgkAhpPD/vqdbhUARZjtO8A9W/5BwEpqas0AOD1ldMBzDACnm3UuZEnCCQA/ZWLEZnX/wRQAW27r+1v+McD9wMChwXRnGwABtOBF+zX6Zv9A/8D+wZ1vFaaGtoPCw8K5wcT8/0cLAI+6ykFHZm4QAIe8gAeSxNb+wWD/FAB5y5nRw8LBk8NiBcHFnQYA5M4gwaPAHqcT0ZdC/1mqwY5i/oXC/8L/ThAFKOeJxcXAxAXAxFn/Sk0MAJYjEPiQwMGAwBMAd+eZZcHDoMKLwTs4WasBlesaL2oHwcQjEgDH7KR8UpHH2v7AVgUAzjcgd6wByvQmwMKswYa9EfkFnsBKi8LHZsPBk8LCwARWxOIMEKAKosIAx8Fnw3v9/R8R7g6W8kLAWHl6wlF3xOPBwQwQghPVIoYjwgMRCxUPBBUV+hjQ///9+j7++FjDwcDAwsEE/8HRBRD+GxB4yRCCuyfAwMGDZwYIFfAgTD3+QQPVLHRNwgUQWyFJBP36vBHvLZc4/6mQwWPBxMDBSi+TCBXMMj3DxMCEwxBqlTCDwiARKv+A+5XB/0xNjZEHkFZm/HMXEO9QVT47Z8DByMbBwwb/wWTFwcDBGBHjUHVYLv1BVMHBAsrBZZZyAxEqWLX+ALZbXQb7/8HUES74bEb//v/AO8D7WfzBLAkQg+cwgjbDBBErZnCZBBV3eYlKBBEoqmtQoBFEcev++jn/BrcjfG3/
```

## 5. Polling — `GET /iclock/getrequest?SN=...`

Dos variantes. Con `INFO` (4x, al inicio) y sin `INFO` (36x, idle cada ~20s). Body siempre vacío. Respuesta fake `OK` = sin comandos.

Con INFO (raw literal, el contador `2976` incrementa: `2976,2977,2978,2979...`):
```
=====2026-09-15T13:35:57 FROM 192.168.1.211:59807 =====
>>> GET http://192.168.1.75:8080/iclock/getrequest?SN=OMX6090086080100049&INFO=Ver%202.0.18-20151224,64,283,2976,192.168.1.211,10,-1,0,0,101
>>> HTTP/HTTP/1.1
>>> HEADERS:
Host: 192.168.1.75:8080
User-Agent: iClock Proxy/1.09
Connection: close
Accept: */*
>>> BODY len=0:

<<< 200 OK
<<< HEADERS:
Content-Type: text/plain
<<< BODY:
OK
```
`INFO` decodificado: `Ver 2.0.18-20151224,64,283,2976,192.168.1.211,10,-1,0,0,101` (64=users, 283=FPs, contador, IP...).

Sin INFO (raw literal):
```
=====2026-09-15T13:35:57 FROM 192.168.1.211:59808 =====
>>> GET http://192.168.1.75:8080/iclock/getrequest?SN=OMX6090086080100049
>>> HTTP/HTTP/1.1
>>> HEADERS:
Host: 192.168.1.75:8080
User-Agent: iClock Proxy/1.09
Connection: close
Accept: */*
>>> BODY len=0:

<<< 200 OK
<<< HEADERS:
Content-Type: text/plain
<<< BODY:
OK
```

## 6. No observados

- `POST /iclock/devicecmd?SN=...` — `0` apariciones. Aparece cuando el servidor responde comandos en `getrequest` y el reloj devuelve `ID=...&Return=0`.
- `* /iclock/fdata` — `0` apariciones (fotos/plantillas grandes por canal aparte).

Para capturarlos hay que responder comandos reales en `getrequest` en vez de `OK`.

## 8. Control servidor → terminal (verificado en vivo)

Comandos vía respuesta a `GET /iclock/getrequest`: una línea `C:<ID>:<CMD>`, el reloj responde `POST /iclock/devicecmd?SN=...` con `ID=<ID>&Return=0&CMD=<eco>` + datos.

- `C:100:INFO` → `ID=100&Return=0&CMD=INFO` + 503 bytes: `~DeviceName=SilkFP-100TA`, `MAC=00:17:61:10:03:3a`, `TransactionCount=2979`, `FPCount=283`, `UserCount=64` (cuadran con captura), `FWVersion=Ver 8.0.1.2-20160414`, `PushVersion=Ver 2.0.18-20151224`. OJO: `MainTime=1970-01-01 00:00:00` congelado en este firmware — NO es el reloj visible; la verdad está en los `ATTLOG`.
- `C:101:SET TIME 2026-09-15 14:00:28` → `ID=101&Return=0&CMD=` vacío, sin efecto. **No existe SET TIME en PUSH**; la hora se sincroniza vía header `Date` + opción `SyncTime/TimeZone` del handshake.
- `C:103:REBOOT` / `C:107:REBOOT` → `ID=10x&Return=0&CMD=REBOOT`, el equipo reinicia solo (con retardo ~1-3 min) y re-hace handshake.
- Header `Date` solo no sincroniza. Lo que sí funcionó: handshake con opciones completas incluyendo `TimeZone=-06:00` → tras reboot, checada `27 2026-09-15 15:37:58` con hora local correcta (antes sellaba +14h por default `+8` Beijing). Sin opción de zona en el menú del equipo, esta es la vía.
- Reloj pierde la hora en cada reinicio (pila RTC muerta): vuelve a 1970 y hay que re-fijarla (manual o vía handshake+reboot).
- **SINCRONIZAR HORA — VERIFICADO 2026-12-15:** `C:<ID>:SET OPTIONS DateTime=<empaquetado>` → `ID=77&Return=0&CMD=SET OPTIONS` y la siguiente checada salió con la hora correcta (`27 2026-12-15 17:10:57`, antes sellaba 1970).
  - El valor es la hora LOCAL en formato interno ZKTeco: `((año%100)*12*31 + (mes-1)*31 + (día-1))*86400 + hora*3600 + min*60 + seg`. Ej.: `866394473` = 2026-12-15 17:07:53.
  - NO sirve: segundos Unix (`SET OPTIONS DateTime=1790112322`, probado 2026-09-22): responde Return=0 pero las checadas siguieron en 1970. `SET TIME` tampoco.
  - El servidor la envía sola: al handshake, al recibir una checada con fecha imposible y cada 24 h (`app/services/clock_sync.py`). La hora se calcula al despachar, no al encolar.

- Alta verificada PIN=268 (Alma Natalia Arredondo Villegas, nombre completo de 31 chars guardado sin truncar):
  `C:108:DATA UPDATE USERINFO PIN=268	Name=... 	Pri=0	Passwd=	Card=	Grp=1	TZ=0001000000000000` → `ID=108&Return=0&CMD=DATA`
  `C:109:ENROLL_FP PIN=268	FID=8	RETRY=3	OVERWRITE=1` → `ID=109&Return=0&CMD=ENROLL_FP` (FID 8 = anular derecho; requiere a la persona en el sensor, 3 puestas)
  Plantilla remoto-enrolada sube como `FP PIN=268 FID=8 ... Valid=0` pero VERIFICA BIEN: checada `268 2026-09-15 15:49:09` en ATTLOG. El Valid=0 remoto es cosmético.
- `C:110:DATA QUERY USERINFO PIN=268` → ACK + el reloj sube el registro por OPERLOG (no viene en el devicecmd).
- Inventario validado: `usuarios_reloj.csv` — 65 usuarios únicos (64 del equipo + 268), con FIDs por usuario. Nombres del equipo truncados a ~22 chars (algunos basura: PIN 102/127/174/186); el alta guarda nombre completo (31 chars). PIN 27 Pri=14 (super admin).
- Baja verificada PIN=11 (Luis Angel): `C:112:DATA DELETE USERINFO PIN=11` → `Return=0`; `QUERY PIN=11` posterior no devuelve nada, mientras `QUERY PIN=27` control sí sube el registro. CSV actualizado (11 eliminado).
- Comandos seguros probados: `C:115:CHECK` → `Return=0`; `C:116:LOG` → `Return=0` (sin re-flood); `C:117:VERIFY SUM ATTLOG StartTime=2026-09-15 00:00:00 EndTime=2026-09-15 23:59:59` → `ID=117&Return=0&CMD=VERIFY SUM&StartTime=...&EndTime=...&AttlogSum=0` (0 aun con marcas de hoy: cuenta pendientes/no confirmadas, no histórico).
- `CLEAR LOG` probado con respaldo previo (2983 líneas ATTLOG en `capture.log` vs `TransactionCount=2979`): `C:118:CLEAR LOG` → `ID=118&Return=0&CMD=CLEAR_LOG`; `VERIFY SUM 2018→2026` → 0; `INFO` → `TransactionCount=0`. Borrado real y verificado.
- `CLEAR DATA` NO probado: borra todo (usuarios, huellas, registros). No ejecutarlo en producción sin ruta de re-carga de plantillas verificada.
- Subida de plantilla (ruta de restauración): `C:121:DATA UPDATE FINGERTMP PIN=268\tFID=8\tSize=1128\tValid=1\tTMP=<base64>` → `ID=121&Return=0&CMD=DATA` (formato aceptado). Tras `CHECK` no hay re-upload observable (mismo contenido). Efecto en flag `Valid` verificable solo funcionalmente (fichaje). Formato listo para restauración masiva si algún día hace falta.

## 9. Archivos

- `capture.log` — 118 pares completos, fuente de verdad.
- `adms_capture.py` — addon que loguea y responde `OK`.
- `mitmproxy.log` — log del proxy.
