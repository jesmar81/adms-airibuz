"""
Verificación independiente de la bitácora de integridad del registro electrónico de jornada.

El verificador NO confía en las funciones de la base de datos: recalcula en Python cada
payload_hash y entry_hash, comprueba el encadenamiento, compara cada checada viva contra el texto
canónico que quedó en la bitácora al momento de su alta, detecta checadas sin bitácora y valida
los sellos de tiempo RFC 3161.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

GENESIS_PREV_HASH = "0" * 64
SEAL_STATEMENT_VERSION = "ADMS-SELLO-v1"


def sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def fmt_ts(dt: Optional[datetime]) -> Optional[str]:
    """Mismo formato que la BD: UTC con microsegundos, sufijo Z."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def compute_entry_hash(seq: int, entity_type: str, entity_id: Optional[str], action: str,
                       payload_hash: str, prev_hash: str, recorded_at: datetime) -> str:
    parts = [str(seq), entity_type, entity_id or "", action, payload_hash, prev_hash, fmt_ts(recorded_at)]
    return sha256_hex("|".join(parts))


@dataclass
class LedgerEntry:
    seq: int
    entity_type: str
    entity_id: Optional[str]
    action: str
    canonical: str
    payload_hash: str
    prev_hash: str
    entry_hash: str
    recorded_at: datetime
    actor: Optional[str] = None


@dataclass
class VerificationResult:
    ok: bool = True
    entries_checked: int = 0
    first_seq: Optional[int] = None
    last_seq: Optional[int] = None
    last_hash: Optional[str] = None
    errors: List[dict] = field(default_factory=list)

    def fail(self, codigo: str, mensaje: str, seq: Optional[int] = None) -> None:
        self.ok = False
        if len(self.errors) < 500:
            self.errors.append({"codigo": codigo, "mensaje": mensaje, "seq": seq})


def verify_chain(entries: Iterable[LedgerEntry], expected_prev_hash: str, expected_first_seq: int,
                 result: Optional[VerificationResult] = None) -> VerificationResult:
    """Verifica secuencia, hashes y encadenamiento de una lista ordenada por seq."""
    r = result or VerificationResult()
    prev = expected_prev_hash
    next_seq = expected_first_seq
    for e in entries:
        if r.first_seq is None:
            r.first_seq = e.seq
        if e.seq != next_seq:
            r.fail("SECUENCIA_ROTA", f"Se esperaba el evento {next_seq} y se encontró {e.seq} (eventos faltantes).", e.seq)
            next_seq = e.seq
        ph = sha256_hex(e.canonical)
        if ph != e.payload_hash:
            r.fail("CONTENIDO_ALTERADO", "El contenido del evento no corresponde a su hash.", e.seq)
        if e.prev_hash != prev:
            r.fail("CADENA_ROTA", "El hash anterior no coincide con el evento previo.", e.seq)
        eh = compute_entry_hash(e.seq, e.entity_type, e.entity_id, e.action, e.payload_hash, e.prev_hash, e.recorded_at)
        if eh != e.entry_hash:
            r.fail("HASH_EVENTO_INVALIDO", "El hash del evento no es válido.", e.seq)
        prev = e.entry_hash
        next_seq = e.seq + 1
        r.entries_checked += 1
        r.last_seq = e.seq
        r.last_hash = e.entry_hash
    return r


# ---------------------------------------------------------------- checadas
ATTENDANCE_FIELDS = ("id", "device_id", "pin", "punch_time", "status", "verify_mode", "workcode",
                     "raw_line", "is_manual", "manual_reason", "operator", "received_at")


def attendance_row_canonical_dict(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": str(row["id"]),
        "device_id": str(row["device_id"]) if row.get("device_id") else None,
        "pin": row["pin"],
        "punch_time": fmt_ts(row["punch_time"]),
        "status": row["status"],
        "verify_mode": row["verify_mode"],
        "workcode": row.get("workcode"),
        "raw_line": row["raw_line"],
        "is_manual": row["is_manual"],
        "manual_reason": row.get("manual_reason"),
        "operator": row.get("operator"),
        "received_at": fmt_ts(row["created_at"]),
    }


def compare_attendance(canonical: str, row: Dict[str, Any]) -> List[str]:
    """Campos de la checada viva que difieren del registro original en bitácora."""
    original = json.loads(canonical)
    actual = attendance_row_canonical_dict(row)
    return [k for k in ATTENDANCE_FIELDS if original.get(k) != actual.get(k)]


# ---------------------------------------------------------------- sellos
def build_seal_statement(sealed_date: date, from_seq: int, to_seq: int, head_hash: str) -> str:
    return "|".join([SEAL_STATEMENT_VERSION, sealed_date.isoformat(), str(from_seq), str(to_seq), head_hash])


# ---------------------------------------------------------------- verificación en BD
_ENTRY_COLS = "seq, entity_type, entity_id::text AS entity_id, action, canonical, payload_hash, prev_hash, entry_hash, recorded_at, actor"


