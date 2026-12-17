"""
Importación masiva de trabajadores desde Excel (.xlsx).

- build_template(): plantilla con columnas, ayudas, listas de turnos y estados
  y, opcionalmente, los trabajadores actuales ya capturados para completarlos.
- parse_xlsx(): lee la hoja "Trabajadores" y devuelve filas normalizadas.
- validate_rows(): revisa cada fila antes de tocar la base (errores bloquean,
  avisos solo informan).
"""
from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Optional

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.shift import Shift, UserShift
from app.models.user import BiometricUser

HOJA_DATOS = "Trabajadores"


@dataclass(frozen=True)
class Columna:
    key: str
    titulo: str
    ayuda: str
    ejemplo: str
    tipo: str = "texto"  # texto | fecha | decimal | turno | estado
    obligatoria: bool = False  # obligatoria al dar de alta
    ancho: int = 18


COLUMNAS: tuple[Columna, ...] = (
    Columna("pin", "PIN", "Número con el que el trabajador se identifica en el reloj. Solo dígitos, único.", "101", obligatoria=True, ancho=9),
    Columna("numero_trabajador", "No. trabajador", "Número de empleado en nómina (Frappe). Si se deja vacío se usa el PIN.", "EMP-101", ancho=14),
    Columna("nombres", "Nombre(s)", "Nombre o nombres de pila.", "JUAN CARLOS", obligatoria=True, ancho=20),
    Columna("apellido_paterno", "Apellido paterno", "", "PÉREZ", obligatoria=True, ancho=18),
    Columna("apellido_materno", "Apellido materno", "Puede quedar vacío si no tiene.", "LÓPEZ", ancho=18),
    Columna("fecha_alta", "Fecha de alta", "Fecha de ingreso a la empresa (dd/mm/aaaa). Vacía = hoy.", "15/03/2022", tipo="fecha", obligatoria=True, ancho=13),
    Columna("turno", "Turno", "Elige de la lista. Sin turno se le aplica el turno general.", "Turno General", tipo="turno", obligatoria=True, ancho=22),
    Columna("puesto", "Puesto", "Puesto o categoría (lo pide el registro de la STPS).", "Operador", obligatoria=True, ancho=20),
    Columna("curp", "CURP", "18 caracteres.", "PELJ850315HDFRPN01", obligatoria=True, ancho=21),
    Columna("rfc", "RFC", "13 caracteres (persona física, con homoclave).", "PELJ850315HA1", ancho=15),
    Columna("nss_imss", "NSS (IMSS)", "11 dígitos.", "12345678901", ancho=13),
    Columna("fecha_nacimiento", "Fecha de nacimiento", "dd/mm/aaaa", "15/03/1985", tipo="fecha", ancho=13),
    Columna("salario_diario", "Salario diario", "Pesos, con dos decimales.", "450.00", tipo="decimal", ancho=12),
    Columna("salario_diario_cotizacion", "SBC", "Salario base de cotización al IMSS.", "472.50", tipo="decimal", ancho=11),
    Columna("card", "Tarjeta", "Número de tarjeta de proximidad, si usa.", "", ancho=11),
    Columna("direccion_calle", "Calle y número", "", "Av. Hidalgo 123", ancho=22),
    Columna("colonia", "Colonia", "", "Centro", ancho=16),
    Columna("codigo_postal", "C.P.", "5 dígitos.", "06000", ancho=8),
    Columna("municipio_alcaldia", "Municipio / Alcaldía", "", "Cuauhtémoc", ancho=18),
    Columna("estado", "Estado", "Elige de la lista.", "Ciudad de México", tipo="estado", ancho=18),
)
COL_BY_KEY = {c.key: c for c in COLUMNAS}

ESTADOS = (
    "Aguascalientes", "Baja California", "Baja California Sur", "Campeche", "Chiapas",
    "Chihuahua", "Ciudad de México", "Coahuila", "Colima", "Durango", "Estado de México",
    "Guanajuato", "Guerrero", "Hidalgo", "Jalisco", "Michoacán", "Morelos", "Nayarit",
    "Nuevo León", "Oaxaca", "Puebla", "Querétaro", "Quintana Roo", "San Luis Potosí",
    "Sinaloa", "Sonora", "Tabasco", "Tamaulipas", "Tlaxcala", "Veracruz", "Yucatán", "Zacatecas",
)

RE_PIN = re.compile(r"^\d{1,9}$")
RE_CURP = re.compile(r"^[A-Z][AEIOUX][A-Z]{2}\d{6}[HMX][A-Z]{2}[B-DF-HJ-NP-TV-ZÑ]{3}[A-Z\d]\d$")
RE_RFC_PF = re.compile(r"^[A-ZÑ&]{4}\d{6}[A-Z\d]{3}$")
RE_NSS = re.compile(r"^\d{11}$")
RE_CP = re.compile(r"^\d{5}$")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", s.lower())


