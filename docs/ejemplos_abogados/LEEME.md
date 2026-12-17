# PDFs de ejemplo para revisión legal

**Todos los datos son inventados:** empresa, trabajadores, CURP, RFC, NSS y checadas. Se generaron con el mismo
código que usa el sistema real (`backend/scripts/ejemplo_acuses.py`), sobre una base de datos desechable. La semana es
del lunes 30 de noviembre al domingo 6 de diciembre de 2026. El turno es de 08:00 a 17:00, con descanso de 11:00 a
11:15 y comida de 14:00 a 15:00, y tolerancia de 10 minutos en la entrada.

## ejemplo_acuses_semanales.pdf (una hoja por trabajador)

| Trabajador | Caso | Qué muestra |
|---|---|---|
| Ana Puntual | Siempre a tiempo | Entrada antes de las 8, descanso y comida dentro de horario. Sin incidencias |
| Bruno Faltas | Faltas | No checó el martes ni el jueves → 2 faltas injustificadas |
| Carla Retardos | Retardos y salidas | Lunes 08:07, dentro de tolerancia: sin descuento. Martes 08:25: se descuentan los 25 min completos. Miércoles 08:11: se descuentan 11. Jueves regresó de comer a las 15:20: 20 min de exceso. Viernes salió a las 16:30: 30 min. Total descontado: 1:26 |
| Diego Permisos | Permisos | Martes con permiso **con goce**: se paga. Miércoles con permiso **sin goce**: no se paga |
| Elena Incapacidad | Incapacidad IMSS | Martes a jueves con incapacidad por enfermedad general, folio AB123456 |

Cada hoja trae:
- datos del patrón y del trabajador;
- horario programado contra checadas reales de entrada, descanso, comida y salida;
- tiempo laborado y no laborado, y estatus de cada día;
- incidencias que se envían a nómina;
- plazo para reclamar;
- espacios para firma y huella;
- folio y huella SHA-256 del acuse, para comprobar que no se alteró.

## ejemplo_aviso_y_consentimiento.pdf

- Aviso de privacidad integral (art. 15 LFPDPPP).
- **Acuse de recibo y conformidad** que firma cada trabajador. Explica los dos usos de su huella:
  - plantilla en el reloj, como único medio de registro;
  - huella en tinta en acuses y recibos.

  No tiene casillas ni opciones.

El análisis legal está en `docs/aviso-privacidad.md`.
