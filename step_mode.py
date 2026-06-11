# step_mode.py
# Step-by-step (manual amino-acid) synthesis GUI.
#
# Workflow per cycle:
#   1) User manually adds the next amino acid solution to the reaction vessel.
#   2) User presses "Start Cycle".
#   3) Machine dispenses DIPEA, HBTU, DMF -> coupling wait -> wash -> deprotect
#      -> wash. Status panel shows progress.
#   4) Step counter advances; user adds the next amino acid and repeats.
#
# The layout is Apple-styled and reflows for touch: on a wide screen (laptop /
# tablet-landscape) the parameters sit beside the controls; on a narrow screen
# (phone / tablet-portrait) everything stacks into one scrollable column.

import sys
import time
import threading
import tkinter as tk
from tkinter import messagebox
from concurrent.futures import ThreadPoolExecutor

try:
    from src.ops import initiation, step_cycle, vacuum_gas, StepCycleAborted
    from src.utils import send_command
    from src.ui_kit import (
        COLORS, WIDE_BREAKPOINT, make_fonts, make_header, value_pill,
        RoundedButton, Card, ScrollFrame, NumpadDialog,
    )
except Exception:
    from ops import initiation, step_cycle, vacuum_gas, StepCycleAborted
    from utils import send_command
    from ui_kit import (
        COLORS, WIDE_BREAKPOINT, make_fonts, make_header, value_pill,
        RoundedButton, Card, ScrollFrame, NumpadDialog,
    )


# ============================================================================
# Default parameters
# ============================================================================
DEFAULTS = {
    "HBTU_volume":         1100,   # µL
    "DIPEA_volume":         260,   # µL
    "DMF_volume":          1500,   # µL  (rinses line + dilutes AA after coupling reagents)
    "coupling_time":        720,   # s
    "deprotection_volume": 2500,   # µL
    "deprotection_time":    300,   # s
    "wash_volume":         2000,   # µL  (per wash)
    "wash_repeats":           3,   # x
    "vacuum_time":            8,   # s
}

# Valve numbers — match the rest of the system (see outlet_dict.csv).
HBTU_VALVE = 3
DIPEA_VALVE = 4
PIPERIDINE_VALVE = 5
DMF_VALVE = 6


