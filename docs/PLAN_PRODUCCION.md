# Plan de paso a producción

Escrito el 15 de diciembre de 2026. La obligación del registro electrónico de jornada empieza el **viernes 1 de enero de 2027**
(art. 132 fr. XXXIV LFT). La STPS todavía no publica los lineamientos; se espera que salgan el 16 de diciembre.

## Estado al 15 de diciembre

Ya probado:

- Recorrido completo de la aplicación en el navegador con Playwright: 8 secciones, 18 pestañas y sub-secciones, y la
  ficha de un trabajador. No hubo errores de consola, de JavaScript ni respuestas fallidas.
- 209 pruebas automáticas corridas con el usuario de base de datos sin privilegios.
- Cadena de integridad verificada (38 de 38 eventos) y primer sello de tiempo RFC 3161 emitido.

Errores corregidos durante la prueba:

| Error | Efecto | Corrección |
|---|---|---|
| El servidor usaba la fecha UTC como "hoy" | Desde las 18:00 calculaba el día siguiente: marcó 5 faltas para el 16 de diciembre | Una sola función `hoy_mx()`; además, nunca se calcula un día que todavía no llega |
| La pantalla convertía las fechas a UTC | Los formularios proponían el día de mañana y las fechas se mostraban con un día menos | Una sola función de fecha en hora de México para toda la pantalla |
| El canal en vivo (WebSocket) aceptaba conexiones sin iniciar sesión | Cualquiera en la red veía en tiempo real quién checaba | Exige una sesión válida y vigente |
| El feed se cargaba antes de iniciar sesión | La lista salía vacía al entrar | Se carga al iniciar sesión |
| El panel general contaba mal los retardos | Un retardo mayor no se contaba como retardo | Cuenta cualquier día con retardo |
| Botones y textos de funciones que ya no existen (CONTPAQi, NOI, Excel) | Confundían al usuario | Quitados |

## Fase 1: cierre del desarrollo (15 al 17 de diciembre)

1. Subir a GitHub todo lo pendiente.
2. Revisar los lineamientos de la STPS en cuanto salgan y comparar punto por punto lo que piden contra lo que ya está hecho.

## Fase 2: servidor de producción (17 al 22 de diciembre)

**Actualización del 17 de diciembre.** El paquete de producción está listo y probado; ver `docs/DESPLIEGUE_PRODUCCION.md`.
Resuelve los puntos 1 a 5 y 7 de esta fase y la doble verificación de administradores:

- instalador de un paso;
- claves nuevas generadas al azar;
- relojes y pantalla web en puertos separados;
- Caddy para HTTPS;
- respaldos diarios con 15 días de conservación;
- avisos en pantalla;
- Google Authenticator;
- bloqueo por intentos fallidos.

Siguen pendientes:
- la copia de los respaldos fuera del servidor;
- la segunda TSA;
- la pila del reloj;
- la red de los relojes.

**Decisión pendiente:** dónde va a correr el sistema. La recomendación es un equipo dentro de la planta, en la misma red
que los relojes: no depende de internet para registrar checadas y los relojes no quedan expuestos fuera de la planta.

1. Producción con `ENVIRONMENT=production` y `DEBUG=false`. Hoy está en modo desarrollo, que escribe todo el SQL en los logs.
2. Imagen de Docker sin montar el código del equipo (`./backend:/app`) y sin recarga automática.
3. **HTTPS para la pantalla web**, con certificado. Los relojes siguen por HTTP en un puerto solo de la red interna.
4. Generar claves y contraseñas nuevas solo para producción. No copiar el `.env` de desarrollo.
5. **Respaldos:**
   - respaldo diario de la base con `pg_dump`;
   - copia fuera del servidor que no se pueda borrar (por ejemplo, almacenamiento con bloqueo contra borrado);
   - **un simulacro de restauración** antes de arrancar.
