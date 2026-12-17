"""
Genera PDFs de EJEMPLO (datos inventados) para revisión legal:
  - acuses semanales de 5 trabajadores: puntual, con faltas, con retardos, con permisos y con incapacidad;
  - aviso de privacidad y formato de consentimiento.

Usa el cálculo real del sistema (mismo código que producción) sobre una base DESECHABLE. Nunca correr contra
la base de operación: se niega si DATABASE_URL apunta a adms_db.

    docker compose exec -e DATABASE_URL=…/adms_demo -e DATABASE_URL_SYNC=…/adms_demo backend \
        python scripts/ejemplo_acuses.py /tmp/ejemplos
"""
import asyncio
import os
import sys
import uuid
from datetime import date, datetime, time, timedelta

if os.environ.get("DATABASE_URL", "").rstrip("/").split("/")[-1] == "adms_db":
    sys.exit("Este script crea datos inventados: úsalo solo con una base desechable (no adms_db).")

from sqlalchemy import select  # noqa: E402

from app.core.database import AsyncWorkerSessionLocal  # noqa: E402
from app.core.hoy import MX  # noqa: E402
from app.models.attendance import AttendanceLog  # noqa: E402
from app.models.device import Device  # noqa: E402
from app.models.incident import EmployeeIncident  # noqa: E402
from app.models.payroll_period import PayrollPeriod  # noqa: E402
from app.models.shift import Shift, UserShift  # noqa: E402
from app.models.shift_day_schedule import ShiftDaySchedule  # noqa: E402
from app.models.user import BiometricUser  # noqa: E402
from app.services import privacy  # noqa: E402
from app.services.acknowledgments import build_acuses_pdf, create_acknowledgments  # noqa: E402
from app.services.app_settings import set_setting  # noqa: E402
from app.workers.tasks.summary_calculator import calculate_daily_summary_async  # noqa: E402

LUNES = date(2026, 11, 30)
EMPRESA = {
    "empresa_nombre": "INDUSTRIAS EJEMPLO, S.A. DE C.V.",
    "empresa_rfc": "IEJ010101AB1",
    "empresa_registro_patronal": "Y1234567890",
    "centro_trabajo": "Planta Ejemplo",
    "centro_domicilio": "Av. Ficticia 123, Col. Industrial, C.P. 00000, Ciudad de México",
    "privacidad_responsable": "el Departamento de Recursos Humanos",
    "privacidad_correo": "datospersonales@ejemplo.mx",
    "privacidad_telefono": "55 0000 0000",
}
# (pin, nombres, paterno, materno, curp, puesto)
TRABAJADORES = [
    ("901", "ANA", "PUNTUAL", "GARCÍA", "PUGA900101MDFNRN01", "Operaria de línea"),
    ("902", "BRUNO", "FALTAS", "LÓPEZ", "FALB880202HDFLPR02", "Almacenista"),
    ("903", "CARLA", "RETARDOS", "MARTÍNEZ", "REMC920303MDFTRR03", "Empacadora"),
    ("904", "DIEGO", "PERMISOS", "HERNÁNDEZ", "PEHD850404HDFRRG04", "Montacarguista"),
    ("905", "ELENA", "INCAPACIDAD", "RAMÍREZ", "INRE950505MDFNMR05", "Supervisora de calidad"),
]


def dia(n: int) -> date:
    return LUNES + timedelta(days=n)


def jornada(d: date, entrada="07:52", desc_sal="11:00", desc_reg="11:14", com_sal="14:01", com_reg="14:58", salida="17:03"):
    return [(d, h) for h in (entrada, desc_sal, desc_reg, com_sal, com_reg, salida) if h]