# Encabezado aceptado -> key (por clave técnica, por título y por algunos alias comunes)
_HEADER_ALIASES: dict[str, str] = {}
for _c in COLUMNAS:
    _HEADER_ALIASES[_norm(_c.key)] = _c.key
    _HEADER_ALIASES[_norm(_c.titulo)] = _c.key
for _alias, _key in {
    "nombre": "nombre_completo", "nombrecompleto": "nombre_completo", "nss": "nss_imss",
    "cp": "codigo_postal", "calle": "direccion_calle", "municipio": "municipio_alcaldia",
    "numeroempleado": "numero_trabajador", "noempleado": "numero_trabajador",
    "sbc": "salario_diario_cotizacion", "sd": "salario_diario", "tarjeta": "card",
}.items():
    _HEADER_ALIASES[_alias] = _key


# --------------------------------------------------------------------------- plantilla

def build_template(turnos: list[str], trabajadores: Iterable[dict[str, Any]] = ()) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = HOJA_DATOS

    obligatoria_fill = PatternFill("solid", fgColor="1F4E78")
    opcional_fill = PatternFill("solid", fgColor="5B7DA8")
    blanco = Font(bold=True, color="FFFFFF")

    for idx, col in enumerate(COLUMNAS, start=1):
        cell = ws.cell(row=1, column=idx, value=f"{col.titulo}{' *' if col.obligatoria else ''}")
        cell.font = blanco
        cell.fill = obligatoria_fill if col.obligatoria else opcional_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        texto = col.ayuda + (f"\nEjemplo: {col.ejemplo}" if col.ejemplo else "")
        if texto.strip():
            cell.comment = Comment(texto.strip(), "ADMS")
        letra = get_column_letter(idx)
        ws.column_dimensions[letra].width = col.ancho
        # Formato de la columna: texto para no perder ceros a la izquierda ni
        # convertir CURP/NSS a número; fecha y decimal donde corresponde.
        fmt = {"fecha": "DD/MM/YYYY", "decimal": "#,##0.00"}.get(col.tipo, "@")
        for r in range(2, 502):
            ws.cell(row=r, column=idx).number_format = fmt
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "B2"

    # Catálogos
    cat = wb.create_sheet("Catálogos")
    cat["A1"], cat["B1"] = "Turnos activos", "Estados"
    cat["A1"].font = cat["B1"].font = Font(bold=True)
    for i, t in enumerate(turnos, start=2):
        cat.cell(row=i, column=1, value=t)
    for i, e in enumerate(ESTADOS, start=2):
        cat.cell(row=i, column=2, value=e)
    cat.column_dimensions["A"].width = 30
    cat.column_dimensions["B"].width = 24

    def _lista(key: str, rango: str, msg: str):
        letra = get_column_letter([c.key for c in COLUMNAS].index(key) + 1)
        dv = DataValidation(type="list", formula1=rango, allow_blank=True, showErrorMessage=True,
                            errorTitle="Valor no válido", error=msg)
        ws.add_data_validation(dv)
        dv.add(f"{letra}2:{letra}501")

    if turnos:
        _lista("turno", f"='Catálogos'!$A$2:$A${len(turnos) + 1}", "Elige un turno de la lista (hoja Catálogos).")
    _lista("estado", f"='Catálogos'!$B$2:$B${len(ESTADOS) + 1}", "Elige un estado de la lista.")
    for key in ("fecha_alta", "fecha_nacimiento"):
        letra = get_column_letter([c.key for c in COLUMNAS].index(key) + 1)
        dv = DataValidation(type="date", operator="between", formula1="DATE(1930,1,1)", formula2="DATE(2100,12,31)",
                            allow_blank=True, showErrorMessage=True, errorTitle="Fecha no válida",
                            error="Captura una fecha válida (dd/mm/aaaa).")
        ws.add_data_validation(dv)
        dv.add(f"{letra}2:{letra}501")

    # Trabajadores actuales (para completar sus datos)
    for r, t in enumerate(trabajadores, start=2):
        for c_idx, col in enumerate(COLUMNAS, start=1):
            v = t.get(col.key)
            if v is None or v == "":
                continue
            if col.tipo == "decimal":
                v = float(v)
            ws.cell(row=r, column=c_idx, value=v)

    # Instrucciones
    ins = wb.create_sheet("Instrucciones")
    lineas = [
        ("Cómo llenar la plantilla", None),
        ("1. Captura un trabajador por renglón en la hoja «Trabajadores». No cambies los encabezados.", None),
        ("2. Las columnas marcadas con * son necesarias para dar de alta. Para actualizar a alguien que ya existe basta el PIN y los datos que cambian; las celdas vacías no borran nada.", None),
        ("3. El PIN es el número con el que checa en el reloj. Si el PIN ya existe se actualizan sus datos.", None),
        ("4. Turno y estado se eligen de la lista. Los turnos salen de la hoja «Catálogos».", None),
        ("5. Si se cambia el turno de alguien que ya tenía uno, el nuevo aplica a partir del día de la importación.", None),
        ("6. Antes de guardar, el sistema revisa cada renglón (CURP, RFC, NSS, fechas, turnos, PIN repetidos) y te muestra los errores para corregirlos.", None),
        ("", None),
        ("Columna", "Descripción"),
    ]
    for c in COLUMNAS:
        lineas.append((f"{c.titulo}{' *' if c.obligatoria else ''}", c.ayuda + (f"  Ejemplo: {c.ejemplo}" if c.ejemplo else "")))
    for i, (a, b) in enumerate(lineas, start=1):
        ins.cell(row=i, column=1, value=a)
        if b is not None:
            ins.cell(row=i, column=2, value=b)
    ins["A1"].font = Font(bold=True, size=13)
    ins.cell(row=9, column=1).font = ins.cell(row=9, column=2).font = Font(bold=True)
    ins.column_dimensions["A"].width = 26
    ins.column_dimensions["B"].width = 100

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# --------------------------------------------------------------------------- lectura

