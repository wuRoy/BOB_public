# clean_mode.py
# Line-cleaning GUI, styled after step_mode.py.
#
# Lets the user pick which valve line(s) to act on and then:
#   - Wash Tubing  — rinse the selected lines with DMF
#   - Purge        — prime the selected lines with their reagent (+ DMF syringe wash)
#   - Add Air Gap  — push residual liquid through the selected lines
#
# Each operation runs line-by-line in a background thread so the GUI stays
# responsive and Stop can abort cleanly between lines. The Apple-styled layout
# reflows for touch: parameters beside the actions on a wide screen, stacked
# into one scrollable column on a phone / tablet-portrait screen.

import sys
import time
import threading
import tkinter as tk
from tkinter import messagebox
from concurrent.futures import ThreadPoolExecutor

try:
    from src.ops import initiation, wash_tubing, purge, add_air_gap
    from src.utils import send_command, wait_for_completion
    from src.ui_kit import (
        COLORS, WIDE_BREAKPOINT, make_fonts, make_header, value_pill,
        RoundedButton, Card, ScrollFrame, NumpadDialog, ValvePicker,
    )
except Exception:
    from ops import initiation, wash_tubing, purge, add_air_gap
    from utils import send_command, wait_for_completion
    from ui_kit import (
        COLORS, WIDE_BREAKPOINT, make_fonts, make_header, value_pill,
        RoundedButton, Card, ScrollFrame, NumpadDialog, ValvePicker,
    )


# ============================================================================
# Defaults
# ============================================================================
DEFAULTS = {
    "wash_volume":     5000,   # µL DMF per wash
    "wash_repeats":       3,   # x
    "reagent_volume":  2500,   # µL aspirated to prime a line (purge)
    "dmf_volume":      1000,   # µL DMF to wash the syringe between lines (purge)
    "airgap_volume":   5000,   # µL air to clear a line
}

# Lines the user may select. (Valve 2 = open air, used as the air-gap source.)
SELECTABLE_VALVES = [1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]


class StepCycleAborted(Exception):
    """Raised when a job is interrupted via the stop_event."""


