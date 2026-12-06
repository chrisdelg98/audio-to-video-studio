"""
Date / time pickers basados en CustomTkinter.

- CalendarPicker: calendario mensual con navegación, día de hoy resaltado,
  selección con un clic y días anteriores a `min_date` deshabilitados.
- TimePicker: hora (00-23) y minutos en pasos configurables.

Los colores se pasan como dict para no depender de las constantes globales
de ui/app.py (que cambian con el tema).
"""

from __future__ import annotations

import calendar
import datetime as dt
from typing import Callable

import customtkinter as ctk

from core.youtube_scheduler import MONTH_NAMES, WEEKDAY_SHORT


def _c(colors: dict[str, str], key: str, default: str) -> str:
    return colors.get(key, default)


class CalendarPicker(ctk.CTkFrame):
    """Calendario mensual. Lunes como primer día de la semana."""

    def __init__(
        self,
        master,
        colors: dict[str, str],
        selected: dt.date | None = None,
        min_date: dt.date | None = None,
        highlight: Callable[[dt.date], bool] | None = None,
        on_select: Callable[[dt.date], None] | None = None,
        excluded: set[dt.date] | None = None,
        on_toggle: Callable[[dt.date], None] | None = None,
        font_size: int = 12,
        cell_size: int = 34,
        **kwargs,
    ) -> None:
        self._colors = colors
        super().__init__(
            master,
            fg_color=_c(colors, "C_CARD", "#131313"),
            corner_radius=10,
            border_width=1,
            border_color=_c(colors, "C_BORDER", "#484848"),
            **kwargs,
        )
        self._today = dt.date.today()
        self._min_date = min_date
        self._selected = selected or self._today
        if min_date and self._selected < min_date:
            self._selected = min_date
        self._view_year = self._selected.year
        self._view_month = self._selected.month
        self._highlight = highlight
        self._on_select = on_select
        self._excluded: set[dt.date] = set(excluded or ())
        self._on_toggle = on_toggle
        self._pick_mode = "select"  # "select" | "toggle"
        self._fs = font_size
        self._cell = cell_size

        self._build()
        self._render()

    # ── Public API ────────────────────────────────────────────────
    def get_date(self) -> dt.date:
        return self._selected

    def set_date(self, value: dt.date) -> None:
        self._selected = value
        self._view_year, self._view_month = value.year, value.month
        self._render()

    def set_highlight(self, fn: Callable[[dt.date], bool] | None) -> None:
        """Marca días extra (p. ej. los días que tendrán publicación)."""
        self._highlight = fn
        self._render()

    def set_excluded(self, days: set[dt.date]) -> None:
        """Dias bloqueados: se muestran tachados."""
        self._excluded = set(days)
        self._render()

    def set_pick_mode(self, mode: str) -> None:
        """'select' = el clic elige la fecha; 'toggle' = el clic llama a on_toggle(dia)."""
        self._pick_mode = mode
        self._render()

    # ── Build ─────────────────────────────────────────────────────
    def _build(self) -> None:
        c = self._colors
        accent = _c(c, "accent", "#FF4D4F")

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(10, 4))
        nav_kw = dict(
            width=30, height=28, corner_radius=6,
            fg_color="transparent", hover_color=_c(c, "C_HOVER", "#1F2020"),
            text_color=_c(c, "C_TEXT", "#FFFFFF"),
            font=ctk.CTkFont(size=self._fs + 2, weight="bold"),
        )
        ctk.CTkButton(header, text="‹", command=lambda: self._shift(-1), **nav_kw).pack(side="left")
        self._lbl_month = ctk.CTkLabel(
            header, text="", text_color=_c(c, "C_TEXT", "#FFFFFF"),
            font=ctk.CTkFont(size=self._fs + 1, weight="bold"),
        )
        self._lbl_month.pack(side="left", expand=True)
        ctk.CTkButton(header, text="›", command=lambda: self._shift(1), **nav_kw).pack(side="right")

        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.pack(padx=10, pady=(0, 6))
        for i, wd in enumerate(WEEKDAY_SHORT):
            ctk.CTkLabel(
                grid, text=wd, width=self._cell, height=22,
                text_color=_c(c, "C_MUTED", "#707070"),
                font=ctk.CTkFont(size=self._fs - 1, weight="bold"),
            ).grid(row=0, column=i, padx=1, pady=(0, 2))

        self._font_n = ctk.CTkFont(size=self._fs)
        self._font_b = ctk.CTkFont(size=self._fs, weight="bold")
        self._font_x = ctk.CTkFont(size=self._fs, overstrike=True)
        self._cells: list[ctk.CTkButton] = []
        for r in range(6):
            for col in range(7):
                btn = ctk.CTkButton(
                    grid, text="", width=self._cell, height=self._cell - 4,
                    corner_radius=6, border_width=0,
                    fg_color="transparent", hover_color=_c(c, "C_HOVER", "#1F2020"),
                    text_color=_c(c, "C_TEXT", "#FFFFFF"),
                    font=ctk.CTkFont(size=self._fs),
                )
                btn.grid(row=r + 1, column=col, padx=1, pady=1)
                self._cells.append(btn)

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkButton(
            footer, text="Hoy", width=60, height=24, corner_radius=6,
            fg_color="transparent", hover_color=_c(c, "C_HOVER", "#1F2020"),
            border_width=1, border_color=accent, text_color=accent,
            font=ctk.CTkFont(size=self._fs - 1),
            command=self._go_today,
        ).pack(side="left")
        self._lbl_selected = ctk.CTkLabel(
            footer, text="", text_color=_c(c, "C_TEXT_DIM", "#ADABAA"),
            font=ctk.CTkFont(size=self._fs - 1),
        )
        self._lbl_selected.pack(side="right")

    # ── Render ────────────────────────────────────────────────────
    def _render(self) -> None:
        c = self._colors
        accent = _c(c, "accent", "#FF4D4F")
        text = _c(c, "C_TEXT", "#FFFFFF")
        dim = _c(c, "C_MUTED", "#707070")
        hover = _c(c, "C_HOVER", "#1F2020")

        self._lbl_month.configure(text=f"{MONTH_NAMES[self._view_month - 1]} {self._view_year}")
        sel = self._selected
        self._lbl_selected.configure(
            text=f"{sel.day:02d}/{sel.month:02d}/{sel.year}"
        )

        weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(self._view_year, self._view_month)
        while len(weeks) < 6:
            weeks.append([weeks[-1][-1] + dt.timedelta(days=i) for i in range(1, 8)])

        for i, day in enumerate(d for w in weeks for d in w):
            btn = self._cells[i]
            in_month = day.month == self._view_month
            disabled = self._min_date is not None and day < self._min_date
            is_sel = day == sel
            is_today = day == self._today
            blocked = day in self._excluded and not disabled
            marked = bool(self._highlight and not is_sel and not disabled and not blocked
                          and self._highlight(day))

            if is_sel:
                fg = accent
            elif blocked:
                fg = _c(c, "C_INPUT", "#262626")
            else:
                fg = "transparent"
            if is_sel:
                fg_text = "#FFFFFF"
            elif disabled or not in_month or blocked:
                fg_text = dim
            elif marked:
                fg_text = accent
            else:
                fg_text = text

            btn.configure(
                text=str(day.day),
                fg_color=fg,
                hover_color=accent if is_sel else hover,
                text_color=fg_text,
                text_color_disabled=dim,
                border_width=1 if (is_today and not is_sel) else 0,
                border_color=accent,
                font=(self._font_x if blocked else
                      self._font_b if (is_sel or marked or is_today) else self._font_n),
                state="disabled" if disabled else "normal",
                command=(lambda d=day: self._pick(d)),
            )

    # ── Actions ───────────────────────────────────────────────────
    def _shift(self, months: int) -> None:
        m = self._view_month - 1 + months
        self._view_year += m // 12
        self._view_month = m % 12 + 1
        self._render()

    def _go_today(self) -> None:
        target = self._today
        if self._min_date and target < self._min_date:
            target = self._min_date
        if self._pick_mode == "toggle":
            self._view_year, self._view_month = target.year, target.month
            self._render()
            return
        self._pick(target)

    def _pick(self, day: dt.date) -> None:
        if self._min_date and day < self._min_date:
            return
        if self._pick_mode == "toggle":
            if day.month != self._view_month:
                self._view_year, self._view_month = day.year, day.month
            if self._on_toggle:
                self._on_toggle(day)
            return
        self._selected = day
        self._view_year, self._view_month = day.year, day.month
        self._render()
        if self._on_select:
            self._on_select(day)


