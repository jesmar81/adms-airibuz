# Datos personales y huella: cómo cumple el sistema

**Para revisión de los abogados.** Este documento no es una opinión legal. Resume qué se investigó y qué hace el sistema.

## Marco aplicable

**Ley Federal de Protección de Datos Personales en Posesión de los Particulares** (LFPDPPP), nueva ley publicada en
el DOF el 20 de marzo de 2025 (última reforma DOF 14-11-2025). La autoridad ahora es la **Secretaría Anticorrupción y
Buen Gobierno**, en lugar del INAI.

## Decisión de la empresa (17 de diciembre de 2026)

**La huella es el único medio de registro.** No se usan contraseñas ni tarjetas, porque se prestan para que una persona
cheque por otra. Ese es el argumento central del aviso: el registro de jornada debe ser personal y confiable.

- **No hay casillas de sí/no.** Cada trabajador firma un **acuse de recibo y conformidad** con el aviso. En él declara
  que conoce los usos y alcances de su huella y que está de acuerdo.
- **Si a alguien no le lee la huella** (desgaste, lesión), el supervisor registra la checada de forma manual, con
  autorización. Queda en la bitácora y en el acuse semanal marcada con `*`. No se le descuenta tiempo por una falla de
  lectura.

| Artículo | Qué dice | Cómo se atiende |
|---|---|---|
| 2 fr. VI | Define los datos sensibles. La lista no es cerrada y no menciona la huella | Por criterio conservador, la huella se trata como dato **sensible** |
| 8 | Los datos sensibles requieren consentimiento **expreso y por escrito** | El acuse firmado de puño y letra dice "manifiesto por escrito que estoy de acuerdo con estos usos" |
| 9 fr. IV | No se requiere consentimiento cuando el tratamiento es necesario por la relación jurídica | Fundamento principal: el registro de jornada es obligatorio (art. 132 fr. XXXIV LFT) y la huella es el medio que garantiza que sea personal |
| 7 | El consentimiento es revocable | El aviso explica que estos usos **no dependen de un consentimiento revocable** mientras dure la relación de trabajo, porque son necesarios para la obligación legal |
| 15 | Contenido del aviso integral (fracciones I a VI) | Aviso generado con todas las secciones |
| 16 | En formatos impresos, el aviso se da al recabar los datos | El acuse se imprime junto con el aviso |
| 29 | Persona o departamento designado | Campo "Responsable de datos personales" en Parámetros |
| 31 | Derechos ARCO: respuesta en 20 días hábiles y ejecución en 15 | Indicado en el aviso. La cancelación u oposición sobre la huella puede negarse mientras dure la relación, con respuesta por escrito y fundamento |
| 36 | Transferencias | Solo a autoridades (IMSS, SAT, STPS…). La plantilla nunca se transfiere |
| 57 a 64 | Infracciones y sanciones | **No verificado:** pendiente de revisión legal |

## Usos y alcance de la huella

1. **Plantilla biométrica en el reloj.**
   - Se guarda cifrada (AES-256-GCM) y solo sirve para identificar al trabajador al checar.
   - No se guarda la imagen de la huella.
   - Se borra del servidor y de los relojes al terminar la relación de trabajo.
2. **Impresión en tinta**, junto con la firma, en:
   - las hojas de registro de jornada (acuse semanal);
   - los recibos de nómina.

## Qué hace el sistema

- **Aviso de privacidad integral** (Cumplimiento → Privacidad):
  - se genera con los datos de la empresa;
  - lleva versión y huella SHA-256.
- **Acuse de recibo y conformidad** por trabajador:
  - sus datos, los dos usos explicados y espacio para firma, fecha y huella;
  - se captura con folio `PRIV-AAAAMMDD-NNN`, la versión del aviso y quién lo capturó;
  - no se puede editar ni borrar.
- **Sin acuse firmado no se puede enrolar la huella.** Hay un aviso en pantalla si alguien tiene huella sin acuse.
- **Si cambia el aviso**, el trabajador aparece como "firmó aviso anterior" y se le recaba de nuevo.
- **Baja:** se borran las plantillas y se conservan las checadas (art. 804 LFT).

## Preguntas para los abogados

1. Sin otro medio de registro, ¿es suficiente el art. 9 fr. IV junto con el acuse de conformidad firmado? ¿O un
   trabajador podría negarse a la huella, y qué se haría en ese caso?
2. ¿La huella en tinta en acuses y recibos queda cubierta por el mismo acuse, aunque no sea estrictamente necesaria para
   la obligación legal (la firma sola bastaría)?
3. ¿El plazo de conservación del aviso (art. 804 LFT) es correcto para checadas y acuses?
4. Texto final del aviso. El generado está en `ejemplos_abogados/ejemplo_aviso_y_consentimiento.pdf`.
5. Sanciones (arts. 57 a 64) y medidas de seguridad mínimas que esperarían ver.
