"""Pre-nómina: incidencias, documento canónico, firma de webhooks y acuse PDF."""
import hashlib
import hmac
import json
import uuid
from datetime import date

from app.models.prenomina import PayrollPeriodSnapshot
from app.services.acknowledgments import build_acuses_pdf, employee_document, folio_for
from app.services.prenomina import (
    EVENT_INCIDENCIAS,
    EVENT_TIEMPOS,
    canonical_json,
    event_bodies,
    incidencias_from_days,
    sha256_hex,
    summarize_incidencias,
)
from app.services.webhooks import sign

CONCEPTS = {
    c: {"nombre": c.title(), "tipo": t, "unidad": u, "clave_externa": f"FR-{c[:6]}", "activo": True}
    for c, t, u in [
        ("TIEMPO_NO_LABORADO", "deduccion", "minutos"), ("FALTA_INJUSTIFICADA", "deduccion", "dias"),
        ("PERMISO_SIN_GOCE", "deduccion", "dias"), ("INCAPACIDAD", "deduccion", "dias"),
        ("HORAS_EXTRA_DOBLES", "percepcion", "minutos"), ("HORAS_EXTRA_TRIPLES", "percepcion", "minutos"),
        ("PRIMA_DOMINICAL", "percepcion", "dias"), ("DESCANSO_LABORADO", "percepcion", "dias"),
        ("FESTIVO_LABORADO", "percepcion", "dias"), ("VACACIONES", "informativo", "dias"),
        ("PERMISO_CON_GOCE", "informativo", "dias"), ("FALTA_JUSTIFICADA", "informativo", "dias"),
        ("RETARDO", "informativo", "eventos"),
    ]
}


def _day(fecha, estatus, **kw):
    base = {"fecha": fecha, "dia_semana": date.fromisoformat(fecha).isoweekday(), "estatus": estatus,
            "tipo_incidencia": None, "minutos_no_laborados": 0, "minutos_retardo": 0, "minutos_laborados": 480,
            "minutos_extra_dobles": 0, "minutos_extra_triples": 0, "es_domingo": date.fromisoformat(fecha).isoweekday() == 7,
            "con_goce_sueldo": True, "folio_imss": None}
    base.update(kw)
    return base


def _codes(incs):
    return [(i["concepto"], i["cantidad"], i["fecha"]) for i in incs]


def test_tardiness_beyond_tolerance_and_early_leave_become_minutes():
    dias = [_day("2027-01-04", "retardo", minutos_retardo=20, minutos_no_laborados=20 + 15)]
    assert _codes(incidencias_from_days(dias, CONCEPTS)) == [
        ("TIEMPO_NO_LABORADO", 35, "2027-01-04"), ("RETARDO", 1, "2027-01-04"),
    ]


def test_within_tolerance_produces_nothing():
    assert incidencias_from_days([_day("2027-01-04", "normal")], CONCEPTS) == []


def test_absence_is_sent_as_day_not_minutes():
    dias = [_day("2027-01-05", "falta", minutos_laborados=0, minutos_no_laborados=480, con_goce_sueldo=False)]
    assert _codes(incidencias_from_days(dias, CONCEPTS)) == [("FALTA_INJUSTIFICADA", 1, "2027-01-05")]


def test_justified_variants():
    dias = [
        _day("2027-01-04", "justificado", tipo_incidencia="vacaciones", minutos_laborados=0),
        _day("2027-01-05", "justificado", tipo_incidencia="incapacidad_enfermedad_general", folio_imss="AB123", minutos_laborados=0),
        _day("2027-01-06", "justificado", tipo_incidencia="permiso_personal", con_goce_sueldo=False, minutos_laborados=0),
        _day("2027-01-07", "justificado", tipo_incidencia="permiso_paternidad", con_goce_sueldo=True, minutos_laborados=0),
    ]
    incs = incidencias_from_days(dias, CONCEPTS)
    assert _codes(incs) == [
        ("VACACIONES", 1, "2027-01-04"), ("INCAPACIDAD", 1, "2027-01-05"),
        ("PERMISO_SIN_GOCE", 1, "2027-01-06"), ("PERMISO_CON_GOCE", 1, "2027-01-07"),
    ]
    assert incs[1]["referencia"] == "AB123"


def test_rest_day_and_sunday_worked_and_overtime():
    dias = [
        _day("2027-01-10", "dia_libre", tipo_incidencia="descanso_semanal", minutos_laborados=300),  # domingo
        _day("2027-01-11", "normal", minutos_extra_dobles=240, minutos_extra_triples=60),
        _day("2027-01-12", "festivo_laborado", minutos_laborados=420),
    ]
    assert _codes(incidencias_from_days(dias, CONCEPTS)) == [
        ("DESCANSO_LABORADO", 1, "2027-01-10"), ("PRIMA_DOMINICAL", 1, "2027-01-10"),
        ("HORAS_EXTRA_DOBLES", 240, "2027-01-11"), ("HORAS_EXTRA_TRIPLES", 60, "2027-01-11"),
        ("FESTIVO_LABORADO", 1, "2027-01-12"),
    ]


