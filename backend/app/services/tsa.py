"""
Cliente mínimo de sellado de tiempo RFC 3161 (Time-Stamp Protocol).

Solo se envía a la autoridad de sellado (TSA) el SHA-256 de la declaración del sello: ningún dato
personal ni de checadas sale del servidor. El token devuelto (DER) se guarda íntegro para que un
tercero lo verifique con herramientas estándar, por ejemplo:

    openssl ts -verify -digest <digest_hex> -in sello.tsr -CAfile cacert.pem -untrusted tsa.crt
"""
from __future__ import annotations

import secrets
from datetime import timezone
from typing import Dict, List

import httpx
from asn1crypto import algos, cms, core, tsp


class TSAError(Exception):
    pass


def build_request(digest_hex: str, nonce: int) -> bytes:
    req = tsp.TimeStampReq({
        "version": 1,
        "message_imprint": tsp.MessageImprint({
            "hash_algorithm": algos.DigestAlgorithm({"algorithm": "sha256"}),
            "hashed_message": bytes.fromhex(digest_hex),
        }),
        "nonce": core.Integer(nonce),
        "cert_req": True,
    })
    return req.dump()


def parse_token(token_der: bytes) -> Dict:
    """Extrae los datos del TSTInfo de un token (ContentInfo SignedData)."""
    try:
        ci = cms.ContentInfo.load(token_der)
        tst = ci["content"]["encap_content_info"]["content"].parsed
        mi = tst["message_imprint"]
        algo = mi["hash_algorithm"]["algorithm"].native
        gen_time = tst["gen_time"].native
        if gen_time.tzinfo is None:
            gen_time = gen_time.replace(tzinfo=timezone.utc)
        return {
            "imprint_hex": mi["hashed_message"].native.hex(),
            "hash_algorithm": algo,
            "gen_time": gen_time,
            "serial": str(tst["serial_number"].native),
            "nonce": tst["nonce"].native if tst["nonce"].native is not None else None,
            "policy": tst["policy"].native,
        }
    except Exception as exc:  # asn1crypto lanza varios tipos
        raise TSAError(f"token inválido: {exc}") from exc


def parse_response(resp_der: bytes, digest_hex: str, nonce: int) -> Dict:
    try:
        resp = tsp.TimeStampResp.load(resp_der)
        status = resp["status"]["status"].native
    except Exception as exc:
        raise TSAError(f"respuesta no es RFC 3161: {exc}") from exc
    if status not in ("granted", "granted_with_mods"):
        detail = resp["status"]["status_string"].native if resp["status"]["status_string"] else None
        raise TSAError(f"TSA rechazó la solicitud: {status} {detail or ''}".strip())
    token = resp["time_stamp_token"]
    token_der = token.dump()
    info = parse_token(token_der)
    if info["hash_algorithm"] != "sha256" or info["imprint_hex"] != digest_hex:
        raise TSAError("el sello no corresponde al digest enviado")
    if info["nonce"] is not None and info["nonce"] != nonce:
        raise TSAError("nonce no coincide (posible respuesta reutilizada)")
    info["token_der"] = token_der
    return info


def request_timestamp(digest_hex: str, urls: List[str], timeout: float = 20.0) -> Dict:
    """Pide un sello a la primera TSA que responda correctamente. Devuelve datos + token DER + URL."""
    errors = []
    for url in urls:
        nonce = secrets.randbits(63)
        try:
            r = httpx.post(
                url,
                content=build_request(digest_hex, nonce),
                headers={"Content-Type": "application/timestamp-query", "Accept": "application/timestamp-reply"},
                timeout=timeout,
            )
            r.raise_for_status()
            info = parse_response(r.content, digest_hex, nonce)
            info["tsa_url"] = url
            return info
        except (httpx.HTTPError, TSAError) as exc:
            errors.append(f"{url}: {exc}")
    raise TSAError(" | ".join(errors) or "sin TSA configurada")
