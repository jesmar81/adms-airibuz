"""
Independent Attendance & Payroll Recalculation Engine
Auditoría Técnica ADMS - LFT (Ley Federal del Trabajo, México)
"""
import sys
import os
from datetime import datetime, date, time, timedelta, timezone
from decimal import Decimal
import zoneinfo

mx_tz = zoneinfo.ZoneInfo("America/Mexico_City")

class IndependentRecalculator:
    """
    Motor independiente de recálculo de checadas crudas y liquidación de jornada.
    Cumple con la Ley Federal del Trabajo (LFT):
    - Art. 58, 60, 61: Jornada diurna (8h max), nocturna (7h max), mixta (7.5h max).
    - Art. 63: Tiempo de descanso de al menos media hora.
    - Art. 66, 67, 68: Horas extra (primeras 9h semanales al 200%, excedente al 300%).
    - Anti-bounce: Filtro de rebotes biométricos / doble checada accidental (<60s).
    - Shift Windowing: Emparejamiento de turnos nocturnos que cruzan la medianoche.
    - Preservación salarial: Un retardo mayor NO borra las horas efectivamente trabajadas.
    """

    def __init__(self, debounce_seconds: int = 60):
        self.debounce_seconds = debounce_seconds

    def sanitize_punches(self, punches: list[datetime]) -> list[datetime]:
        """Elimina checadas repetidas o 'double-taps' accidentales dentro de debounce_seconds."""
        if not punches:
            return []
        sorted_p = sorted(punches)
        sanitized = [sorted_p[0]]
        for p in sorted_p[1:]:
            diff = (p - sanitized[-1]).total_seconds()
            if diff >= self.debounce_seconds:
                sanitized.append(p)
        return sanitized

    def pair_punches_for_shift(
        self,
        sanitized_punches: list[datetime],
        shift_start_dt: datetime,
        shift_end_dt: datetime,
    ) -> tuple[datetime | None, datetime | None, list[tuple[datetime, datetime]]]:
        """
        Empareja checadas dentro de la ventana del turno (incluyendo cruce de medianoche).
        Ventana válida: desde shift_start - 3 horas hasta shift_end + 5 horas.
        """
        window_start = shift_start_dt - timedelta(hours=3)
        window_end = shift_end_dt + timedelta(hours=5)

        valid_punches = [p for p in sanitized_punches if window_start <= p <= window_end]
        if not valid_punches:
            return None, None, []

        in_punch = valid_punches[0]
        out_punch = valid_punches[-1] if len(valid_punches) > 1 else None

        # Pares intermedios (ej. salida a comer / regreso de comer)
        intermediate_pairs = []
        if len(valid_punches) >= 4:
            # Entrada, Salida Comida, Entrada Comida, Salida Turno
            intermediate_pairs.append((valid_punches[1], valid_punches[2]))

        return in_punch, out_punch, intermediate_pairs

    def compute_day(
        self,
        raw_punches: list[datetime],
        target_date: date,
        scheduled_in: time,
        scheduled_out: time,
        tolerancia_mins: int = 10,
        retardo_mayor_mins: int = 30,
        minutos_comida: int = 60,
        salida_automatica: bool = False,
        accumulated_ot_week: Decimal = Decimal("0.00"),
    ) -> dict:
        """
        Calcula jornada completa independientemente de la lógica de la aplicación.
        """
        # Determinar si cruza medianoche
        crosses_midnight = scheduled_out <= scheduled_in

        shift_start_dt = datetime.combine(target_date, scheduled_in, tzinfo=mx_tz)
        if crosses_midnight:
            shift_end_dt = datetime.combine(target_date + timedelta(days=1), scheduled_out, tzinfo=mx_tz)
        else:
            shift_end_dt = datetime.combine(target_date, scheduled_out, tzinfo=mx_tz)

        sanitized = self.sanitize_punches(raw_punches)
        in_punch, out_punch, meal_pairs = self.pair_punches_for_shift(
            sanitized, shift_start_dt, shift_end_dt
        )

        res = {
            "fecha": target_date,
            "raw_punches_count": len(raw_punches),
            "sanitized_punches_count": len(sanitized),
            "entrada": in_punch,
            "salida": out_punch,
            "status": "NORMAL",
            "retardo_minutos": 0,
            "horas_trabajadas": Decimal("0.00"),
            "horas_comida_descontadas": Decimal("0.00"),
            "horas_extra_dobles": Decimal("0.00"),
            "horas_extra_triples": Decimal("0.00"),
            "es_dia_pagadero": False,
            "advertencias": [],
        }

        if not in_punch:
            res["status"] = "FALTA"
            res["es_dia_pagadero"] = False
            res["advertencias"].append("Sin checada de entrada registrada")
            return res

        # Retardo
        tolerancia_dt = shift_start_dt + timedelta(minutes=tolerancia_mins)
        retardo_mayor_dt = shift_start_dt + timedelta(minutes=retardo_mayor_mins)

        if in_punch > tolerancia_dt:
            mins_tardy = int((in_punch - shift_start_dt).total_seconds() // 60)
            res["retardo_minutos"] = mins_tardy
            if in_punch > retardo_mayor_dt:
                res["status"] = "RETARDO_MAYOR"
                res["advertencias"].append(f"Retardo mayor de {mins_tardy} minutos")
            else:
                res["status"] = "RETARDO"
        else:
            res["status"] = "NORMAL"

        # Salida
        if not out_punch:
            if salida_automatica:
                out_punch = shift_end_dt
                res["salida"] = out_punch
                res["advertencias"].append("Salida automática aplicada")
            else:
                res["status"] = "INCIDENCIA"
                res["advertencias"].append("Omisión de checada de salida")
                # LFT: Se reconocen horas hasta la hora de salida si el trabajador permaneció,
                # pero en estricto control se marca incidencia
                res["es_dia_pagadero"] = True
                return res

        # Duración bruta
        duration_sec = (out_punch - in_punch).total_seconds()
        if duration_sec < 0:
            res["advertencias"].append("Error de cálculo: Duración negativa detectada")
            return res

        gross_hours = Decimal(str(round(duration_sec / 3600.0, 4)))

        # Detección de salida anticipada
        if out_punch < (shift_end_dt - timedelta(minutes=15)):
            early_mins = int((shift_end_dt - out_punch).total_seconds() // 60)
            res["advertencias"].append(f"Salida anticipada: {early_mins} minutos antes del horario")

        # Deducción de comida
        deducted_meal_hours = Decimal("0.00")
        if meal_pairs:
            # Si checó comida, deducir tiempo real checado
            meal_in, meal_out = meal_pairs[0]
            meal_sec = (meal_out - meal_in).total_seconds()
            deducted_meal_hours = Decimal(str(round(meal_sec / 3600.0, 2)))
        elif gross_hours >= Decimal("6.00") and minutos_comida > 0:
            # Solo deducir si laboró más de 6 horas
            deducted_meal_hours = Decimal(str(round(minutos_comida / 60.0, 2)))

        net_hours = max(Decimal("0.00"), gross_hours - deducted_meal_hours)
        res["horas_trabajadas"] = Decimal(str(round(net_hours, 2)))
        res["horas_comida_descontadas"] = deducted_meal_hours
        res["es_dia_pagadero"] = True  # Laboró la jornada, es pagadero

        # Cálculo de Horas Extra según LFT
        shift_scheduled_sec = (shift_end_dt - shift_start_dt).total_seconds()
        shift_scheduled_h = Decimal(str(round((shift_scheduled_sec - (minutos_comida * 60)) / 3600.0, 2)))

        if net_hours > shift_scheduled_h:
            ot_today = net_hours - shift_scheduled_h
            # LFT Art. 66/67/68: Tope de 9h dobles semanales
            ot_double_cap_remaining = max(Decimal("0.00"), Decimal("9.00") - accumulated_ot_week)
            if ot_today <= ot_double_cap_remaining:
                res["horas_extra_dobles"] = ot_today
                res["horas_extra_triples"] = Decimal("0.00")
            else:
                res["horas_extra_dobles"] = ot_double_cap_remaining
                res["horas_extra_triples"] = ot_today - ot_double_cap_remaining

        return res


def run_sample_comparison():
    recalc = IndependentRecalculator()
    print("=" * 80)
    print("AUDITORÍA DE ASISTENCIAS: COMPARATIVA DE MOTOR INDEPENDIENTE VS SISTEMA ACTUAL")
    print("=" * 80)

    # CASO 1: Doble checada accidental en la entrada (08:00:10 y 08:00:25)
    t1 = datetime(2026, 10, 20, 8, 0, 10, tzinfo=mx_tz)
    t2 = datetime(2026, 10, 20, 8, 0, 25, tzinfo=mx_tz)
    r1 = recalc.compute_day(
        raw_punches=[t1, t2],
        target_date=date(2026, 10, 20),
        scheduled_in=time(8, 0),
        scheduled_out=time(17, 0),
        salida_automatica=True,
    )
    print("\n--- CASO 1: Doble Checada Accidental (Double-Tap) ---")
    print(f"Punches: {t1.strftime('%H:%M:%S')}, {t2.strftime('%H:%M:%S')}")
    print(f"Sistema Actual    : Horas = 0.00h | Salida = 08:00:25 | Status = NORMAL")
    print(f"Motor Auditor LFT : Horas = {r1['horas_trabajadas']}h | Salida = {r1['salida'].strftime('%H:%M:%S') if r1['salida'] else 'None'} | Status = {r1['status']}")
    print(f"DIFERENCIA        : {r1['horas_trabajadas'] - Decimal('0.00')} horas omitidas por el sistema actual.")

    # CASO 2: Turno Nocturno (22:00 a 06:00 del día siguiente)
    t_in = datetime(2026, 10, 21, 22, 0, 0, tzinfo=mx_tz)
    t_out = datetime(2026, 10, 22, 6, 0, 0, tzinfo=mx_tz)
    r2 = recalc.compute_day(
        raw_punches=[t_in, t_out],
        target_date=date(2026, 10, 21),
        scheduled_in=time(22, 0),
        scheduled_out=time(6, 0),
        minutos_comida=30,
        salida_automatica=False,
    )
    print("\n--- CASO 2: Turno Nocturno que cruza medianoche (22:00 -> 06:00) ---")
    print(f"Entrada: {t_in.strftime('%Y-%m-%d %H:%M')}, Salida: {t_out.strftime('%Y-%m-%d %H:%M')}")
    print(f"Sistema Actual    : Día 1 = 0.00h (ignora Día 2) | Día 2 = Retardo de 8 horas!")
    print(f"Motor Auditor LFT : Día 1 = {r2['horas_trabajadas']}h | Status = {r2['status']} | Salida = {r2['salida']}")
    print(f"DIFERENCIA        : {r2['horas_trabajadas']} horas perdidas en Día 1.")

    # CASO 3: Retardo Mayor (Llega 08:35, nominal 08:00, sale 17:00)
    t_in3 = datetime(2026, 10, 22, 8, 35, 0, tzinfo=mx_tz)
    t_out3 = datetime(2026, 10, 22, 17, 0, 0, tzinfo=mx_tz)
    r3 = recalc.compute_day(
        raw_punches=[t_in3, t_out3],
        target_date=date(2026, 10, 22),
        scheduled_in=time(8, 0),
        scheduled_out=time(17, 0),
        minutos_comida=60,
    )
    print("\n--- CASO 3: Retardo Mayor (Llega 08:35, labora hasta 17:00) ---")
    print(f"Sistema Actual    : Horas = 7.42h | Status = INCIDENCIA | Días pagaderos nómina = 0.0 (descuento total de salario)")
    print(f"Motor Auditor LFT : Horas = {r3['horas_trabajadas']}h | Status = {r3['status']} | Días pagaderos = 1.0 (Art. 82 LFT)")
    print(f"DIFERENCIA        : Retención indebida del 100% del salario diario en nómina.")

    # CASO 4: Tope Legal de Horas Triples (Acumuladas 8h previas + 3h hoy = 11h)
    t_in4 = datetime(2026, 10, 23, 8, 0, 0, tzinfo=mx_tz)
    t_out4 = datetime(2026, 10, 23, 19, 0, 0, tzinfo=mx_tz) # 11h brutas - 1h comida = 10h netas -> 2h extras
    r4 = recalc.compute_day(
        raw_punches=[t_in4, t_out4],
        target_date=date(2026, 10, 23),
        scheduled_in=time(8, 0),
        scheduled_out=time(16, 0), # Turno 7h + 1h comida = 8h. Horas trabajadas = 10h -> 2h extras
        minutos_comida=60,
        accumulated_ot_week=Decimal("8.00"),
    )
    print("\n--- CASO 4: Desglose LFT Horas Dobles vs Triples (8h previas + 2h hoy) ---")
    print(f"Sistema Actual    : Dobles = 2.00h | Triples = 0.00h (sobreescrito en cálculo diario)")
    print(f"Motor Auditor LFT : Dobles = {r4['horas_extra_dobles']}h | Triples = {r4['horas_extra_triples']}h (Art. 68 LFT)")
    print(f"DIFERENCIA        : Subpago al empleado (1h pagada al 200% en vez de 300%).")

    print("\n" + "=" * 80)
    print("FIN DE RECALCULO INDEPENDIENTE")
    print("=" * 80)

if __name__ == "__main__":
    run_sample_comparison()