async def verify_ledger(db: AsyncSession, batch_size: int = 5000, check_rows: bool = True) -> dict:
    """Verificación completa: cadena, checadas vivas vs. originales, checadas sin bitácora, cabeza y sellos."""
    r = VerificationResult()
    prev = GENESIS_PREV_HASH
    next_seq = 1
    last_seq = 0
    altered: List[dict] = []
    deleted: List[dict] = []

    while True:
        rows = (await db.execute(
            text(f"SELECT {_ENTRY_COLS} FROM integrity_ledger WHERE seq > :s ORDER BY seq LIMIT :n"),
            {"s": last_seq, "n": batch_size},
        )).mappings().all()
        if not rows:
            break
        entries = [LedgerEntry(**dict(x)) for x in rows]
        verify_chain(entries, prev, next_seq, r)
        prev = r.last_hash
        next_seq = r.last_seq + 1
        last_seq = r.last_seq

        if check_rows:
            att = {e.entity_id: e for e in entries if e.entity_type == "attendance_log" and e.entity_id}
            if att:
                live = (await db.execute(
                    text("SELECT * FROM attendance_logs WHERE id = ANY(CAST(:ids AS uuid[]))"),
                    {"ids": list(att.keys())},
                )).mappings().all()
                live_map = {str(x["id"]): dict(x) for x in live}
                for eid, e in att.items():
                    row = live_map.get(eid)
                    if row is None:
                        deleted.append({"seq": e.seq, "checada_id": eid})
                        r.fail("CHECADA_BORRADA", f"La checada {eid} registrada en bitácora ya no existe.", e.seq)
                        continue
                    diff = compare_attendance(e.canonical, row)
                    if diff:
                        altered.append({"seq": e.seq, "checada_id": eid, "campos": diff})
                        r.fail("CHECADA_ALTERADA", f"La checada {eid} fue modificada en: {', '.join(diff)}.", e.seq)

    head = (await db.execute(text("SELECT last_seq, last_hash FROM integrity_ledger_head WHERE id = 1"))).mappings().first()
    if head is not None and (head["last_seq"] != (r.last_seq or 0) or (r.last_hash and head["last_hash"] != r.last_hash)):
        r.fail("CABEZA_INCONSISTENTE", "La cabeza de la bitácora no coincide con el último evento.")

    sin_bitacora = []
    if check_rows:
        orphans = (await db.execute(text(
            "SELECT a.id::text AS id, a.pin, a.punch_time FROM attendance_logs a "
            "WHERE NOT EXISTS (SELECT 1 FROM integrity_ledger l WHERE l.entity_type = 'attendance_log' AND l.entity_id = a.id) "
            "LIMIT 200"
        ))).mappings().all()
        for o in orphans:
            sin_bitacora.append({"checada_id": o["id"], "pin": o["pin"], "punch_time": fmt_ts(o["punch_time"])})
            r.fail("CHECADA_SIN_BITACORA", f"La checada {o['id']} no tiene registro en la bitácora (insertada con triggers deshabilitados).")

    seals = await verify_seals(db)
    for s in seals["sellos"]:
        if not s["valido"]:
            r.fail("SELLO_INVALIDO", f"Sello {s['id']} ({s['fecha']}): {'; '.join(s['errores'])}", s["hasta_seq"])

    return {
        "integra": r.ok,
        "eventos_verificados": r.entries_checked,
        "ultimo_seq": r.last_seq,
        "ultimo_hash": r.last_hash,
        "checadas_alteradas": altered[:200],
        "checadas_borradas": deleted[:200],
        "checadas_sin_bitacora": sin_bitacora,
        "sellos": seals,
        "errores": r.errors,
        "verificado_en": fmt_ts(datetime.now(timezone.utc)),
    }


async def verify_seals(db: AsyncSession) -> dict:
    from app.services.tsa import parse_token, TSAError

    rows = (await db.execute(text(
        "SELECT s.id::text AS id, s.sealed_date, s.from_seq, s.to_seq, s.head_hash, s.statement, s.digest, s.status, "
        "s.tsa_token, s.tsa_gen_time, s.tsa_serial, s.tsa_url, l.entry_hash AS ledger_hash "
        "FROM integrity_seals s LEFT JOIN integrity_ledger l ON l.seq = s.to_seq ORDER BY s.to_seq"
    ))).mappings().all()
    out = []
    for s in rows:
        errs = []
        if s["ledger_hash"] is None:
            errs.append("el evento sellado no existe en la bitácora")
        elif s["ledger_hash"] != s["head_hash"]:
            errs.append("el hash sellado no coincide con la bitácora actual")
        expected_stmt = build_seal_statement(s["sealed_date"], s["from_seq"], s["to_seq"], s["head_hash"])
        if s["statement"] != expected_stmt:
            errs.append("la declaración del sello no corresponde a sus datos")
        if sha256_hex(s["statement"]) != s["digest"]:
            errs.append("el digest del sello no corresponde a la declaración")
        if s["status"] == "sellado":
            try:
                info = parse_token(bytes(s["tsa_token"]))
                if info["imprint_hex"] != s["digest"]:
                    errs.append("el sello de tiempo no ampara este digest")
            except (TSAError, TypeError, ValueError) as exc:
                errs.append(f"token TSA ilegible: {exc}")
        out.append({
            "id": s["id"], "fecha": s["sealed_date"].isoformat(), "desde_seq": s["from_seq"], "hasta_seq": s["to_seq"],
            "estatus": s["status"], "tsa": s["tsa_url"], "tsa_fecha": fmt_ts(s["tsa_gen_time"]), "tsa_serie": s["tsa_serial"],
            "declaracion": s["statement"], "digest": s["digest"], "hash_cabeza": s["head_hash"],
            "valido": not errs, "errores": errs,
        })
    return {
        "total": len(out),
        "sellados": sum(1 for x in out if x["estatus"] == "sellado"),
        "pendientes": sum(1 for x in out if x["estatus"] != "sellado"),
        "sellos": out,
    }
