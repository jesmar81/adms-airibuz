"""
Aviso de privacidad y consentimiento para la huella (LFPDPPP publicada en el DOF el 20-mar-2025).

- La huella se trata como dato sensible por criterio conservador.
- Plantilla en el reloj: es el ÚNICO medio de registro (la empresa no usa contraseñas ni tarjetas porque se
  prestan para que otro cheque). Se apoya en la obligación legal del registro de jornada (art. 132 fr. XXXIV
  LFT; art. 9 fr. IV LFPDPPP). El trabajador firma un ACUSE DE RECIBO del aviso, no un sí/no. Si su huella no
  se puede leer, el supervisor registra la checada manual con autorización (queda en la bitácora).
- Huella en tinta en acuses y recibos: complemento obligatorio de la firma en los documentos de jornada y nómina.
- Un solo formato: ACUSE DE RECIBO Y CONFORMIDAD con el aviso (usos y alcances), firmado de puño y letra; sin
  casillas ni opciones. Esa firma cubre también el consentimiento por escrito del art. 8.
- Art. 15: contenido mínimo del aviso. Art. 16: en formatos impresos se da a conocer al recabar los datos.
- Art. 7: el consentimiento se revoca en cualquier momento, sin efectos retroactivos.
- Art. 31: derechos ARCO, respuesta en 20 días hábiles y ejecución en 15.

Un solo texto (con los datos de la empresa) genera el PDF y su huella SHA-256; cada consentimiento guarda
la versión y la huella del aviso que el trabajador firmó.
"""
from __future__ import annotations

import io
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional, Tuple

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.command import CommandState, DeviceCommand
from app.models.fingerprint import Fingerprint
from app.models.privacy_consent import PrivacyConsent
from app.models.user import BiometricUser
from app.services.prenomina import sha256_hex

AVISO_VERSION = "2026-12-17.2"


class PrivacyError(Exception):
    def __init__(self, mensaje: str, status: int = 409):
        super().__init__(mensaje)
        self.mensaje, self.status = mensaje, status


def _v(company: Dict[str, str], k: str, falta: str) -> str:
    return (company.get(k) or "").strip() or falta