class TimePicker(ctk.CTkFrame):
    """Selector HH:MM con dos menús (minutos en pasos de `minute_step`)."""

    def __init__(
        self,
        master,
        colors: dict[str, str],
        value: dt.time | None = None,
        minute_step: int = 5,
        on_change: Callable[[dt.time], None] | None = None,
        font_size: int = 12,
        **kwargs,
    ) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        value = value or dt.time(0, 0)
        self._on_change = on_change
        c = colors
        accent = _c(c, "accent", "#FF4D4F")
        opt_kw = dict(
            width=64, height=30, dynamic_resizing=False,
            fg_color=_c(c, "C_INPUT", "#262626"),
            button_color=accent, button_hover_color=_c(c, "accent_hover", accent),
            text_color=_c(c, "C_TEXT", "#FFFFFF"),
            dropdown_fg_color=_c(c, "C_CARD", "#131313"),
            dropdown_text_color=_c(c, "C_TEXT", "#FFFFFF"),
            dropdown_hover_color=_c(c, "C_HOVER", "#1F2020"),
            font=ctk.CTkFont(size=font_size),
            command=lambda _v: self._changed(),
        )
        minutes = [f"{m:02d}" for m in range(0, 60, max(1, minute_step))]
        if f"{value.minute:02d}" not in minutes:
            minutes = sorted(set(minutes) | {f"{value.minute:02d}"})

        self._var_h = ctk.StringVar(value=f"{value.hour:02d}")
        self._var_m = ctk.StringVar(value=f"{value.minute:02d}")
        self._om_h = ctk.CTkOptionMenu(self, variable=self._var_h,
                                       values=[f"{h:02d}" for h in range(24)], **opt_kw)
        self._om_h.pack(side="left")
        ctk.CTkLabel(self, text=":", text_color=_c(c, "C_TEXT", "#FFFFFF"),
                     font=ctk.CTkFont(size=font_size + 1, weight="bold")).pack(side="left", padx=4)
        self._om_m = ctk.CTkOptionMenu(self, variable=self._var_m, values=minutes, **opt_kw)
        self._om_m.pack(side="left")

    def get_time(self) -> dt.time:
        return dt.time(int(self._var_h.get()), int(self._var_m.get()))

    def set_time(self, value: dt.time) -> None:
        self._var_h.set(f"{value.hour:02d}")
        self._var_m.set(f"{value.minute:02d}")

    def set_state(self, state: str) -> None:
        self._om_h.configure(state=state)
        self._om_m.configure(state=state)

    def _changed(self) -> None:
        if self._on_change:
            self._on_change(self.get_time())