# ============================================================================
# App
# ============================================================================
class CleanModeApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Line Cleaning")
        self.configure(bg=COLORS["bg"])
        self.attributes("-fullscreen", True)
        self.bind("<Escape>", self._toggle_fullscreen)
        self.bind("<Control-q>", lambda e: self._quit())

        self.fonts = make_fonts(self)

        # Mutable state ------------------------------------------------------
        self.params = dict(DEFAULTS)
        self.valves = [3, 4, 5, 6, 7, 8, 9, 10, 11]
        self.busy = False
        self.stop_event = threading.Event()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self._wide = None

        self._build_ui()
        self._log("Ready. Select the lines to clean, then choose an action.")

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self):
        f = self.fonts
        make_header(self, f, "Line Cleaning",
                    "Wash, purge, or air-gap the selected valve lines").pack(fill="x")

        scroller = ScrollFrame(self)
        scroller.pack(fill="both", expand=True)
        body = scroller.body

        self.col_actions = tk.Frame(body, bg=COLORS["bg"])
        self.col_setup = tk.Frame(body, bg=COLORS["bg"])

        self._build_actions(self.col_actions)
        self._build_setup(self.col_setup)

        body.bind("<Configure>", self._on_resize)

    # -- left/top: actions + status ------------------------------------
    def _build_actions(self, parent):
        f = self.fonts
        pad = {"padx": 14, "pady": 8}

        self.wash_btn = RoundedButton(
            parent, text="WASH TUBING", command=self._on_wash,
            fill=COLORS["green"], press_fill=COLORS["green_press"],
            font=f["btn_lg"], height=78, radius=22)
        self.wash_btn.pack(fill="x", **pad)

        self.purge_btn = RoundedButton(
            parent, text="PURGE", command=self._on_purge,
            fill=COLORS["blue"], press_fill=COLORS["blue_press"],
            font=f["btn_lg"], height=78, radius=22)
        self.purge_btn.pack(fill="x", **pad)

        self.airgap_btn = RoundedButton(
            parent, text="ADD AIR GAP", command=self._on_airgap,
            fill=COLORS["gray"], press_fill=COLORS["gray_press"],
            font=f["btn"], height=64, radius=20)
        self.airgap_btn.pack(fill="x", **pad)

        sec = tk.Frame(parent, bg=COLORS["bg"])
        sec.pack(fill="x", **pad)
        self.stop_btn = RoundedButton(
            sec, text="Stop", command=self._on_stop, fill=COLORS["red"],
            press_fill=COLORS["red_press"], font=f["btn"], height=60)
        self.stop_btn.pack(side="left", expand=True, fill="x", padx=(0, 5))
        self.stop_btn.set_enabled(False)
        RoundedButton(sec, text="Init Pump", command=self._on_init,
                      fill=COLORS["blue"], press_fill=COLORS["blue_press"],
                      font=f["btn"], height=60).pack(side="left", expand=True,
                                                     fill="x", padx=5)
        RoundedButton(sec, text="Quit", command=self._quit, fill=COLORS["gray"],
                      press_fill=COLORS["gray_press"], font=f["btn"],
                      height=60).pack(side="left", expand=True, fill="x",
                                      padx=(5, 0))

        log_card = Card(parent, padding=12)
        log_card.pack(fill="both", expand=True, **pad)
        lc = log_card.inner
        tk.Label(lc, text="STATUS", bg=COLORS["card"], fg=COLORS["secondary"],
                 font=f["small"]).pack(anchor="w", pady=(0, 6))
        log_wrap = tk.Frame(lc, bg=COLORS["card"])
        log_wrap.pack(fill="both", expand=True)
        self.log = tk.Text(log_wrap, font=f["mono"], height=10, wrap="word",
                           bg=COLORS["card"], fg=COLORS["label"], bd=0,
                           highlightthickness=0, relief="flat")
        self.log.pack(side="left", fill="both", expand=True)
        sb = tk.Scrollbar(log_wrap, command=self.log.yview)
        sb.pack(side="right", fill="y")
        self.log.configure(yscrollcommand=sb.set)

    # -- right/bottom: line selector + parameters ----------------------
    def _build_setup(self, parent):
        f = self.fonts

        # Lines card
        lines_card = Card(parent)
        lines_card.pack(fill="x", padx=14, pady=8)
        lc = lines_card.inner
        tk.Label(lc, text="LINES TO CLEAN", bg=COLORS["card"],
                 fg=COLORS["secondary"], font=f["small"]).pack(anchor="w",
                                                               pady=(0, 8))
        self.valve_lbl = tk.Label(lc, text=self._fmt_valves(), bg=COLORS["field"],
                                  fg=COLORS["label"], font=f["value"], anchor="w",
                                  padx=12, pady=8, justify="left", wraplength=1)
        self.valve_lbl.pack(fill="x", pady=(0, 8))
        # Keep the wrap width in sync with the label's actual width.
        self.valve_lbl.bind("<Configure>",
                            lambda e: self.valve_lbl.config(wraplength=e.width - 24))
        RoundedButton(lc, text="Select Lines", command=self._pick_valves,
                      fill=COLORS["blue"], press_fill=COLORS["blue_press"],
                      font=f["btn"], height=54).pack(fill="x")

        # Parameters card
        card = Card(parent)
        card.pack(fill="both", expand=True, padx=14, pady=8)
        c = card.inner
        tk.Label(c, text="PARAMETERS", bg=COLORS["card"], fg=COLORS["secondary"],
                 font=f["small"]).pack(anchor="w", pady=(0, 8))

        rows = [
            ("wash_volume",    "Wash volume / cycle",  "µL"),
            ("wash_repeats",   "Wash repeats",         "x"),
            ("reagent_volume", "Purge reagent volume", "µL"),
            ("dmf_volume",     "Purge DMF wash",       "µL"),
            ("airgap_volume",  "Air-gap volume",       "µL"),
        ]
        self._param_vars = {}
        for i, (key, label, unit) in enumerate(rows):
            if i:
                tk.Frame(c, bg=COLORS["hairline"], height=1).pack(fill="x")
            self._param_row(c, key, label, unit)

    def _param_row(self, parent, key, label, unit):
        f = self.fonts
        row = tk.Frame(parent, bg=COLORS["card"])
        row.pack(fill="x", pady=6)
        tk.Label(row, text=label, bg=COLORS["card"], fg=COLORS["label"],
                 font=f["body"], anchor="w").pack(side="left")
        RoundedButton(row, text="Set",
                      command=lambda: self._edit_param(key, label, unit),
                      fill=COLORS["field"], press_fill=COLORS["hairline"],
                      fg=COLORS["blue"], font=f["small"], height=40, radius=12,
                      container_bg=COLORS["card"]).pack(side="right", padx=(8, 0))
        tk.Label(row, text=unit, bg=COLORS["card"], fg=COLORS["secondary"],
                 font=f["small"], width=3).pack(side="right")
        var = tk.StringVar(value=str(self.params[key]))
        value_pill(row, f, textvariable=var, width=7).pack(side="right")
        self._param_vars[key] = var

    def _fmt_valves(self):
        return ", ".join(str(v) for v in self.valves) if self.valves else "none"

    # ------------------------------------------------------------------
    # Responsive layout
    # ------------------------------------------------------------------
    def _on_resize(self, event):
        wide = event.width >= WIDE_BREAKPOINT
        if wide != self._wide:
            self._wide = wide
            self._relayout(wide)

    def _relayout(self, wide):
        body = self.col_actions.master
        self.col_actions.grid_forget()
        self.col_setup.grid_forget()
        for i in range(2):
            body.columnconfigure(i, weight=0)
            body.rowconfigure(i, weight=0)

        if wide:
            self.col_actions.grid(row=0, column=0, sticky="nsew")
            self.col_setup.grid(row=0, column=1, sticky="nsew")
            body.columnconfigure(0, weight=3, uniform="cols")
            body.columnconfigure(1, weight=2, uniform="cols")
            body.rowconfigure(0, weight=1)
        else:
            self.col_actions.grid(row=0, column=0, sticky="nsew")
            self.col_setup.grid(row=1, column=0, sticky="nsew")
            body.columnconfigure(0, weight=1)
            body.rowconfigure(0, weight=1)

    # ------------------------------------------------------------------
    # Selectors
    # ------------------------------------------------------------------
    def _pick_valves(self):
        if self.busy:
            self._log("Busy — wait for the current job to finish.")
            return

        def apply(v):
            self.valves = v
            self.valve_lbl.config(text=self._fmt_valves())

        ValvePicker(self, "Select Lines", valves=SELECTABLE_VALVES,
                    default=self.valves, on_ok=apply)

    def _edit_param(self, key, label, unit):
        if self.busy:
            self._log("Busy — wait for the current job to finish.")
            return

        def apply(v):
            self.params[key] = int(v)
            self._param_vars[key].set(str(v))

        NumpadDialog(self, f"Set {label}", default=str(self.params[key]),
                     unit=unit, on_ok=apply)

    # ------------------------------------------------------------------
    # Logging / busy state
    # ------------------------------------------------------------------
    def _log(self, msg):
        ts = time.strftime("%H:%M:%S")
        self.log.insert("end", f"[{ts}] {msg}\n")
        self.log.see("end")

    def _log_from_thread(self, msg):
        self.after(0, lambda m=msg: self._log(m))

    def _set_busy(self, flag):
        self.busy = flag
        for btn in (self.wash_btn, self.purge_btn, self.airgap_btn):
            btn.set_enabled(not flag)
        self.stop_btn.set_enabled(flag)

    def _check_stop(self):
        if self.stop_event.is_set():
            raise StepCycleAborted("Stopped by user")

    # ------------------------------------------------------------------
    # Button handlers
    # ------------------------------------------------------------------
    def _start(self, label, job_fn):
        if self.busy:
            self._log("Busy — wait for the current job to finish.")
            return
        if not self.valves:
            self._log("No lines selected — tap 'Select Lines' first.")
            return
        self._set_busy(True)
        self.stop_event.clear()
        self._log(f"--- {label}: lines {self._fmt_valves()} ---")
        params = dict(self.params)
        valves = list(self.valves)
        self.pool.submit(self._run_job, label, job_fn, params, valves)

    def _on_wash(self):
        self._start("Wash Tubing", self._wash_one)

    def _on_purge(self):
        if not messagebox.askyesno(
            "Confirm Purge",
            "Purge fills the selected lines with their reagent. Continue?",
            parent=self):
            return
        self._start("Purge", self._purge_one)

    def _on_airgap(self):
        self._start("Add Air Gap", self._airgap_one)

    def _on_stop(self):
        self._log("Stop requested — halting pump and aborting after this line.")
        try:
            send_command("/1T\r")
        except Exception as e:
            self._log(f"Stop send error: {e}")
        self.stop_event.set()

    def _on_init(self):
        if self.busy:
            self._log("Busy — wait for the current job to finish.")
            return
        self._set_busy(True)
        self.stop_event.clear()
        self._log("Initializing pump…")

        def job():
            try:
                initiation()
                self._log_from_thread("Pump initialized.")
            except Exception as e:
                err = str(e)
                self.after(0, lambda: (self._log(f"Init error: {err}"),
                                       messagebox.showerror("Init Error", err)))
            finally:
                self.after(0, lambda: self._set_busy(False))

        self.pool.submit(job)

    # ------------------------------------------------------------------
    # Per-line operations (run on background thread)
    # ------------------------------------------------------------------
    def _wash_one(self, valve, params):
        self._log_from_thread(f"Washing line {valve} "
                              f"({params['wash_repeats']}× {params['wash_volume']} µL)")
        wash_tubing(valves=[valve], repeats=params["wash_repeats"],
                    volume=params["wash_volume"])

    def _purge_one(self, valve, params):
        self._log_from_thread(f"Purging line {valve} "
                              f"({params['wash_repeats']}× {params['reagent_volume']} µL)")
        purge(valves=[valve], repeats=params["wash_repeats"],
              reagent_volume=params["reagent_volume"],
              washing_DMF_volume=params["dmf_volume"])

    def _airgap_one(self, valve, params):
        self._log_from_thread(f"Air gap on line {valve} "
                              f"({params['airgap_volume']} µL)")
        add_air_gap(valve=valve, air_gap_volume=params["airgap_volume"])
        wait_for_completion()

    def _run_job(self, label, job_fn, params, valves):
        try:
            for valve in valves:
                self._check_stop()
                job_fn(valve, params)
            self._log_from_thread(f"{label} complete.")
        except StepCycleAborted:
            self._log_from_thread(f"{label} aborted by user.")
        except Exception as e:
            err = str(e)
            self.after(0, lambda: (self._log(f"{label} error: {err}"),
                                   messagebox.showerror(f"{label} Error", err)))
        finally:
            self.after(0, lambda: self._set_busy(False))

    # ------------------------------------------------------------------
    # Window helpers
    # ------------------------------------------------------------------
    def _toggle_fullscreen(self, _evt=None):
        self.attributes("-fullscreen", not self.attributes("-fullscreen"))

    def _quit(self):
        try:
            self.pool.shutdown(wait=False)
        except Exception:
            pass
        self.destroy()
        sys.exit(0)


if __name__ == "__main__":
    CleanModeApp().mainloop()