# ============================================================================
# App
# ============================================================================
class StepModeApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Step-by-Step Synthesis")
        self.configure(bg=COLORS["bg"])
        self.attributes("-fullscreen", True)
        self.bind("<Escape>", self._toggle_fullscreen)
        self.bind("<Control-q>", lambda e: self._quit())

        self.fonts = make_fonts(self)

        # Mutable state ------------------------------------------------------
        self.params = dict(DEFAULTS)
        self.step_no = 0
        self.busy = False
        self.stop_event = threading.Event()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self._wide = None   # current layout mode; set on first <Configure>

        self._build_ui()
        self._log("Ready. Add the first amino acid, then press Start Cycle.")

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self):
        f = self.fonts
        make_header(self, f, "Step-by-Step Synthesis",
                    "Hand-load each amino acid, then run a coupling cycle").pack(fill="x")

        # Scrollable content so nothing is clipped on a phone.
        scroller = ScrollFrame(self)
        scroller.pack(fill="both", expand=True)
        body = scroller.body
        body.configure(padx=0)

        # Two columns that either sit side-by-side or stack (see _relayout).
        self.col_controls = tk.Frame(body, bg=COLORS["bg"])
        self.col_params = tk.Frame(body, bg=COLORS["bg"])

        self._build_controls(self.col_controls)
        self._build_params(self.col_params)

        body.bind("<Configure>", self._on_resize)

    # -- left/top: controls + status -----------------------------------
    def _build_controls(self, parent):
        f = self.fonts
        pad = {"padx": 14, "pady": 8}

        # Step counter card
        step_card = Card(parent)
        step_card.pack(fill="x", **pad)
        sc = step_card.inner
        tk.Label(sc, text="NEXT AMINO ACID", bg=COLORS["card"],
                 fg=COLORS["secondary"], font=f["small"]).pack(anchor="w")
        row = tk.Frame(sc, bg=COLORS["card"])
        row.pack(fill="x", pady=(2, 0))
        self.step_lbl = tk.Label(row, text=f"#{self.step_no + 1}", bg=COLORS["card"],
                                 fg=COLORS["blue"], font=f["title"])
        self.step_lbl.pack(side="left")
        RoundedButton(row, text="Reset count", command=self._reset_step,
                      fill=COLORS["card"], press_fill=COLORS["field"],
                      fg=COLORS["blue"], font=f["body"], height=44, radius=14,
                      container_bg=COLORS["card"]).pack(side="right")

        # Primary action
        self.start_btn = RoundedButton(
            parent, text="START CYCLE", command=self._on_start,
            fill=COLORS["green"], press_fill=COLORS["green_press"],
            font=f["btn_lg"], height=84, radius=22)
        self.start_btn.pack(fill="x", **pad)

        # Secondary actions row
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
        self.vacuum_btn = RoundedButton(
            sec, text="Vacuum", command=self._on_vacuum, fill=COLORS["blue"],
            press_fill=COLORS["blue_press"], font=f["btn"], height=60)
        self.vacuum_btn.pack(side="left", expand=True, fill="x", padx=5)
        RoundedButton(sec, text="Quit", command=self._quit, fill=COLORS["gray"],
                      press_fill=COLORS["gray_press"], font=f["btn"],
                      height=60).pack(side="left", expand=True, fill="x",
                                      padx=(5, 0))

        # Status log card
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

    # -- right/bottom: parameter list ----------------------------------
    def _build_params(self, parent):
        f = self.fonts
        card = Card(parent)
        card.pack(fill="both", expand=True, padx=14, pady=8)
        c = card.inner
        tk.Label(c, text="PARAMETERS", bg=COLORS["card"], fg=COLORS["secondary"],
                 font=f["small"]).pack(anchor="w", pady=(0, 8))

        rows = [
            ("HBTU_volume",         "HBTU volume",          "µL"),
            ("DIPEA_volume",        "DIPEA (base) volume",  "µL"),
            ("DMF_volume",          "DMF rinse volume",     "µL"),
            ("coupling_time",       "Coupling time",        "s"),
            ("deprotection_volume", "Piperidine volume",    "µL"),
            ("deprotection_time",   "Deprotection time",    "s"),
            ("wash_volume",         "Wash volume / cycle",  "µL"),
            ("wash_repeats",        "Wash repeats",         "x"),
            ("vacuum_time",         "Vacuum time",          "s"),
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

    # ------------------------------------------------------------------
    # Responsive layout
    # ------------------------------------------------------------------
    def _on_resize(self, event):
        wide = event.width >= WIDE_BREAKPOINT
        if wide != self._wide:
            self._wide = wide
            self._relayout(wide)

    def _relayout(self, wide):
        body = self.col_controls.master
        self.col_controls.grid_forget()
        self.col_params.grid_forget()
        for i in range(2):
            body.columnconfigure(i, weight=0)
            body.rowconfigure(i, weight=0)

        if wide:
            # Controls left, parameters right.
            self.col_controls.grid(row=0, column=0, sticky="nsew")
            self.col_params.grid(row=0, column=1, sticky="nsew")
            body.columnconfigure(0, weight=3, uniform="cols")
            body.columnconfigure(1, weight=2, uniform="cols")
            body.rowconfigure(0, weight=1)
        else:
            # Stacked: controls on top (primary action reachable), params below.
            self.col_controls.grid(row=0, column=0, sticky="nsew")
            self.col_params.grid(row=1, column=0, sticky="nsew")
            body.columnconfigure(0, weight=1)
            body.rowconfigure(0, weight=1)

    # ------------------------------------------------------------------
    # Param editing
    # ------------------------------------------------------------------
    def _edit_param(self, key, label, unit):
        if self.busy:
            self._log("Busy — wait for the current cycle to finish.")
            return

        def apply(v):
            self.params[key] = int(v)
            self._param_vars[key].set(str(v))

        NumpadDialog(self, f"Set {label}", default=str(self.params[key]),
                     unit=unit, on_ok=apply)

    def _reset_step(self):
        self.step_no = 0
        self.step_lbl.config(text=f"#{self.step_no + 1}")
        self._log("Step counter reset.")

    # ------------------------------------------------------------------
    # Logging / busy state
    # ------------------------------------------------------------------
    def _log(self, msg):
        ts = time.strftime("%H:%M:%S")
        self.log.insert("end", f"[{ts}] {msg}\n")
        self.log.see("end")

    def _set_busy(self, flag):
        self.busy = flag
        self.start_btn.set_enabled(not flag)
        self.stop_btn.set_enabled(flag)

    # ------------------------------------------------------------------
    # Button handlers
    # ------------------------------------------------------------------
    def _on_init(self):
        if self.busy:
            self._log("Busy — try again when the current cycle finishes.")
            return
        self._set_busy(True)
        self.stop_event.clear()
        self._log("Initializing pump…")

        def job():
            try:
                initiation()
                self.after(0, lambda: self._log("Pump initialized."))
            except Exception as e:
                err = str(e)
                self.after(0, lambda: (self._log(f"Init error: {err}"),
                                       messagebox.showerror("Init Error", err)))
            finally:
                self.after(0, lambda: self._set_busy(False))

        self.pool.submit(job)

    def _on_vacuum(self):
        if self.busy:
            self._log("Busy — try again when the current cycle finishes.")
            return
        self._set_busy(True)
        self.stop_event.clear()
        vacuum_time = self.params["vacuum_time"]
        self._log(f"Vacuuming reaction vessel for {vacuum_time} s…")

        def job():
            try:
                vacuum_gas(sleeping_time=vacuum_time)
                self.after(0, lambda: self._log("Vacuum complete."))
            except Exception as e:
                err = str(e)
                self.after(0, lambda: (self._log(f"Vacuum error: {err}"),
                                       messagebox.showerror("Vacuum Error", err)))
            finally:
                self.after(0, lambda: self._set_busy(False))

        self.pool.submit(job)

    def _on_start(self):
        if self.busy:
            self._log("Busy — wait for the current cycle to finish.")
            return
        if not messagebox.askyesno(
            "Confirm",
            f"Did you add amino acid #{self.step_no + 1} to the reaction vessel?",
            parent=self,
        ):
            return

        self._set_busy(True)
        self.stop_event.clear()
        self._log(f"--- Starting cycle for amino acid #{self.step_no + 1} ---")
        params = dict(self.params)
        self.pool.submit(self._cycle_job, params)

    def _on_stop(self):
        self._log("Stop requested — halting pump and aborting cycle.")
        try:
            send_command("/1T\r")
        except Exception as e:
            self._log(f"Stop send error: {e}")
        self.stop_event.set()

    # ------------------------------------------------------------------
    # Background cycle
    # ------------------------------------------------------------------
    def _cycle_job(self, params):
        def status_from_thread(msg):
            self.after(0, lambda m=msg: self._log(m))

        try:
            step_cycle(
                DIPEA_valve=DIPEA_VALVE, DIPEA_volume=params["DIPEA_volume"],
                HBTU_valve=HBTU_VALVE, HBTU_volume=params["HBTU_volume"],
                DMF_valve=DMF_VALVE, DMF_volume=params["DMF_volume"],
                coupling_time=params["coupling_time"],
                piperdine_valve=PIPERIDINE_VALVE,
                deprotection_volume=params["deprotection_volume"],
                deprotection_time=params["deprotection_time"],
                wash_repeats=params["wash_repeats"],
                wash_volume=params["wash_volume"],
                vacuum_time=params["vacuum_time"],
                status_cb=status_from_thread,
                stop_event=self.stop_event,
            )
            def done():
                self.step_no += 1
                self.step_lbl.config(text=f"#{self.step_no + 1}")
                self._log(f"Cycle for AA #{self.step_no} complete.")
            self.after(0, done)
        except StepCycleAborted:
            self.after(0, lambda: self._log("Cycle aborted by user."))
        except Exception as e:
            err = str(e)
            self.after(0, lambda: (self._log(f"Cycle error: {err}"),
                                   messagebox.showerror("Cycle Error", err)))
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
    StepModeApp().mainloop()