def aviso_secciones(company: Dict[str, str]) -> List[Tuple[str, List[str]]]:
    """Texto del aviso integral. Cambiarlo exige subir AVISO_VERSION (y recabar de nuevo el consentimiento
    si se agrega una finalidad, art. 11)."""
    empresa = _v(company, "empresa_nombre", "[RAZÓN SOCIAL]")
    domicilio = _v(company, "centro_domicilio", "[DOMICILIO]")
    rfc = (company.get("empresa_rfc") or "").strip()
    resp = _v(company, "privacidad_responsable", "el Departamento de Recursos Humanos")
    correo = _v(company, "privacidad_correo", "[CORREO DE DATOS PERSONALES]")
    tel = (company.get("privacidad_telefono") or "").strip()
    contacto = f"{resp}, en el domicilio señalado, por correo a {correo}" + (f" o al teléfono {tel}" if tel else "")
    return [
        ("I. Responsable", [
            f"{empresa}{f' (RFC {rfc})' if rfc else ''}, con domicilio en {domicilio}, es responsable del tratamiento "
            "de sus datos personales conforme a la Ley Federal de Protección de Datos Personales en Posesión de los "
            "Particulares (LFPDPPP).",
            f"Las solicitudes sobre sus datos las atiende {contacto}.",
        ]),
        ("II. Datos personales que tratamos", [
            "Identificación y contacto: nombre, CURP, RFC, número de seguridad social, fecha de nacimiento, domicilio.",
            "Laborales: número de trabajador, puesto, turno, fecha de ingreso y de baja.",
            "Registro de jornada: fecha y hora de cada entrada, salida, comida y descanso; incidencias, permisos, "
            "tiempo extra, reclamaciones y sus resoluciones.",
            "<b>Datos personales sensibles:</b> (a) la <b>plantilla biométrica de su huella dactilar</b> que guarda el "
            "reloj checador para identificarlo; (b) la <b>impresión de su huella dactilar en tinta</b> que se pone en las "
            "hojas de registro de jornada (acuses semanales) y en los recibos de nómina, junto con su firma.",
            "La plantilla biométrica no es una fotografía de la huella: es un conjunto de puntos característicos del que "
            "no puede reconstruirse la imagen. Se guarda cifrada (AES-256) en el servidor de la empresa y en los relojes "
            "checadores, y no se usa para ningún otro fin.",
        ]),
        ("III. Finalidades", [
            "<b>Necesarias para la relación de trabajo</b> (art. 9, fr. I y IV LFPDPPP): llevar el registro electrónico de "
            "jornada que exige la Ley Federal del Trabajo (art. 132 fr. XXXIV y 804); <b>identificarlo en el reloj checador "
            "mediante la plantilla de su huella dactilar</b>; calcular la pre-nómina y la nómina; cumplir obligaciones ante "
            "el IMSS, INFONAVIT, SAT y STPS; atender reclamaciones sobre sus tiempos.",
            "<b>Por qué con huella.</b> El registro de jornada debe ser personal y confiable. La huella es el único medio "
            "de registro en el reloj porque no puede prestarse: la empresa no usa contraseñas ni tarjetas, que permiten que "
            "otra persona registre la asistencia de alguien más. Si su huella no puede leerse (por desgaste, lesión u otra "
            "causa), su supervisor registrará la entrada o salida de forma manual, con autorización y constancia en el "
            "registro; nunca se le descontará tiempo por una falla de lectura.",
            "<b>Huella en tinta.</b> Las hojas de registro de jornada (acuses semanales) y los recibos de nómina llevan, "
            "además de su firma, la impresión de su huella en tinta, para dar certeza de que usted es quien los firma. "
            "Esos documentos se guardan en el expediente laboral con acceso restringido.",
            "Al firmar el acuse de recibo y conformidad de este aviso, usted manifiesta por escrito que conoce y acepta "
            "estos usos de su huella (art. 8 LFPDPPP).",
        ]),
        ("IV. Transferencias", [
            "Sus datos no se venden ni se comparten con terceros para fines comerciales. Solo se comunican a autoridades "
            "(IMSS, INFONAVIT, SAT, STPS, autoridades laborales o judiciales) cuando una ley o una orden lo exige "
            "(art. 36 LFPDPPP), casos que no requieren su consentimiento. Su plantilla biométrica nunca se transfiere.",
            "El sistema de nómina de la empresa recibe sus tiempos e incidencias; es un sistema propio del mismo "
            "responsable. Para sellar la integridad del registro se envía a una autoridad de sellado de tiempo solo una "
            "huella criptográfica (SHA-256) del registro, que no contiene datos personales.",
        ]),
        ("V. Cómo ejercer sus derechos ARCO", [
            "Usted puede Acceder a sus datos, Rectificarlos, Cancelarlos u Oponerse a su tratamiento (derechos ARCO), "
            "de forma gratuita.",
            f"Presente su solicitud por escrito ante {contacto}, con su nombre, una identificación, la descripción de lo "
            "que solicita y, en su caso, el documento que acredite la representación.",
            "Le responderemos en un máximo de 20 días hábiles y, si procede, lo haremos efectivo dentro de los 15 días "
            "hábiles siguientes (art. 31 LFPDPPP).",
            "El uso de su huella en el reloj y en los documentos de jornada y nómina es necesario para cumplir la "
            "obligación legal del registro de jornada; por eso, mientras dure la relación de trabajo, una solicitud de "
            "cancelación u oposición sobre esos usos podrá negarse por esa causa, y se le responderá por escrito con el "
            "fundamento. Por la misma razón, estos usos no dependen de un consentimiento que pueda revocarse mientras "
            "dure la relación de trabajo. Los documentos ya firmados se conservan por obligación legal.",
        ]),
        ("VI. Conservación y seguridad", [
            "La plantilla biométrica se borra del servidor y de los relojes al terminar la relación de trabajo.",
            "Los registros de jornada se conservan durante la relación de trabajo y un año después de que termine "
            "(art. 804 LFT); la nómina y sus recibos, el plazo que fijan las leyes fiscales y de seguridad social.",
            "El registro de jornada no puede alterarse ni borrarse: cada corrección queda en una bitácora con sello de "
            "tiempo. El acceso al sistema es personal, con doble verificación para administradores, y se respalda a diario.",
        ]),
        ("VII. Cambios a este aviso", [
            "Cualquier cambio se le dará a conocer por escrito en el centro de trabajo y mediante el aviso impreso que se "
            "le entregue. Si se agrega una finalidad que requiera consentimiento, se le solicitará de nuevo.",
            f"Versión del {AVISO_VERSION}.",
        ]),
    ]


