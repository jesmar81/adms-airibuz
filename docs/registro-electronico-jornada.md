# Registro electrónico de jornada: cómo lo cumple ADMS

> Esta guía es técnica y operativa. **No sustituye una revisión legal.** Las disposiciones de la STPS (art. 132 fr. XXXIV LFT)
> entran en vigor el 1 de enero de 2027 y al 15 de diciembre de 2026 los lineamientos técnicos aún no se publican. Cuando
> salgan, revisen esta guía contra ellos.

## 1. Qué exige la ley y dónde está en el sistema

| Requisito (LFT, reforma DOF 01-05-2026) | Cómo se cumple |
|---|---|
| Registro electrónico de entrada, salida y jornada (art. 132 fr. XXXIV) | Los relojes ZKTeco envían cada checada (ADMS/PUSH). Las checadas manuales exigen motivo y quedan marcadas como `manual` con el nombre del operador. |
| Que el registro haga **prueba plena** | Es plena «si se acredita que fue acordado entre la persona trabajadora y la empleadora». Por eso se necesitan: (a) el **convenio firmado** de la sección 5 y (b) el **acuse semanal** impreso y firmado. |
| Inalterabilidad y autenticidad | Las checadas originales no se pueden editar ni borrar (lo impide la base de datos). Las correcciones son ajustes autorizados que conservan el original. Todo queda en una bitácora encadenada SHA-256 que se sella a diario con RFC 3161. |
| Entregarlo a la autoridad | Cumplimiento → Integridad y registro → *Registro de jornada para inspección* (CSV/JSON), más la verificación de la sección 3. |
| Jornada máxima 48→40 h (art. 59, transitorio 2º) | Cada horario se valida por día y por semana contra el tope del año (48/46/44/42/40 h). La semana que cruza el 1 de enero usa el tope más estricto. Hay alertas por trabajador desde qué semana dejará de cumplir. |
| Extra: dobles hasta 12 h/semana (gradual 9/9/10/11/12), máx. 4 h/día en 4 días; triples hasta 4 h/semana; total ≤ 12 h/día (arts. 66 y 68) | La clasificación de dobles y triples se calcula **por semana** en orden cronológico y se envía a nómina en minutos. Lo que exceda los límites queda en `alertas_legales`. |
| Descanso semanal y prima dominical (arts. 69 y 71) | Se valida al capturar el horario y se genera la incidencia `PRIMA_DOMINICAL`. |
| Multas de 250 a 5000 UMA (art. 994 fr. IV Bis) | Es el riesgo que se mitiga con todo lo anterior. |

## 2. Cómo funciona la inmutabilidad

1. **Checadas originales:** la base de datos bloquea cualquier `UPDATE`, `DELETE` o `TRUNCATE` sobre `attendance_logs`. Solo se permite marcar la checada como procesada.
2. **Bitácora encadenada (`integrity_ledger`):** cada checada y cada alta, cambio o baja en ajustes, tiempo extra, incidencias, turnos, horarios por día, asignaciones, permisos, periodos, versiones de pre-nómina, acuses, destinos y conceptos genera un evento. Su huella es `sha256(seq | tipo | id | acción | sha256(contenido) | huella_anterior | fecha_UTC)`. Los eventos tampoco se pueden modificar ni borrar.
3. **Sello de tiempo diario (00:20 h):** la huella del último evento se sella con una Autoridad de Sellado de Tiempo (FreeTSA y, como respaldo, DigiCert). Se sella la declaración `ADMS-SELLO-v1|fecha|desde_seq|hasta_seq|huella` y **solo su hash sale del servidor**; ningún dato personal se envía. Al cerrar una semana se emite un sello adicional.
4. **Versiones de pre-nómina:** al cerrar una semana se congela el documento completo con su SHA-256. Esas versiones no se pueden modificar ni borrar. Reabrir exige un motivo y genera una versión nueva; la anterior se conserva.

Si alguien con acceso directo a la base de datos desactivara los candados y alterara datos, la cadena dejaría de cuadrar. Además, el sello de la TSA, emitido por un tercero, prueba cuál era la huella en cada fecha.

## 3. Verificar la integridad

- **Desde el sistema:** Cumplimiento → *Verificar integridad completa*. Recalcula toda la cadena fuera de la base de datos y la compara con cada checada y con cada sello.
- **De forma independiente** (por ejemplo, un perito), con OpenSSL:

