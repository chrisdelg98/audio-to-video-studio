"""
YouTube Scheduler — Cálculo de fechas de publicación para la cola.

Lógica pura (sin UI) para poder probarla de forma aislada.

Modos de repetición:
  - "interval": un "día de publicación" cada N días (1 = diario, 2 = día por medio,
                5 = cada 5 días, 7 = semanal...).
  - "weekdays": solo los días de la semana indicados (0 = lunes … 6 = domingo).

En cada día de publicación se colocan `videos_per_day` videos, repartidos
uniformemente entre la hora de inicio y la hora de fin.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

MODE_INTERVAL = "interval"
MODE_WEEKDAYS = "weekdays"

WEEKDAY_SHORT = ("L", "M", "X", "J", "V", "S", "D")
WEEKDAY_ABBR = ("Lun", "Mar", "Mie", "Jue", "Vie", "Sab", "Dom")
MONTH_NAMES = (
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
)
MONTH_ABBR = ("Ene", "Feb", "Mar", "Abr", "May", "Jun",
              "Jul", "Ago", "Sep", "Oct", "Nov", "Dic")

# Tope de seguridad para no iterar indefinidamente (≈ 10 años)
_MAX_DAYS_SCAN = 3650


class ScheduleError(ValueError):
    """Configuración de programación inválida."""


@dataclass
class ScheduleConfig:
    start_date: dt.date
    mode: str = MODE_INTERVAL
    interval_days: int = 1
    weekdays: set[int] = field(default_factory=lambda: {0, 1, 2, 3, 4, 5, 6})
    videos_per_day: int = 1
    start_time: dt.time = dt.time(9, 0)
    end_time: dt.time = dt.time(21, 0)

    def validate(self) -> None:
        if self.mode not in (MODE_INTERVAL, MODE_WEEKDAYS):
            raise ScheduleError(f"Modo de repeticion desconocido: {self.mode}")
        if self.mode == MODE_INTERVAL and self.interval_days < 1:
            raise ScheduleError("El intervalo debe ser de al menos 1 dia.")
        if self.mode == MODE_WEEKDAYS:
            if not self.weekdays:
                raise ScheduleError("Selecciona al menos un dia de la semana.")
            if any(d < 0 or d > 6 for d in self.weekdays):
                raise ScheduleError("Dia de la semana invalido.")
        if self.videos_per_day < 1:
            raise ScheduleError("Debe haber al menos 1 video por dia.")
        if self.videos_per_day > 1 and self.end_time <= self.start_time:
            raise ScheduleError(
                "Con varios videos por dia, la hora final debe ser mayor que la inicial."
            )


def slot_times(videos_per_day: int, start: dt.time, end: dt.time) -> list[dt.time]:
    """Reparte `videos_per_day` horarios uniformemente entre start y end."""
    start_min = start.hour * 60 + start.minute
    if videos_per_day <= 1:
        return [dt.time(start.hour, start.minute)]
    end_min = end.hour * 60 + end.minute
    step = (end_min - start_min) / (videos_per_day - 1)
    out: list[dt.time] = []
    for i in range(videos_per_day):
        m = int(round(start_min + i * step))
        out.append(dt.time(m // 60, m % 60))
    return out


def _is_publish_day(cfg: ScheduleConfig, day: dt.date) -> bool:
    if cfg.mode == MODE_WEEKDAYS:
        return day.weekday() in cfg.weekdays
    return (day - cfg.start_date).days % cfg.interval_days == 0


def compute_schedule(
    count: int,
    cfg: ScheduleConfig,
    not_before: dt.datetime | None = None,
) -> list[dt.datetime]:
    """
    Devuelve `count` fechas/horas (naive, en la zona horaria del canal).

    Args:
        count:      Número de videos a programar.
        cfg:        Configuración de repetición.
        not_before: Si se indica, se omiten los horarios <= a este instante
                    (YouTube rechaza fechas de publicación pasadas).
    """
    cfg.validate()
    if count <= 0:
        return []

    times = slot_times(cfg.videos_per_day, cfg.start_time, cfg.end_time)
    result: list[dt.datetime] = []
    day = cfg.start_date
    for _ in range(_MAX_DAYS_SCAN):
        if _is_publish_day(cfg, day):
            for t in times:
                when = dt.datetime.combine(day, t)
                if not_before is not None and when <= not_before:
                    continue
                result.append(when)
                if len(result) >= count:
                    return result
        day += dt.timedelta(days=1)
    return result


def describe(cfg: ScheduleConfig) -> str:
    """Resumen legible de la configuración (para logs y la UI)."""
    vpd = cfg.videos_per_day
    per_day = "1 video" if vpd == 1 else f"{vpd} videos"
    if cfg.mode == MODE_WEEKDAYS:
        days = ", ".join(WEEKDAY_ABBR[d] for d in sorted(cfg.weekdays))
        return f"{per_day} cada {days}"
    n = cfg.interval_days
    if n == 1:
        return f"{per_day} por dia"
    if n == 7:
        return f"{per_day} por semana"
    return f"{per_day} cada {n} dias"


def format_slot(when: dt.datetime) -> str:
    """Ej.: 'Lun 01 Dic 2026 · 12:00'."""
    return (
        f"{WEEKDAY_ABBR[when.weekday()]} {when.day:02d} "
        f"{MONTH_ABBR[when.month - 1]} {when.year} · {when:%H:%M}"
    )


def parse_weekdays(text: str) -> set[int]:
    """'0,2,4' -> {0, 2, 4}. Ignora valores inválidos."""
    out: set[int] = set()
    for part in str(text or "").split(","):
        part = part.strip()
        if part.isdigit() and 0 <= int(part) <= 6:
            out.add(int(part))
    return out


def format_weekdays(days: set[int]) -> str:
    return ",".join(str(d) for d in sorted(days))
