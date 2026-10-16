from app.api.adms.command_builder import (
    build_info_command,
    build_reboot_command,
    build_check_command,
    build_clear_log_command,
    build_user_update_command,
    build_enroll_fp_command,
    build_query_user_command,
    build_delete_user_command,
    build_update_fp_command,
    parse_devicecmd_response,
)


def test_build_standard_commands():
    """Valida los formatos C:<ID>:<CMD> para comandos del sistema."""
    assert build_info_command(100) == "C:100:INFO\n"
    assert build_reboot_command(103) == "C:103:REBOOT\n"
    assert build_check_command(115) == "C:115:CHECK\n"
    assert build_clear_log_command(118) == "C:118:CLEAR LOG\n"


def test_build_user_and_fp_commands():
    """Valida la generación de comandos para gestión de personal y enrolamiento biométrico."""
    user_cmd = build_user_update_command(
        cmd_id=108,
        pin="268",
        name="Alma Natalia Arredondo Villegas",
        priv=0,
    )
    assert user_cmd.startswith("C:108:DATA UPDATE USERINFO PIN=268\tName=Alma Natalia Arredondo Villegas")

    enroll_cmd = build_enroll_fp_command(cmd_id=109, pin="268", fid=8, retry=3, overwrite=1)
    assert enroll_cmd == "C:109:ENROLL_FP PIN=268\tFID=8\tRETRY=3\tOVERWRITE=1\n"

    query_cmd = build_query_user_command(110, "268")
    assert query_cmd == "C:110:DATA QUERY USERINFO PIN=268\n"

    del_cmd = build_delete_user_command(112, "11")
    assert del_cmd == "C:112:DATA DELETE USERINFO PIN=11\n"

    fp_cmd = build_update_fp_command(121, "268", 8, 1128, 1, "BASE64_TEMPLATE")
    assert fp_cmd == "C:121:DATA UPDATE FINGERTMP PIN=268\tFID=8\tSize=1128\tValid=1\tTMP=BASE64_TEMPLATE\n"


def test_parse_devicecmd_simple_ack():
    """Valida el parseo de confirmaciones estándar ID=<ID>&Return=0&CMD=DATA."""
    raw = "ID=108&Return=0&CMD=DATA"
    conf = parse_devicecmd_response(raw)
    assert conf is not None
    assert conf.cmd_id == 108
    assert conf.return_code == 0
    assert conf.cmd_name == "DATA"
    assert conf.is_success is True


def test_parse_devicecmd_info_with_metadata():
    """Valida el parseo de la respuesta a INFO con metadatos de hardware."""
    raw = (
        "ID=100&Return=0&CMD=INFO\n"
        "~DeviceName=SilkFP-100TA\n"
        "MAC=00:17:61:10:03:3a\n"
        "TransactionCount=2979\n"
        "FPCount=283\n"
        "UserCount=64\n"
        "FWVersion=Ver 8.0.1.2-20160414\n"
        "PushVersion=Ver 2.0.18-20151224\n"
    )
    conf = parse_devicecmd_response(raw)
    assert conf is not None
    assert conf.cmd_id == 100
    assert conf.return_code == 0
    assert conf.is_success is True
    assert conf.extra_params["~DeviceName"] == "SilkFP-100TA"
    assert conf.extra_params["MAC"] == "00:17:61:10:03:3a"
    assert conf.extra_params["TransactionCount"] == "2979"
    assert conf.extra_params["FPCount"] == "283"
    assert conf.extra_params["UserCount"] == "64"


def test_parse_devicecmd_error():
    """Valida la detección de fallos de comando (Return < 0)."""
    raw = "ID=105&Return=-1&CMD=ENROLL_FP"
    conf = parse_devicecmd_response(raw)
    assert conf is not None
    assert conf.cmd_id == 105
    assert conf.return_code == -1
    assert conf.is_success is False