async def main(out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    async with AsyncWorkerSessionLocal() as db:
        if (await db.execute(select(BiometricUser).where(BiometricUser.pin == "901"))).scalars().first():
            sys.exit("La base ya tiene los datos de ejemplo; crea una base nueva.")
        for k, v in EMPRESA.items():
            await set_setting(db, k, v, "ejemplo")
        dev = Device(id=uuid.uuid4(), sn="EJEMPLO0000001", alias="Reloj Planta (ejemplo)", authorization_status="authorized")
        shift = Shift(id=uuid.uuid4(), nombre="Matutino L-V 08:00-17:00", hora_entrada=time(8), hora_salida=time(17),
                      tolerancia_minutos=10, retardo_mayor_minutos=30, dias_laborales=[1, 2, 3, 4, 5], is_active=True)
        db.add_all([dev, shift])
        await db.flush()
        for dow in range(1, 6):
            db.add(ShiftDaySchedule(id=uuid.uuid4(), shift_id=shift.id, dia_semana=dow, hora_entrada=time(8), hora_salida=time(17),
                                    hora_inicio_comida=time(14), hora_fin_comida=time(15), minutos_comida=60, comida_descontable=True,
                                    hora_inicio_descanso=time(11), hora_fin_descanso=time(11, 15), minutos_descanso=15,
                                    descanso_descontable=False))
        users = {}
        for pin, n, ap, am, curp, puesto in TRABAJADORES:
            u = BiometricUser(id=uuid.uuid4(), device_id=dev.id, pin=pin, name=f"{n} {ap} {am}", nombre_reloj=f"{n} {ap} {am}",
                              nombres=n, apellido_paterno=ap, apellido_materno=am, curp=curp, puesto=puesto,
                              numero_trabajador=f"E-{pin}", fecha_alta=date(2024, 1, 15), is_active=True,
                              rfc=curp[:10] + "AB1", nss_imss=f"1234567890{pin[-1]}")
            db.add(u)
            users[pin] = u
        await db.flush()
        for u in users.values():
            db.add(UserShift(id=uuid.uuid4(), biometric_user_id=u.id, shift_id=shift.id, start_date=date(2024, 1, 15)))

        punches = []
        # 901 Ana: puntual toda la semana, respeta comida y descanso.
        for i in range(5):
            punches += [("901", *p) for p in jornada(dia(i))]
        # 902 Bruno: falta martes y jueves (sin ninguna checada).
        for i in (0, 2, 4):
            punches += [("902", *p) for p in jornada(dia(i), entrada="07:55", salida="17:01")]
        # 903 Carla: lun 08:07 (dentro de tolerancia), mar 08:25 y mié 08:11 (se descuenta completo),
        #            jue regresa de comer 15:20 (20 min de exceso), vie sale 16:30 (30 min antes).
        punches += [("903", *p) for p in jornada(dia(0), entrada="08:07")]
        punches += [("903", *p) for p in jornada(dia(1), entrada="08:25")]
        punches += [("903", *p) for p in jornada(dia(2), entrada="08:11")]
        punches += [("903", *p) for p in jornada(dia(3), com_sal="14:00", com_reg="15:20")]
        punches += [("903", *p) for p in jornada(dia(4), salida="16:30")]
        # 904 Diego: mar permiso CON goce, mié permiso SIN goce (sin checadas esos días).
        for i in (0, 3, 4):
            punches += [("904", *p) for p in jornada(dia(i), entrada="07:58", salida="17:00")]
        # 905 Elena: incapacidad IMSS martes a jueves.
        for i in (0, 4):
            punches += [("905", *p) for p in jornada(dia(i), entrada="07:50", salida="17:05")]

        for pin, d, hhmm in punches:
            hh, mm = map(int, hhmm.split(":"))
            pt = datetime.combine(d, time(hh, mm, 12), tzinfo=MX)
            db.add(AttendanceLog(id=uuid.uuid4(), device_id=dev.id, pin=pin, punch_time=pt, status=0, verify_mode=1,
                                 raw_line=f"{pin}\t{pt:%Y-%m-%d %H:%M:%S}\t0\t1\t0\t0"))

        def inc(pin, tipo, ini, fin, goce, motivo, **kw):
            n = (fin - ini).days + 1
            db.add(EmployeeIncident(id=uuid.uuid4(), biometric_user_id=users[pin].id, employee_pin=pin, tipo_incidencia=tipo,
                                    fecha_inicio=ini, fecha_fin=fin, dias_duracion=n, dias_laborales=n, dias_naturales=n,
                                    con_goce_sueldo=goce, motivo=motivo, registrado_por="RRHH (ejemplo)",
                                    aprobado_por="RRHH (ejemplo)", **kw))
        inc("904", "permiso_con_goce", dia(1), dia(1), True, "Trámite personal autorizado por RRHH")
        inc("904", "permiso_sin_goce", dia(2), dia(2), False, "Asunto familiar a solicitud del trabajador")
        inc("905", "incapacidad_enfermedad_general", dia(1), dia(3), False, "Incapacidad por enfermedad general",
            numero_incapacidad_imss="AB123456", ramo_seguro="enfermedad_general", control_incapacidad="inicial",
            porcentaje_subsidio=60)
        for pin in users:
            await privacy.registrar(db, pin=pin, tipo="otorgado", biometrico_reloj=True, huella_documentos=True,
                                    fecha_firma=date(2026, 11, 20), observaciones="Ejemplo", actor="ejemplo",
                                    company=EMPRESA, hoy=date(2026, 12, 17))
        await db.commit()

    for i in range(7):
        await calculate_daily_summary_async(dia(i))

    async with AsyncWorkerSessionLocal() as db:
        from app.services.payroll_workflow import _congelar

        period = PayrollPeriod(id=uuid.uuid4(), nombre=f"Semana {dia(0)} al {dia(6)}", tipo="semanal",
                               fecha_inicio=dia(0), fecha_fin=dia(6), status="publicado", version=0,
                               publicado_por="RRHH (ejemplo)", publicado_at=datetime(2026, 12, 7, 10, 0, tzinfo=MX),
                               reclamaciones_hasta=datetime(2026, 12, 9, 0, 0, tzinfo=MX),
                               cierre_programado=datetime(2026, 12, 9, 9, 0, tzinfo=MX))
        db.add(period)
        await db.flush()
        snapshot, payload = await _congelar(db, period, "RRHH (ejemplo)", "publicado")
        await create_acknowledgments(db, period, snapshot, payload)
        await db.commit()
        from app.services.acknowledgments import acks_for
        acks = await acks_for(db, period.id, snapshot.version)
        extras = {x[0]: {"puesto": x[5], "curp": x[4]} for x in TRABAJADORES}
        pdf = build_acuses_pdf(snapshot, None, acks, EMPRESA, extras)
        open(os.path.join(out_dir, "ejemplo_acuses_semanales.pdf"), "wb").write(pdf)
        workers = (await db.execute(select(BiometricUser).where(BiometricUser.pin == "901"))).scalars().all()
        open(os.path.join(out_dir, "ejemplo_aviso_y_consentimiento.pdf"), "wb").write(privacy.build_pdf(EMPRESA, workers))
        for e in payload["empleados"]:
            t = e.get("totales") or {}
            print(e["pin"], e.get("nombre"), {k: t[k] for k in list(t)[:10]})


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/ejemplos"))