```bash
# 1) Descargar el token del sello (botón "token .tsr") y los certificados públicos de la TSA:
curl -O https://freetsa.org/files/cacert.pem
curl -O https://freetsa.org/files/tsa.crt

# 2) La declaración sellada (pasar el cursor por la columna "Eventos" de la tabla de sellos) y su digest:
printf '%s' 'ADMS-SELLO-v1|2026-12-15|1|61|25264b07…' | sha256sum      # = digest

# 3) Verificar
openssl ts -verify -token_in -in sello.tsr -digest <digest> -CAfile cacert.pem -untrusted tsa.crt
# → Verification: OK
```

La `huella` de la declaración debe coincidir con la del evento `hasta_seq` de la bitácora.

## 4. Operación semanal (RH)

1. Durante la semana se resuelven los pendientes: jornadas sin salida, ajustes por aprobar y tiempo extra por autorizar. El panel *Pre-nómina* del periodo los lista.
2. Se **cierra la semana**: recalcula, congela la versión, la sella y la envía a nómina. Si hay pendientes, no deja cerrar.
3. Se **imprimen los acuses** (uno por trabajador). Cada hoja lleva folio, la huella del acuse y la huella de la versión enviada.
4. El trabajador firma *conforme* o *con observaciones*. RH captura el resultado en el sistema, incluida la negativa a firmar. **Las hojas firmadas se archivan**, ya que son la prueba del acuerdo.
5. Para corregir algo ya enviado: se **reabre con motivo**, se corrige con un ajuste autorizado, se vuelve a cerrar (versión 2) y se reimprimen los acuses.

Reglas de tiempo:
- **Tolerancia:** se configura por turno.
- **Retardo:** dentro de la tolerancia no hay descuento. Si se rebasa, se descuenta el retraso **completo**; por ejemplo, entrar a las 8:20 con tolerancia de 10 min descuenta 20 min. El retraso se mide a minuto de reloj, así que 8:10:59 cuenta como 8:10.
- **Salida anticipada:** se descuenta completa.
- **Tiempo extra:** solo se paga el autorizado.

## 5. Modelo de convenio (adaptar con el área legal)

> **CONVENIO PARA EL USO DEL REGISTRO ELECTRÓNICO DE JORNADA**
>
> En ________, a ___ de ________ de 20__, comparecen **[RAZÓN SOCIAL]** («la Empresa») y **[NOMBRE DEL TRABAJADOR]**,
> número de trabajador ____ («la Persona Trabajadora»), y convienen:
>
> 1. **Sistema.** La jornada se registrará mediante el reloj checador biométrico y el sistema ADMS. Cada checada guarda fecha,
>    hora, dispositivo y forma de verificación. Las correcciones solo procederán mediante ajuste autorizado y conservarán
>    siempre el registro original.
> 2. **Horario.** El horario asignado y su distribución semanal se describen en el anexo. La Persona Trabajadora acepta la
>    distribución de la jornada en los términos del art. 59 de la LFT. El horario se ajustará a los topes legales vigentes.
> 3. **Tolerancia y descuentos.** Se concede una tolerancia de ___ minutos a la entrada. Si la llegada ocurre dentro de la
>    tolerancia no habrá descuento. Si la excede, el tiempo no laborado se computará completo desde la hora de entrada pactada.
> 4. **Tiempo extraordinario.** Solo se considera el previamente autorizado por escrito o en el sistema, y se paga conforme a los
>    arts. 67 y 68 de la LFT.
> 5. **Consulta y acuse.** Cada semana la Persona Trabajadora recibirá un acuse impreso con sus registros e incidencias, que
>    firmará de conformidad o con observaciones. También podrá consultar sus tiempos en el portal de nómina.
> 6. **Integridad.** La Empresa conservará los registros de forma inalterable (bitácora encadenada y sellos de tiempo) y los
>    pondrá a disposición de la Persona Trabajadora y de la autoridad cuando se requieran.
> 7. **Datos personales.** El tratamiento de la huella dactilar y de los datos de jornada se rige por el aviso de privacidad
>    entregado (LFPDPPP). La huella se almacena como plantilla cifrada y no como imagen.
>
> Firmas: ____________________ (Empresa) ____________________ (Persona Trabajadora)

## 6. Pendientes recomendados

- Cuando la STPS publique los lineamientos, validar formato de entrega, campos obligatorios y plazos de conservación.
- Respaldos diarios fuera del servidor con retención inmutable (WORM). El sello prueba la integridad, pero no protege contra
  la pérdida de los datos.
- Que la aplicación se conecte a PostgreSQL con un usuario **sin privilegios de superusuario**. Así nadie podría desactivar los
  candados desde la aplicación.
- Evaluar NOM-151 (constancias de conservación con un PSC) si el área legal lo considera conveniente. La ley no la exige para
  el registro de jornada.