def test_inactive_concept_is_not_sent_and_external_key_travels():
    c = {**CONCEPTS, "RETARDO": {**CONCEPTS["RETARDO"], "activo": False}}
    incs = incidencias_from_days([_day("2027-01-04", "retardo", minutos_retardo=12, minutos_no_laborados=12)], c)
    assert [i["concepto"] for i in incs] == ["TIEMPO_NO_LABORADO"]
    assert incs[0]["clave_externa"] == "FR-TIEMPO"


def test_summary_totals():
    incs = incidencias_from_days([
        _day("2027-01-04", "retardo", minutos_retardo=20, minutos_no_laborados=20),
        _day("2027-01-05", "retardo", minutos_retardo=11, minutos_no_laborados=11),
    ], CONCEPTS)
    tot = {t["concepto"]: t["cantidad"] for t in summarize_incidencias(incs)}
    assert tot == {"TIEMPO_NO_LABORADO": 31, "RETARDO": 2}


def _payload():
    emp = {"pin": "1001", "numero_trabajador": "E-1", "nombre": "Ana Pérez", "rfc": None, "curp": None, "nss": None,
           "dias": [{**_day("2027-01-04", "retardo", minutos_retardo=20, minutos_no_laborados=20),
                     "horario_programado": {"entrada": "08:00", "salida": "17:00", "tolerancia_minutos": 10},
                     "entrada": "2027-01-04T08:20:00-06:00", "salida": "2027-01-04T17:00:00-06:00",
                     "checadas": [{"hora": "2027-01-04T08:20:00-06:00", "origen": "dispositivo", "sentido": 0}],
                     "minutos_programados": 480, "minutos_salida_anticipada": 0, "alertas_legales": []}],
           "totales": {"minutos_programados": 480, "minutos_laborados": 460, "minutos_no_laborados": 20,
                       "minutos_extra_dobles": 0, "minutos_extra_triples": 0, "faltas": 0, "retardos": 1}}
    emp["incidencias"] = incidencias_from_days(emp["dias"], CONCEPTS)
    emp["resumen_incidencias"] = summarize_incidencias(emp["incidencias"])
    return {"esquema": "adms.prenomina.v1",
            "periodo": {"id": str(uuid.uuid4()), "nombre": "Semana", "tipo": "semanal", "fecha_inicio": "2027-01-04",
                        "fecha_fin": "2027-01-10", "version": 2, "dia_inicio_semana": 1},
            "reglas": {}, "limites_legales": [], "conceptos": CONCEPTS, "empleados": [emp]}


def test_canonical_json_is_deterministic_and_event_bodies_reference_document():
    p = _payload()
    a = canonical_json(p)
    b = canonical_json(json.loads(a))
    assert a == b and " " not in a.split('"nombre"')[0]
    h = sha256_hex(a)
    bodies = event_bodies(p, h, previous_version=1)
    assert bodies[EVENT_TIEMPOS]["documento_sha256"] == h
    assert bodies[EVENT_TIEMPOS]["reemplaza_version"] == 1
    assert "dias" in bodies[EVENT_TIEMPOS]["empleados"][0] and "incidencias" not in bodies[EVENT_TIEMPOS]["empleados"][0]
    assert "incidencias" in bodies[EVENT_INCIDENCIAS]["empleados"][0] and "dias" not in bodies[EVENT_INCIDENCIAS]["empleados"][0]


def test_webhook_signature_matches_receiver_side_check():
    secret, ts, body = "s3cr3t-s3cr3t-s3cr3t", "1798000000", '{"a":1}'
    expected = hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()
    assert sign(secret, ts, body) == expected


def test_acuse_pdf_is_generated_from_snapshot():
    p = _payload()
    doc = canonical_json(p)
    snap = PayrollPeriodSnapshot(id=uuid.uuid4(), period_id=uuid.uuid4(), version=2, payload=doc, payload_hash=sha256_hex(doc))
    pdf = build_acuses_pdf(snap, None, {}, "Empresa Demo")
    assert pdf[:5] == b"%PDF-" and len(pdf) > 2000
    assert folio_for(date(2027, 1, 4), 2, "1001") == "A270104-V2-1001"
    d1 = sha256_hex(canonical_json(employee_document(p, snap.payload_hash, p["empleados"][0])))
    d2 = sha256_hex(canonical_json(employee_document(json.loads(doc), snap.payload_hash, json.loads(doc)["empleados"][0])))
    assert d1 == d2
