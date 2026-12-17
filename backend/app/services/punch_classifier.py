"""
Clasificación de checadas del día: qué checada es la entrada, la salida y la salida/regreso de cada
pausa (comida y descansos).

Los relojes SilkFP-100TA mandan todas las checadas con el mismo tipo (0), así que el tipo se deduce
por la hora, con estas reglas (en este orden):

1. Un tipo DEFINIDO por una persona (checada manual o ajuste aprobado) siempre se respeta, igual que
   los tipos de pausa que mande el reloj (2/3 comida, 6/7 descanso).
2. La primera checada del día es la ENTRADA (no se puede salir a comer sin haber entrado): si hay dos
   checadas cercanas a la comida, la primera es la entrada y la segunda la salida a comer.
3. Las demás se asignan, en orden, al evento programado más cercano (salida/regreso de cada pausa
   y salida), eligiendo la combinación de menor diferencia total. Una salida y regreso de la misma
   pausa con menos de min_pausa() entre sí (un tercio de la pausa, de 3 a 15 min) no se aceptan como pausa.
4. No checar NINGUNA de las dos de una pausa no es falta (se asume la pausa programada). Checar
   solo una de las dos sí queda como faltante.
5. Una checada que no encaja en nada (p. ej. repetida) se ignora y se informa.

En modo EN VIVO (`ahora`), los eventos que todavía no llegan a su hora no cuentan como faltantes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import combinations
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Tipos de checada (columna status del registro).
ENTRADA, SALIDA = 0, 1
SALIDA_COMIDA, REGRESO_COMIDA = 2, 3
SALIDA_DESCANSO, REGRESO_DESCANSO = 6, 7
TIPOS_PAUSA = {"comida": (SALIDA_COMIDA, REGRESO_COMIDA), "descanso": (SALIDA_DESCANSO, REGRESO_DESCANSO)}

MIN_PAUSA_MINUTOS = 15    # tope del mínimo para aceptar una pausa (pausas de 45 min o más)
MIN_PAUSA_PISO = 3        # nunca menos de esto: dos checadas en <3 min son un doble toque, no una pausa


def min_pausa(programados: int) -> int:
    """Mínimo entre salida y regreso para aceptarlos como pausa: un tercio de lo programado, entre 3 y 15 min.
    Un descanso de 15 min acepta regresar a los 5; una comida de 60, a los 15."""
    return max(MIN_PAUSA_PISO, min(MIN_PAUSA_MINUTOS, programados // 3))
COSTO_IGNORAR = 120       # preferir asignar; ignorar solo si no encaja
COSTO_FALTA_SALIDA = 240
COSTO_PAUSA_INCOMPLETA = 30
MAX_CHECADAS = 10         # más que esto: se usa el orden simple (primera/última)


@dataclass
class PausaProgramada:
    nombre: str                 # "comida" | "descanso"
    inicio: datetime            # hora programada de salida
    fin: datetime               # hora programada de regreso
    minutos: int                # tiempo permitido


@dataclass
class Evento:
    clave: str                  # "comida:salida", "descanso:regreso", "salida"
    hora: datetime
    tipo: int
    pausa: Optional[int] = None  # índice de la pausa


@dataclass
class PausaReal:
    nombre: str
    minutos_permitidos: int
    salida: Optional[Any] = None    # checada
    regreso: Optional[Any] = None

    @property
    def minutos(self) -> Optional[int]:
        if self.salida is None or self.regreso is None:
            return None
        return _min(self.regreso.punch_time) - _min(self.salida.punch_time)

    @property
    def exceso(self) -> int:
        m = self.minutos
        return max(0, m - self.minutos_permitidos) if m is not None else 0


@dataclass
class Clasificacion:
    entrada: Optional[Any] = None
    salida: Optional[Any] = None
    pausas: List[PausaReal] = field(default_factory=list)
    ignoradas: List[Any] = field(default_factory=list)
    faltantes: List[str] = field(default_factory=list)   # "entrada", "comida:regreso", "salida", ...
    tipos: Dict[int, int] = field(default_factory=dict)  # id(checada) -> tipo deducido


def _min(dt: datetime) -> int:
    """Minutos de reloj absolutos (se ignoran los segundos, igual que en el retardo)."""
    return int(dt.replace(second=0, microsecond=0).timestamp() // 60)


def _tipo_definido(p) -> Optional[int]:
    st = getattr(p, "status", None)
    if getattr(p, "is_manual", False) and st in (ENTRADA, SALIDA, SALIDA_COMIDA, REGRESO_COMIDA, SALIDA_DESCANSO, REGRESO_DESCANSO):
        return st
    if st in (SALIDA_COMIDA, REGRESO_COMIDA, SALIDA_DESCANSO, REGRESO_DESCANSO):
        return st
    return None


def _eventos(pausas: Sequence[PausaProgramada], salida: datetime) -> List[Evento]:
    ev: List[Evento] = []
    for i, p in enumerate(sorted(pausas, key=lambda x: x.inicio)):
        t_out, t_in = TIPOS_PAUSA.get(p.nombre, (SALIDA_DESCANSO, REGRESO_DESCANSO))
        ev.append(Evento(f"{p.nombre}:salida", p.inicio, t_out, i))
        ev.append(Evento(f"{p.nombre}:regreso", p.fin, t_in, i))
    ev.append(Evento("salida", salida, SALIDA))
    return ev


def classify(punches: Sequence[Any], prog_entrada: datetime, prog_salida: datetime,
             pausas: Sequence[PausaProgramada], ahora: Optional[datetime] = None) -> Clasificacion:
    """Clasifica las checadas (ya sin rebotes, ordenadas) contra el horario programado del día."""
    pausas = sorted(pausas, key=lambda x: x.inicio)
    res = Clasificacion(pausas=[PausaReal(p.nombre, p.minutos) for p in pausas])
    ps = sorted(punches, key=lambda p: p.punch_time)
    if not ps:
        res.faltantes = ["entrada"] if (ahora is None or ahora >= prog_entrada) else []
        return res

    # Regla 2: la primera checada es la entrada (salvo que una persona haya definido otro tipo).
    resto = list(ps)
    if _tipo_definido(ps[0]) in (None, ENTRADA):
        res.entrada = ps[0]
        res.tipos[id(ps[0])] = ENTRADA
        resto = ps[1:]
    else:
        res.faltantes.append("entrada")

    eventos = _eventos(pausas, prog_salida)
    if len(resto) > MAX_CHECADAS:
        res.salida = resto[-1]
        res.tipos[id(resto[-1])] = SALIDA
        res.ignoradas = resto[:-1]
        return res

    mejor: Optional[Tuple[int, int, Dict[int, int]]] = None   # (costo, ignoradas, checada->evento)
    n, m = len(resto), len(eventos)
    for k in range(min(n, m), -1, -1):
        for idx_p in combinations(range(n), k):
            for idx_e in combinations(range(m), k):
                asign = dict(zip(idx_p, idx_e))
                costo = _costo(asign, resto, eventos, n, ahora)
                if costo is None:
                    continue
                clave = (costo, n - k)
                if mejor is None or clave < mejor[:2]:
                    mejor = (costo, n - k, asign)

    asign = mejor[2] if mejor else {}
    for i, p in enumerate(resto):
        if i not in asign:
            res.ignoradas.append(p)
            continue
        e = eventos[asign[i]]
        res.tipos[id(p)] = e.tipo
        if e.pausa is None:
            res.salida = p
        elif e.clave.endswith(":salida"):
            res.pausas[e.pausa].salida = p
        else:
            res.pausas[e.pausa].regreso = p

    usados = set(asign.values())
    for j, e in enumerate(eventos):
        if j in usados:
            continue
        if ahora is not None and e.hora > ahora:
            continue  # todavía no es hora
        if e.pausa is not None:
            pr = res.pausas[e.pausa]
            if pr.salida is None and pr.regreso is None:
                continue  # pausa no checada: se asume la programada
        res.faltantes.append(e.clave)
    return res


def _costo(asign: Dict[int, int], resto, eventos: List[Evento], n: int, ahora) -> Optional[int]:
    # Tipos definidos por una persona deben caer en su evento.
    for i, p in enumerate(resto):
        t = _tipo_definido(p)
        if t is not None and (i not in asign or eventos[asign[i]].tipo != t):
            return None
    costo = COSTO_IGNORAR * (n - len(asign))
    por_pausa: Dict[int, Dict[str, int]] = {}
    for i, j in asign.items():
        e = eventos[j]
        costo += abs(_min(resto[i].punch_time) - _min(e.hora))
        if e.pausa is not None:
            por_pausa.setdefault(e.pausa, {})["salida" if e.clave.endswith(":salida") else "regreso"] = i
    pausas_idx = {e.pausa for e in eventos if e.pausa is not None}
    for k in pausas_idx:
        d = por_pausa.get(k, {})
        if "salida" in d and "regreso" in d:
            dur = _min(resto[d["regreso"]].punch_time) - _min(resto[d["salida"]].punch_time)
            ev = [e for e in eventos if e.pausa == k]
            programados = _min(max(e.hora for e in ev)) - _min(min(e.hora for e in ev))
            if dur < min_pausa(programados):
                return None  # dos checadas cercanas no son una pausa
        elif len(d) == 1:
            falta = next(e for e in eventos if e.pausa == k and not e.clave.endswith(":" + next(iter(d))))
            if ahora is None or falta.hora <= ahora:
                costo += COSTO_PAUSA_INCOMPLETA
    salida_j = len(eventos) - 1
    if salida_j not in asign.values() and (ahora is None or eventos[salida_j].hora <= ahora):
        costo += COSTO_FALTA_SALIDA
    return costo


def sin_regreso(c: Clasificacion, pausas: Sequence[PausaProgramada], prog_salida: datetime) -> Optional[Tuple[str, Any]]:
    """
    (pausa, checada) si el trabajador salió a una pausa y ya no volvió a checar. No aplica si una
    persona definió esa checada como salida (botón "Terminar jornada": permiso o decidió no regresar).
    """
    abiertas = [pr for pr in c.pausas if pr.salida is not None and pr.regreso is None]
    if c.salida is None:
        if abiertas:
            ultima = max(abiertas, key=lambda pr: pr.salida.punch_time)
            return ultima.nombre, ultima.salida
        return None
    if any(pr.salida or pr.regreso for pr in c.pausas) or _tipo_definido(c.salida) == SALIDA:
        return None
    sp = c.salida.punch_time
    en = next((pp for pp in pausas if pp.inicio - timedelta(minutes=15) <= sp <= pp.fin), None)
    if en is not None and sp < prog_salida:
        return en.nombre, c.salida
    return None