def _cell_to_str(v: Any, key: str) -> Optional[str]:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int, float)):
        if isinstance(v, float) and not v.is_integer():
            return repr(v) if key.startswith("salario") else str(v)
        s = str(int(v))
        # Excel guarda como número lo que se capturó sin formato de texto y se
        # come los ceros a la izquierda: los reponemos donde el largo es fijo.
        if key == "codigo_postal" and len(s) < 5:
            s = s.zfill(5)
        if key == "nss_imss" and len(s) < 11:
            s = s.zfill(11)
        return s
    s = str(v).strip()
    return s or None


class ArchivoInvalido(ValueError):
    pass


def parse_xlsx(content: bytes) -> list[dict[str, Any]]:
    try:
        wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except Exception as exc:  # archivo dañado o no es xlsx
        raise ArchivoInvalido("El archivo no es un Excel (.xlsx) válido.") from exc
    ws = wb[HOJA_DATOS] if HOJA_DATOS in wb.sheetnames else wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    try:
        header = next(rows)
    except StopIteration:
        raise ArchivoInvalido("La hoja está vacía.")
    mapping: dict[int, str] = {}
    for idx, h in enumerate(header):
        if h is None:
            continue
        key = _HEADER_ALIASES.get(_norm(str(h).replace("*", "")))
        if key:
            mapping[idx] = key
    if "pin" not in mapping.values():
        raise ArchivoInvalido("No encontré la columna «PIN». Usa la plantilla descargada del sistema.")

    result = []
    for n, raw in enumerate(rows, start=2):
        fila: dict[str, Any] = {"fila": n}
        vacia = True
        for idx, key in mapping.items():
            if idx >= len(raw):
                continue
            val = _cell_to_str(raw[idx], key)
            if val is not None:
                vacia = False
                fila[key] = val
        if not vacia:
            result.append(fila)
    wb.close()
    return result


# --------------------------------------------------------------------------- validación

def parse_date(val: Optional[str]) -> Optional[date]:
    if not val or not str(val).strip():
        return None
    s = str(val).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


@dataclass
class Revision:
    fila: int
    pin: str
    nombre: Optional[str]
    accion: str  # crear | actualizar | omitir | error
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"fila": self.fila, "pin": self.pin, "nombre": self.nombre, "accion": self.accion,
                "errores": self.errores, "avisos": self.avisos}


def _curp_birthdate(curp: str) -> Optional[date]:
    yy, mm, dd = int(curp[4:6]), int(curp[6:8]), int(curp[8:10])
    # El carácter 17 es dígito para nacidos antes de 2000 y letra desde 2000.
    year = (2000 if curp[16].isalpha() else 1900) + yy
    try:
        return date(year, mm, dd)
    except ValueError:
        return None


def _edad(nac: date, hoy: date) -> int:
    return hoy.year - nac.year - ((hoy.month, hoy.day) < (nac.month, nac.day))