def aviso_hash(company: Dict[str, str]) -> str:
    texto = "\n".join(t + "\n" + "\n".join(ps) for t, ps in aviso_secciones(company))
    return sha256_hex(AVISO_VERSION + "\n" + texto)


# ------------------------------------------------------------------------------------------ PDF
def _styles():
    ss = getSampleStyleSheet()
    return {
        "t": ParagraphStyle("t", parent=ss["Title"], fontSize=13, leading=16, spaceAfter=4),
        "h": ParagraphStyle("h", parent=ss["Heading4"], fontSize=9.5, leading=12, spaceBefore=6, spaceAfter=2),
        "p": ParagraphStyle("p", parent=ss["BodyText"], fontSize=8.5, leading=11, spaceAfter=3, alignment=4),
        "s": ParagraphStyle("s", parent=ss["BodyText"], fontSize=7.5, leading=9.5, textColor=colors.grey),
    }


def _aviso_flow(company: Dict[str, str], st) -> list:
    out = [Paragraph("AVISO DE PRIVACIDAD INTEGRAL PARA TRABAJADORES", st["t"]),
           Paragraph("Registro de jornada, control de asistencia con huella dactilar y documentos de nómina", st["s"]),
           Spacer(1, 4)]
    for titulo, ps in aviso_secciones(company):
        out.append(Paragraph(titulo, st["h"]))
        out.extend(Paragraph(p, st["p"]) for p in ps)
    out.append(Spacer(1, 4))
    out.append(Paragraph(f"Huella del aviso (SHA-256): {aviso_hash(company)}", st["s"]))
    return out


def _consent_flow(company: Dict[str, str], u: BiometricUser, st) -> list:
    nombre = u.nombre_reloj or u.name or f"PIN {u.pin}"
    empresa = _v(company, "empresa_nombre", "[RAZÓN SOCIAL]")
    datos = [["Nombre", nombre, "PIN / No. trabajador", f"{u.pin} / {u.numero_trabajador or '—'}"],
             ["CURP", u.curp or "—", "Puesto", u.puesto or "—"]]
    t = Table(datos, colWidths=[28 * mm, 70 * mm, 38 * mm, 52 * mm])
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                           ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke), ("BACKGROUND", (2, 0), (2, -1), colors.whitesmoke)]))
    firma = Table([["", ""], ["Firma del trabajador", "Huella"]],
                  colWidths=[120 * mm, 40 * mm], rowHeights=[28 * mm, 6 * mm])
    firma.setStyle(TableStyle([("LINEABOVE", (0, 1), (0, 1), 0.6, colors.black), ("BOX", (1, 0), (1, 0), 0.6, colors.black),
                               ("FONTSIZE", (0, 1), (-1, 1), 8), ("ALIGN", (0, 1), (-1, 1), "CENTER")]))
    return [
        Paragraph("ACUSE DE RECIBO Y CONFORMIDAD CON EL AVISO DE PRIVACIDAD", st["t"]),
        Paragraph(f"LFPDPPP arts. 8, 9 y 15 · Responsable: {empresa} · Aviso versión {AVISO_VERSION}", st["s"]),
        Spacer(1, 6), t, Spacer(1, 8),
        Paragraph("Declaro que recibí y leí el aviso de privacidad integral que acompaña a este documento y que conozco los "
                  "usos y alcances de mi huella dactilar:", st["p"]),
        Paragraph("<b>a)</b> La <b>plantilla biométrica</b> de mi huella en el reloj checador, cifrada, como único medio "
                  "para registrar mi jornada (art. 132 fr. XXXIV LFT), para que nadie más pueda registrar mi asistencia. "
                  "Si mi huella no puede leerse, mi supervisor registrará mis entradas y salidas de forma manual, con "
                  "constancia.", st["p"]),
        Paragraph("<b>b)</b> La <b>impresión de mi huella en tinta</b>, junto con mi firma, en las hojas de registro de "
                  "jornada (acuses semanales) y en los recibos de nómina.", st["p"]),
        Paragraph("Manifiesto por escrito que estoy de acuerdo con estos usos. Sé que mi plantilla se borra al terminar la "
                  "relación de trabajo y que puedo ejercer mis derechos ARCO como indica el aviso.", st["p"]),
        Spacer(1, 10),
        Paragraph("Lugar y fecha: ______________________________________________", st["p"]), Spacer(1, 14),
        KeepTogether([firma]), Spacer(1, 8),
        Paragraph("Quien recibe por la empresa (nombre y firma): ______________________________________________", st["p"]),
        Spacer(1, 6),
        Paragraph(f"Huella del aviso (SHA-256): {aviso_hash(company)}. Original para el expediente; copia para el trabajador.", st["s"]),
    ]


