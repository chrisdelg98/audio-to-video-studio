"""
YouTube Scheduler — Cálculo de fechas de publicación para la cola.

Lógica pura (sin UI) para poder probarla de forma aislada.

Modos de repetición:
  - "interval": un "día de publicación" cada N días (1 = diario, 2 = día por medio,
                5 = cada 5 días, 7 = semanal...).
  - "weekdays": solo los días de la semana indicados (0 = lunes … 6 = domingo).

En cada día de publicación se colocan tantos videos como horas haya,
en las horas exactas indicadas. Los dias bloqueados se saltan.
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
    # Horas exactas de publicacion en cada dia (una por video).
    times: list[dt.time] = field(default_factory=lambda: [dt.time(0, 0)])
    # Dias bloqueados (feriados, viajes...): el programador los salta.
    excluded: set[dt.date] = field(default_factory=set)

    @property
    def videos_per_day(self) -> int:
        return len(self.times)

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
        if not self.times:
            raise ScheduleError("Debe haber al menos 1 hora de publicacion.")
        if len(set(self.times)) != len(self.times):
            raise ScheduleError("Las horas de publicacion de un mismo dia deben ser distintas.")


def is_publish_day(cfg: ScheduleConfig, day: dt.date) -> bool:
    """True si `day` es dia de publicacion (respeta repeticion y dias bloqueados)."""
    if day < cfg.start_date or day in cfg.excluded:
        return False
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

    times = sorted(cfg.times)
    result: list[dt.datetime] = []
    day = cfg.start_date
    for _ in range(_MAX_DAYS_SCAN):
        if is_publish_day(cfg, day):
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
    hours = " y ".join(t.strftime("%H:%M") for t in sorted(cfg.times))
    if cfg.mode == MODE_WEEKDAYS:
        days = ", ".join(WEEKDAY_ABBR[d] for d in sorted(cfg.weekdays))
        base = f"{per_day} cada {days}"
    elif cfg.interval_days == 1:
        base = f"{per_day} por dia"
    elif cfg.interval_days == 7:
        base = f"{per_day} por semana"
    else:
        base = f"{per_day} cada {cfg.interval_days} dias"
    text = f"{base} a las {hours}"
    if cfg.excluded:
        n = len(cfg.excluded)
        text += f" ({n} dia{'s' if n != 1 else ''} bloqueado{'s' if n != 1 else ''})"
    return text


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


def parse_dates(text: str) -> set[dt.date]:
    """'2026-12-24,2026-12-25' -> {date, date}. Ignora valores invalidos."""
    out: set[dt.date] = set()
    for part in str(text or "").split(","):
        try:
            out.add(dt.date.fromisoformat(part.strip()))
        except ValueError:
            pass
    return out


def format_dates(days: set[dt.date]) -> str:
    return ",".join(d.isoformat() for d in sorted(days))


def parse_times(text: str) -> list[dt.time]:
    """'12:00,18:30' -> [time, time]. Ignora valores invalidos."""
    out: list[dt.time] = []
    for part in str(text or "").split(","):
        try:
            h, m = [int(x) for x in part.strip().split(":", 1)]
            out.append(dt.time(h, m))
        except ValueError:
            pass
    return out


def format_times(times: list[dt.time]) -> str:
    return ",".join(t.strftime("%H:%M") for t in times)
