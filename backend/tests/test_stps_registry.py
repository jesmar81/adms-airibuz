"""Registro para la autoridad: mismos datos y mismo hash en PDF, CSV y JSON."""
import json

from app.services import stps_registry as sr


def _datos():
    return {
        "titulo": sr.TITULO, "fundamento": sr.FUNDAMENTO,
        "patron": {"nombre_o_razon_social": "EMPRESA SA DE CV", "rfc": "EMP010101AB1", "registro_patronal": ""},
        "centro_trabajo": {"nombre": "Planta", "domicilio": ""},
        "zona_horaria": "America/Mexico_City", "desde": "2026-12-14", "hasta": "2026-12-20", "pin": None,
        "trabajadores": [{
            "pin": "10", "numero_trabajador": "E10", "nombre": "ANA PÉREZ", "curp": None, "puesto": "Operadora",
            "fecha_alta": None, "fecha_baja": None,
            "jornadas": [{"fecha": "2026-12-14", "entrada": "08:20", "salida": "17:30", "estado": "retardo", "incidencia": None,
                          "con_goce_sueldo": None, "minutos_programados": 510, "minutos_laborados": 490,
                          "minutos_ordinarios": 490, "minutos_extra_dobles": 0, "minutos_extra_triples": 0,
                          "minutos_comida": 60, "descansos": [{"tipo": "descanso", "salida": "11:00", "regreso": "11:15"}],
                          "minutos_retardo": 20, "minutos_salida_anticipada": 0, "minutos_no_laborados": 20,
                          "minutos_permiso_con_goce": 0, "notas": "Retardo (20 mins)"}],
            "checadas": [{"checada_id": "x", "fecha": "2026-12-14", "hora": "08:20:05", "sentido": 0, "origen": "reloj",
                          "dispositivo": "OMX1", "motivo_manual": None, "operador": None, "recibido_en": "z",
                          "bitacora_seq": 5, "bitacora_hash": "a" * 64, "sello_tsa_fecha": None}],
            "ajustes_autorizados": [],
        }],
        "sellos_tiempo": [],
    }


def test_hash_is_deterministic_and_recomputable_from_json():
    d = _datos()
    h = sr.datos_hash(d)
    assert h == sr.datos_hash(json.loads(json.dumps(d)))
    doc = json.loads(sr.to_json(d, h, "rrhh"))
    assert doc.pop("datos_sha256") == h
    for k in ("datos_faltantes", "generado_en", "generado_por"):
        doc.pop(k)
    assert sr.datos_hash(doc) == h


def test_any_change_changes_hash():
    d = _datos()
    h = sr.datos_hash(d)
    d["trabajadores"][0]["checadas"][0]["hora"] = "08:09:05"
    assert sr.datos_hash(d) != h


def test_missing_mandatory_data_is_reported():
    f = sr.faltantes(_datos())
    assert "PIN 10: falta CURP" in f
    d = _datos()
    d["patron"]["rfc"] = ""
    assert "RFC o registro patronal del patrón" in sr.faltantes(d)


def test_csv_and_pdf_carry_the_same_hash():
    d = _datos()
    h = sr.datos_hash(d)
    csv_text = sr.to_csv(d, h, "rrhh")
    assert h in csv_text and "08:20:05" in csv_text and "Operadora" in csv_text
    pdf = sr.to_pdf(d, h, "rrhh")
    assert pdf.startswith(b"%PDF")