def full_name_of(row: dict) -> Optional[str]:
    partes = [row.get("nombres"), row.get("apellido_paterno"), row.get("apellido_materno")]
    if any(p and str(p).strip() for p in partes):
        return " ".join(str(p).strip() for p in partes if p and str(p).strip()).upper()
    if row.get("nombre_completo") and str(row["nombre_completo"]).strip():
        return str(row["nombre_completo"]).strip().upper()
    return None


def validate_rows(
    rows: list[dict],
    existentes: dict[str, dict],
    turnos: dict[str, Any],
    hoy: date,
    mode: str = "upsert",
) -> list[Revision]:
    """
    rows: dicts con las claves de COLUMNAS (+ fila, nombre_completo).
    existentes: pin -> {"id","activo","curp","numero_trabajador","tiene_turno","turno"}.
    turnos: nombre en minúsculas -> objeto turno.
    """
    vistos_pin: dict[str, int] = {}
    vistos_curp: dict[str, int] = {}
    vistos_num: dict[str, int] = {}
    curp_db = {e["curp"]: p for p, e in existentes.items() if e.get("curp")}
    num_db = {e["numero_trabajador"]: p for p, e in existentes.items() if e.get("numero_trabajador")}
    revisiones: list[Revision] = []

    for i, row in enumerate(rows):
        fila = int(row.get("fila") or i + 2)
        pin = str(row.get("pin") or "").strip()
        if pin.endswith(".0"):
            pin = pin[:-2]
        row["pin"] = pin
        rev = Revision(fila=fila, pin=pin or "—", nombre=full_name_of(row), accion="crear")
        E, A = rev.errores, rev.avisos
        existente = existentes.get(pin)

        if not pin:
            E.append("Falta el PIN.")
        elif not RE_PIN.match(pin):
            E.append(f"PIN «{pin}» no válido: solo dígitos, hasta 9.")
        elif pin in vistos_pin:
            E.append(f"PIN repetido en el archivo (también en la fila {vistos_pin[pin]}).")
        if pin:
            vistos_pin.setdefault(pin, fila)

        if existente:
            rev.accion = "actualizar"
            if mode == "create_only":
                rev.accion = "omitir"
                A.append("El PIN ya existe; se omite (modo «solo nuevos»).")
            if not existente.get("activo"):
                A.append("Este trabajador está dado de baja; se actualizan sus datos pero sigue de baja.")
            if rev.nombre is None:
                rev.nombre = existente.get("nombre")
        else:
            if not rev.nombre:
                E.append("Falta el nombre (Nombre(s) y Apellido paterno).")
            elif not (row.get("nombres") and row.get("apellido_paterno")) and not row.get("nombre_completo"):
                A.append("Falta Nombre(s) o Apellido paterno.")

        # Fechas
        for key, titulo in (("fecha_alta", "Fecha de alta"), ("fecha_nacimiento", "Fecha de nacimiento")):
            if row.get(key) and parse_date(row[key]) is None:
                E.append(f"{titulo} «{row[key]}» no es una fecha válida (dd/mm/aaaa).")
        f_alta = parse_date(row.get("fecha_alta"))
        f_nac = parse_date(row.get("fecha_nacimiento"))
        if not existente and not row.get("fecha_alta"):
            A.append(f"Sin fecha de alta: se usará hoy ({hoy.strftime('%d/%m/%Y')}).")
        if f_alta and f_alta > hoy:
            A.append(f"La fecha de alta ({f_alta.strftime('%d/%m/%Y')}) es futura.")
        if f_nac:
            if f_nac >= hoy:
                E.append("La fecha de nacimiento no puede ser hoy ni futura.")
            else:
                edad = _edad(f_nac, f_alta or hoy)
                if edad < 15:
                    E.append(f"Tendría {edad} años a su fecha de alta: la LFT prohíbe el trabajo de menores de 15.")
                elif edad < 18:
                    A.append(f"Menor de edad ({edad} años): aplican las restricciones de jornada de la LFT para menores.")
            if f_alta and f_nac >= f_alta:
                E.append("La fecha de nacimiento es posterior a la de alta.")

        # CURP
        curp = (row.get("curp") or "").strip().upper()
        if curp:
            row["curp"] = curp
            if not RE_CURP.match(curp):
                E.append(f"CURP «{curp}» no tiene el formato correcto (18 caracteres).")
            else:
                nac_curp = _curp_birthdate(curp)
                if f_nac and nac_curp and nac_curp != f_nac:
                    A.append(f"La fecha de nacimiento no coincide con la CURP ({nac_curp.strftime('%d/%m/%Y')}).")
            if curp in vistos_curp:
                E.append(f"CURP repetida en el archivo (fila {vistos_curp[curp]}).")
            vistos_curp.setdefault(curp, fila)
            otro = curp_db.get(curp)
            if otro and otro != pin:
                E.append(f"Esa CURP ya la tiene el trabajador con PIN {otro}.")
        elif not (existente and existente.get("curp")):
            A.append("Sin CURP: el registro de la STPS la pide.")

        # Número de trabajador
        num = (row.get("numero_trabajador") or "").strip()
        if num:
            if num in vistos_num:
                E.append(f"No. trabajador repetido en el archivo (fila {vistos_num[num]}).")
            vistos_num.setdefault(num, fila)
            otro = num_db.get(num)
            if otro and otro != pin:
                E.append(f"El No. trabajador {num} ya lo tiene el PIN {otro}.")

        # RFC / NSS / CP
        rfc = (row.get("rfc") or "").strip().upper()
        if rfc:
            row["rfc"] = rfc
            if not RE_RFC_PF.match(rfc):
                E.append(f"RFC «{rfc}» no válido (persona física: 13 caracteres con homoclave).")
            elif curp and RE_CURP.match(curp) and rfc[:10] != curp[:10]:
                A.append("Los primeros 10 caracteres del RFC no coinciden con la CURP.")
        nss = (row.get("nss_imss") or "").strip()
        if nss and not RE_NSS.match(nss):
            E.append(f"NSS «{nss}» no válido: deben ser 11 dígitos.")
        cp = (row.get("codigo_postal") or "").strip()
        if cp and not RE_CP.match(cp):
            E.append(f"C.P. «{cp}» no válido: 5 dígitos.")
        if row.get("estado") and row["estado"] not in ESTADOS:
            match = next((e for e in ESTADOS if _norm(e) == _norm(row["estado"])), None)
            if match:
                row["estado"] = match
            else:
                A.append(f"Estado «{row['estado']}» no está en el catálogo.")

        # Salarios
        sal = {}
        for key, titulo in (("salario_diario", "Salario diario"), ("salario_diario_cotizacion", "SBC")):
            v = row.get(key)
            if v in (None, ""):
                continue
            try:
                d = Decimal(str(v).replace("$", "").replace(",", "").strip())
            except InvalidOperation:
                E.append(f"{titulo} «{v}» no es un número.")
                continue
            if d <= 0:
                E.append(f"{titulo} debe ser mayor a cero.")
            sal[key] = d
            row[key] = str(d.quantize(Decimal("0.01")))
        if "salario_diario" in sal and "salario_diario_cotizacion" in sal and sal["salario_diario_cotizacion"] < sal["salario_diario"]:
            A.append("El SBC es menor que el salario diario.")

        # Turno
        turno = (row.get("turno") or "").strip()
        if turno:
            if turno.lower() not in turnos:
                E.append(f"El turno «{turno}» no existe. Opciones: {', '.join(sorted(t.nombre for t in turnos.values()))}.")
            elif existente and existente.get("turno") and existente["turno"].lower() != turno.lower():
                A.append(f"Cambia de turno «{existente['turno']}» → «{turno}» a partir de hoy.")
        elif not (existente and existente.get("tiene_turno")):
            A.append("Sin turno: se le aplicará el turno general y cada día sin checada contará como falta.")

        if not (row.get("puesto") or (existente and existente.get("puesto"))):
            A.append("Sin puesto: el registro de la STPS lo pide.")

        if E:
            rev.accion = "error"
        revisiones.append(rev)
    return revisiones


async def import_context(db: AsyncSession, hoy: date):
    """Turnos activos (por nombre) y trabajadores existentes (por PIN) con su turno vigente hoy."""
    shifts = (await db.execute(select(Shift).where(Shift.is_active.is_(True)).order_by(Shift.nombre))).scalars().all()
    turnos = {s.nombre.strip().lower(): s for s in shifts}
    users = (await db.execute(select(BiometricUser))).scalars().all()
    vigentes = dict((await db.execute(
        select(UserShift.biometric_user_id, Shift.nombre)
        .join(Shift, Shift.id == UserShift.shift_id)
        .where(UserShift.start_date <= hoy, (UserShift.end_date.is_(None) | (UserShift.end_date >= hoy)))
        .order_by(UserShift.start_date.asc())
    )).all())
    existentes = {
        u.pin.strip(): {
            "user": u, "id": u.id, "activo": u.is_active, "curp": (u.curp or "").upper() or None,
            "numero_trabajador": u.numero_trabajador, "puesto": u.puesto, "nombre": u.name,
            "turno": vigentes.get(u.id), "tiene_turno": u.id in vigentes,
        }
        for u in users
    }
    return shifts, turnos, existentes