def build_pdf(company: Dict[str, str], workers: Optional[List[BiometricUser]] = None) -> bytes:
    """Sin trabajadores: solo el aviso (para publicarlo). Con trabajadores: aviso + formato de consentimiento de cada uno."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm,
                            bottomMargin=12 * mm, title="Aviso de privacidad y consentimiento")
    st = _styles()
    flow: list = []
    if not workers:
        flow = _aviso_flow(company, st)
    for i, u in enumerate(workers or []):
        if i:
            flow.append(PageBreak())
        flow.extend(_aviso_flow(company, st))
        flow.append(PageBreak())
        flow.extend(_consent_flow(company, u, st))
    doc.build(flow)
    return buf.getvalue()


# ---------------------------------------------------------------------------------- consentimientos
@dataclass
class Estado:
    estado: str                    # sin_registro | otorgado | revocado
    biometrico_reloj: bool
    huella_documentos: bool
    folio: Optional[str] = None
    fecha_firma: Optional[date] = None
    aviso_version: Optional[str] = None

    def as_dict(self) -> dict:
        return {"estado": self.estado, "biometrico_reloj": self.biometrico_reloj, "huella_documentos": self.huella_documentos,
                "folio": self.folio, "fecha_firma": self.fecha_firma.isoformat() if self.fecha_firma else None,
                "aviso_version": self.aviso_version, "aviso_vigente": self.aviso_version == AVISO_VERSION}


def _estado_de(c: Optional[PrivacyConsent]) -> Estado:
    if c is None:
        return Estado("sin_registro", False, False)
    # El acuse (biometrico_reloj) no se revoca; "revocado" solo retira la huella en tinta.
    return Estado(c.tipo, c.biometrico_reloj, c.huella_documentos, c.folio, c.fecha_firma, c.aviso_version)


async def estado(db: AsyncSession, pin: str) -> Estado:
    c = (await db.execute(select(PrivacyConsent).where(PrivacyConsent.pin == pin)
                          .order_by(PrivacyConsent.capturado_at.desc()).limit(1))).scalars().first()
    return _estado_de(c)


async def estados(db: AsyncSession) -> Dict[str, Estado]:
    rows = (await db.execute(select(PrivacyConsent).distinct(PrivacyConsent.pin)
                             .order_by(PrivacyConsent.pin, PrivacyConsent.capturado_at.desc()))).scalars().all()
    return {c.pin: _estado_de(c) for c in rows}


async def exigir_biometrico(db: AsyncSession, pin: str) -> None:
    e = await estado(db, pin)
    if not e.biometrico_reloj:
        raise PrivacyError("Falta el acuse de recibo del aviso de privacidad firmado por el trabajador. Entrégale el "
                           "aviso y captura su firma en Cumplimiento → Privacidad antes de enrolar su huella.")


async def borrar_huellas(db: AsyncSession, pin: str, reenviar_usuario: bool) -> int:
    """
    Borra las plantillas del servidor y de cada reloj. En el reloj se quita al usuario completo (orden verificada)
    y, si sigue activo, se vuelve a dar de alta sin huellas.
    """
    from app.services.enrollment import userinfo_command

    rows = (await db.execute(select(BiometricUser).where(BiometricUser.pin == pin))).scalars().all()
    if not rows:
        return 0
    ids = [r.id for r in rows]
    n = (await db.execute(select(func.count()).select_from(Fingerprint).where(Fingerprint.biometric_user_id.in_(ids)))).scalar_one()
    await db.execute(delete(Fingerprint).where(Fingerprint.biometric_user_id.in_(ids)))
    for r in rows:
        if not r.is_active:
            continue
        db.add(DeviceCommand(id=uuid.uuid4(), device_id=r.device_id, state=CommandState.PENDING,
                             cmd_text=f"DATA DELETE USERINFO PIN={r.pin}"))
        if reenviar_usuario:
            db.add(DeviceCommand(id=uuid.uuid4(), device_id=r.device_id, state=CommandState.PENDING,
                                 cmd_text=userinfo_command(r)))
    return n


async def _folio(db: AsyncSession, hoy: date) -> str:
    pref = f"PRIV-{hoy:%Y%m%d}-"
    n = (await db.execute(select(func.count()).select_from(PrivacyConsent).where(PrivacyConsent.folio.like(pref + "%")))).scalar_one()
    return f"{pref}{n + 1:03d}"


async def registrar(db: AsyncSession, *, pin: str, tipo: str, biometrico_reloj: bool, huella_documentos: bool,
                    fecha_firma: date, observaciones: Optional[str], actor: str, company: Dict[str, str], hoy: date) -> dict:
    if tipo not in ("otorgado", "revocado"):
        raise PrivacyError("Tipo inválido.", 422)
    if fecha_firma > hoy:
        raise PrivacyError("La fecha de firma no puede ser futura.", 422)
    if not (await db.execute(select(BiometricUser.id).where(BiometricUser.pin == pin).limit(1))).scalar_one_or_none():
        raise PrivacyError("Trabajador no encontrado.", 404)
    if tipo != "otorgado":
        raise PrivacyError("El acuse de conformidad no se revoca. Las solicitudes sobre los datos (ARCO) se atienden "
                           "por escrito con el responsable de datos personales.", 422)
    # Acuse de recibo y conformidad: cubre la plantilla del reloj y la huella en tinta.
    biometrico_reloj = huella_documentos = True
    c = PrivacyConsent(id=uuid.uuid4(), folio=await _folio(db, hoy), pin=pin, tipo=tipo,
                       biometrico_reloj=biometrico_reloj, huella_documentos=huella_documentos,
                       aviso_version=AVISO_VERSION, aviso_sha256=aviso_hash(company), fecha_firma=fecha_firma,
                       observaciones=(observaciones or "").strip() or None, capturado_por=actor)
    db.add(c)
    await db.flush()
    return {"ok": True, "folio": c.folio, "estado": _estado_de(c).as_dict(), "huellas_borradas": 0}


def out(c: PrivacyConsent) -> dict:
    return {"id": str(c.id), "folio": c.folio, "pin": c.pin, "tipo": c.tipo, "biometrico_reloj": c.biometrico_reloj,
            "huella_documentos": c.huella_documentos, "aviso_version": c.aviso_version, "aviso_sha256": c.aviso_sha256,
            "fecha_firma": c.fecha_firma.isoformat(), "observaciones": c.observaciones, "capturado_por": c.capturado_por,
            "capturado_at": c.capturado_at.isoformat() if c.capturado_at else None}
