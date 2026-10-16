from dataclasses import dataclass, field
from typing import Dict, Optional
from urllib.parse import parse_qs


@dataclass
class CommandConfirmation:
    cmd_id: int
    return_code: int
    cmd_name: str
    is_success: bool
    raw_payload: str
    extra_params: Dict[str, str] = field(default_factory=dict)


def format_command(cmd_id: int, cmd_text: str) -> str:
    """Formatea la directiva C:<ID>:<CMD> requerida por el protocolo PUSH."""
    return f"C:{cmd_id}:{cmd_text}\n"


def build_info_command(cmd_id: int) -> str:
    """C:<ID>:INFO - Solicita auditoría exhaustiva de hardware y contadores al terminal."""
    return format_command(cmd_id, "INFO")


def build_reboot_command(cmd_id: int) -> str:
    """C:<ID>:REBOOT - Reinicia la terminal biométrica."""
    return format_command(cmd_id, "REBOOT")


def build_check_command(cmd_id: int) -> str:
    """C:<ID>:CHECK - Solicita al terminal sincronizar configuraciones."""
    return format_command(cmd_id, "CHECK")


def build_clear_log_command(cmd_id: int) -> str:
    """C:<ID>:CLEAR LOG - Limpia las marcas de asistencia ya confirmadas en el terminal."""
    return format_command(cmd_id, "CLEAR LOG")


def build_user_update_command(
    cmd_id: int,
    pin: str,
    name: str,
    priv: int = 0,
    passwd: str = "",
    card: str = "",
    grp: int = 1,
    tz_mask: str = "0001000000000000",
) -> str:
    """
    C:<ID>:DATA UPDATE USERINFO PIN=...
    Alta o actualización remota de usuario en el reloj checador.
    """
    text = (
        f"DATA UPDATE USERINFO PIN={pin}\tName={name}\tPri={priv}\tPasswd={passwd}\t"
        f"Card={card}\tGrp={grp}\tTZ={tz_mask}"
    )
    return format_command(cmd_id, text)


def build_enroll_fp_command(
    cmd_id: int,
    pin: str,
    fid: int = 8,
    retry: int = 3,
    overwrite: int = 1,
) -> str:
    """
    C:<ID>:ENROLL_FP PIN=...
    Inicia sesión de enrolamiento remoto de huella en la terminal física (3 puestas en sensor).
    """
    text = f"ENROLL_FP PIN={pin}\tFID={fid}\tRETRY={retry}\tOVERWRITE={overwrite}"
    return format_command(cmd_id, text)


def build_query_user_command(cmd_id: int, pin: str) -> str:
    """C:<ID>:DATA QUERY USERINFO PIN=... - Solicita que el reloj suba el usuario por OPERLOG."""
    text = f"DATA QUERY USERINFO PIN={pin}"
    return format_command(cmd_id, text)


def build_delete_user_command(cmd_id: int, pin: str) -> str:
    """C:<ID>:DATA DELETE USERINFO PIN=... - Elimina el usuario y sus huellas en el reloj."""
    text = f"DATA DELETE USERINFO PIN={pin}"
    return format_command(cmd_id, text)


def build_update_fp_command(
    cmd_id: int,
    pin: str,
    fid: int,
    size: int,
    valid: int,
    template_base64: str,
) -> str:
    """
    C:<ID>:DATA UPDATE FINGERTMP PIN=...
    Restaura o inyecta una plantilla biométrica en el dispositivo.
    """
    text = f"DATA UPDATE FINGERTMP PIN={pin}\tFID={fid}\tSize={size}\tValid={valid}\tTMP={template_base64}"
    return format_command(cmd_id, text)


def parse_devicecmd_response(body: str) -> Optional[CommandConfirmation]:
    """
    Parsea la confirmación enviada por el reloj en POST /iclock/devicecmd.
    Formato típico:
    ID=108&Return=0&CMD=DATA
    O con metadatos multilínea (respuesta a INFO):
    ID=100&Return=0&CMD=INFO
    ~DeviceName=SilkFP-100TA
    MAC=00:17:61:10:03:3a
    TransactionCount=2979
    FPCount=283
    UserCount=64
    FWVersion=Ver 8.0.1.2-20160414
    PushVersion=Ver 2.0.18-20151224
    """
    if not body:
        return None

    lines = body.strip().splitlines()
    first_line = lines[0].strip()

    # Parsear query string de la primera línea: ID=...&Return=...&CMD=...
    parsed_qs = parse_qs(first_line)
    
    cmd_id_str = parsed_qs.get("ID", [None])[0]
    return_code_str = parsed_qs.get("Return", [None])[0]
    cmd_name = parsed_qs.get("CMD", [""])[0]

    # Soporte por si viene separado por & o \t o directivas
    if not cmd_id_str or not return_code_str:
        # Fallback manual por tokens
        tokens = {}
        for part in first_line.replace("\t", "&").split("&"):
            if "=" in part:
                k, v = part.split("=", 1)
                tokens[k.strip()] = v.strip()
        cmd_id_str = cmd_id_str or tokens.get("ID")
        return_code_str = return_code_str or tokens.get("Return")
        cmd_name = cmd_name or tokens.get("CMD", "")

    if cmd_id_str is None or return_code_str is None:
        return None

    try:
        cmd_id = int(cmd_id_str)
        return_code = int(return_code_str)
    except ValueError:
        return None

    extra_params: Dict[str, str] = {}
    if len(lines) > 1:
        for extra_line in lines[1:]:
            extra_line = extra_line.strip()
            if "=" in extra_line:
                k, v = extra_line.split("=", 1)
                extra_params[k.strip()] = v.strip()

    return CommandConfirmation(
        cmd_id=cmd_id,
        return_code=return_code,
        cmd_name=cmd_name,
        is_success=(return_code == 0),
        raw_payload=body,
        extra_params=extra_params,
    )