6. Segunda TSA de respaldo (`TSA_URLS`), porque freetsa.org es gratuita y no garantiza disponibilidad.
7. **Avisos automáticos** cuando:
   - un reloj se desconecta;
   - falla el sello diario;
   - falla el envío a Frappe;
   - llega una checada con fecha imposible.
8. Cambiar la pila CR2032 del reloj OMX6090086080100049.
9. **Red de los relojes.** El protocolo de los relojes viaja en texto plano: el número de serie, los PIN, las horas y,
   al enrolar, las plantillas de huella.
   - Una red aparte (VLAN) solo para relojes y servidor, en el switch. La gente y el WiFi no deben verla.
   - En el router, una IP fija (reserva DHCP) para cada reloj. El sistema ya rechaza un reloj autorizado que llega desde otra IP.
   - Firewall del servidor: el puerto de los relojes (8080) solo se abre a la VLAN de relojes, y la pantalla web va por HTTPS a la red de oficinas.
   - Si el menú del reloj ofrece HTTPS en la configuración del servidor en la nube, probarlo y activarlo.
   - Bloquear o borrar los relojes de prueba que no existan físicamente (por ejemplo, CJK9201560001).
   - Ajustar `ADMS_RED_INTERNA` a la red interna de Docker del servidor de producción.

## Fase 3: datos y configuración (21 al 24 de diciembre)

1. Cambiar la contraseña del administrador y crear una cuenta por persona, con su rol (admin, supervisor, RRHH). No compartir cuentas.
2. Asignar un turno a **cada** trabajador, porque sin turno cada día cuenta como falta.
3. Capturar los horarios de comida y de descanso de cada turno.
4. Enrolar las huellas de todo el personal y verificar cada una con una checada.
5. Completar RFC, CURP, NSS y número de trabajador, que son los datos que usa Frappe.
6. Limpiar los datos de prueba: el periodo "1ra Quincena Octubre 2026" y los ajustes de las checadas con fecha de 1970.
7. Revisar el Turno General, que pasa del tope semanal desde enero de 2029.

## Fase 4: integración con Frappe (21 al 26 de diciembre, en paralelo)

1. Programar el receptor de webhooks en Frappe y validar la firma.
2. Enviar una semana de prueba completa y revisar:
   - que **no se descuente dos veces**: solo con las incidencias, no con `dias_pagaderos`;
   - que `PERMISO_CON_GOCE_MINUTOS` se pague y no se descuente;
   - que un reenvío de la misma versión no se duplique.
3. Imprimir el acuse semanal y definir quién lo recoge firmado.

## Fase 5: marcha en paralelo (28 de diciembre al 3 de enero)

Una semana completa, de lunes a domingo, con el sistema nuevo y el método actual al mismo tiempo. Incluye el 1 de enero,
cuando empieza la obligación.

1. Cada día, revisar el reporte en vivo y resolver los pendientes: checadas faltantes, gente que no regresó y ajustes.
2. Al final, comparar por trabajador las horas, faltas, retardos y extras de los dos métodos. Las diferencias se explican o se corrigen.
3. Cerrar la semana y enviarla a Frappe en modo de prueba.

## Fase 6: arranque oficial (lunes 4 de enero de 2027)

1. Primera semana oficial: del 4 al 10 de enero. Se cierra y se envía el lunes 11.
2. Durante enero, una revisión diaria de los pendientes y de los avisos.
3. Ajustar lo que pidan los lineamientos de la STPS. Si exigen NOM-151, cambiar la TSA por un proveedor acreditado:
   es el mismo mecanismo, no hay que rehacer nada.

## Decisiones que faltan

| Decisión | Para cuándo |
|---|---|
| Dónde corre el servidor (en la planta o en la nube) | 17 de diciembre |
| Dominio y certificado para HTTPS | 18 de diciembre |
| Dónde se guardan los respaldos fuera del servidor | 18 de diciembre |
| Quiénes tienen acceso y con qué rol | 21 de diciembre |
| NOM-151 desde el inicio o después de los lineamientos | Cuando salgan los lineamientos |
