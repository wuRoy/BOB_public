# clean_mode.py
# Line-cleaning GUI, styled after step_mode.py.
#
# Lets the user pick which valve line(s) to act on and then:
#   - Wash Tubing  — rinse the selected lines with DMF
#   - Purge        — prime the selected lines with their reagent (+ DMF syringe wash)
#   - Add Air Gap  — push residual liquid through the selected lines
#
# Each operation runs line-by-line in a background thread so the GUI stays
# responsive and Stop can abort cleanly between lines.

import sys
import time
import platform
import threading
import tkinter as tk
from tkinter import messagebox
from concurrent.futures import ThreadPoolExecutor

try:
    from src.ops import initiation, wash_tubing, purge, add_air_gap
    from src.utils import send_command, wait_for_completion
    from src.misc_ops import NumpadDialog, ValvePicker
except Exception:
    from ops import initiation, wash_tubing, purge, add_air_gap
    from utils import send_command, wait_for_completion
    from misc_ops import NumpadDialog, ValvePicker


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
        self.configure(bg="#ffffff")
        self.attributes("-fullscreen", True)
        self.bind("<Escape>", self._toggle_fullscreen)
        self.bind("<Control-q>", lambda e: self._quit())

        base = ".SF NS Text" if platform.system() == "Darwin" else "Helvetica"
        self.F_HUGE = (base, 28, "bold")
        self.F_BIG  = (base, 22, "bold")
        self.F_MED  = (base, 18, "bold")
        self.F_STD  = (base, 14)
        self.F_MONO = ("Menlo" if platform.system() == "Darwin" else "Consolas", 13)

        # Mutable state ------------------------------------------------------
        self.params = dict(DEFAULTS)
        self.valves = [3, 4, 5, 6, 7, 8, 9, 10, 11]
        self.busy = False
        self.stop_event = threading.Event()
        self.pool = ThreadPoolExecutor(max_workers=1)

        self._build_ui()
        self._log("Ready. Select the lines to clean, then choose an action.")

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self):
        header = tk.Frame(self, bg="#0078d4", height=80)
        header.pack(fill="x")
        tk.Label(header, text="Line Cleaning",
                 bg="#0078d4", fg="white", font=self.F_HUGE)\
            .place(relx=0.5, rely=0.5, anchor="center")

        body = tk.Frame(self, bg="#ffffff")
        body.pack(fill="both", expand=True, padx=16, pady=12)

        # Left: line selector + parameter grid -----------------------------
        left = tk.Frame(body, bg="#ffffff")
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))

        tk.Label(left, text="Lines to clean", font=self.F_BIG,
                 bg="#ffffff", fg="black").pack(anchor="w", pady=(0, 6))

        sel = tk.Frame(left, bg="#ffffff")
        sel.pack(fill="x", pady=(0, 10))
        tk.Button(sel, text="Select Lines", font=self.F_MED, bg="#0078d4",
                  fg="white", bd=0, activebackground="#005a9e",
                  command=self._pick_valves)\
            .pack(side="left", padx=(0, 10), ipadx=10, ipady=4)
        self.valve_lbl = tk.Label(sel, text=str(self.valves), font=self.F_MED,
                                  bg="#e9ecef", fg="black", anchor="w")
        self.valve_lbl.pack(side="left", fill="x", expand=True)

        tk.Label(left, text="Parameters", font=self.F_BIG,
                 bg="#ffffff", fg="black").pack(anchor="w", pady=(6, 6))

        self._param_labels = {}
        rows = [
            ("wash_volume",    "Wash volume / cycle", "µL"),
            ("wash_repeats",   "Wash repeats",        "x"),
            ("reagent_volume", "Purge reagent volume","µL"),
            ("dmf_volume",     "Purge DMF wash",      "µL"),
            ("airgap_volume",  "Air-gap volume",      "µL"),
        ]
        grid = tk.Frame(left, bg="#ffffff")
        grid.pack(fill="x")
        for i, (key, label, unit) in enumerate(rows):
            tk.Label(grid, text=label, font=self.F_MED,
                     bg="#ffffff", fg="black", anchor="w")\
                .grid(row=i, column=0, sticky="w", padx=(0, 8), pady=4)
            val = tk.Label(grid, text=str(self.params[key]), font=self.F_MED,
                           bg="#e9ecef", fg="black", width=8, anchor="e")
            val.grid(row=i, column=1, sticky="e", padx=(0, 8), pady=4)
            tk.Label(grid, text=unit, font=self.F_STD,
                     bg="#ffffff", fg="black", width=4, anchor="w")\
                .grid(row=i, column=2, sticky="w", padx=(0, 8), pady=4)
            tk.Button(grid, text="Set", font=self.F_STD, bg="#6c757d",
                      fg="white", bd=0, activebackground="#5a6268",
                      command=lambda k=key, lbl=label, u=unit: self._edit_param(k, lbl, u))\
                .grid(row=i, column=3, sticky="ew", padx=(0, 0), pady=4, ipadx=10)
            self._param_labels[key] = val
        grid.columnconfigure(0, weight=1)

        # Right: actions + status ------------------------------------------
        right = tk.Frame(body, bg="#ffffff")
        right.pack(side="right", fill="both", expand=True)

        self.wash_btn = tk.Button(
            right, text="WASH TUBING", font=self.F_HUGE,
            bg="#28a745", fg="white", bd=0, activebackground="#218838",
            command=self._on_wash)
        self.wash_btn.pack(fill="x", ipady=18, pady=(0, 8))

        self.purge_btn = tk.Button(
            right, text="PURGE", font=self.F_HUGE,
            bg="#0078d4", fg="white", bd=0, activebackground="#005a9e",
            command=self._on_purge)
        self.purge_btn.pack(fill="x", ipady=18, pady=(0, 8))

        self.airgap_btn = tk.Button(
            right, text="ADD AIR GAP", font=self.F_BIG,
            bg="#6c757d", fg="white", bd=0, activebackground="#5a6268",
            command=self._on_airgap)
        self.airgap_btn.pack(fill="x", ipady=12, pady=(0, 8))

        # Secondary controls
        sec = tk.Frame(right, bg="#ffffff")
        sec.pack(fill="x", pady=(0, 8))
        self.stop_btn = tk.Button(
            sec, text="Stop", font=self.F_BIG,
            bg="#dc3545", fg="white", bd=0, activebackground="#c82333",
            command=self._on_stop, state="disabled")
        self.stop_btn.pack(side="left", expand=True, fill="x",
                           padx=(0, 4), ipady=10)
        tk.Button(sec, text="Init Pump", font=self.F_BIG,
                  bg="#0078d4", fg="white", bd=0, activebackground="#005a9e",
                  command=self._on_init)\
            .pack(side="left", expand=True, fill="x", padx=(4, 4), ipady=10)
        tk.Button(sec, text="Quit", font=self.F_BIG,
                  bg="#6c757d", fg="white", bd=0, activebackground="#5a6268",
                  command=self._quit)\
            .pack(side="left", expand=True, fill="x", padx=(4, 0), ipady=10)

        tk.Label(right, text="Status", font=self.F_BIG,
                 bg="#ffffff", fg="black", anchor="w")\
            .pack(fill="x", pady=(8, 4))
        self.log = tk.Text(right, font=self.F_MONO, height=14,
                           wrap="word", bg="#fafafa")
        self.log.pack(fill="both", expand=True)
        sb = tk.Scrollbar(self.log, command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)

    # ------------------------------------------------------------------
    # Selectors
    # ------------------------------------------------------------------
    def _pick_valves(self):
        if self.busy:
            self._log("Busy — wait for the current job to finish.")
            return
        ValvePicker(self, "Select Lines", valves=SELECTABLE_VALVES,
                    default=self.valves,
                    on_ok=lambda v: (setattr(self, "valves", v),
                                     self.valve_lbl.config(text=str(v))))

    def _edit_param(self, key, label, unit):
        def apply(v):
            self.params[key] = int(v)
            self._param_labels[key].config(text=str(v))
        NumpadDialog(self, f"Set {label}",
                     default=str(self.params[key]), unit=unit, on_ok=apply)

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
        state = "disabled" if flag else "normal"
        self.wash_btn.config(state=state)
        self.purge_btn.config(state=state)
        self.airgap_btn.config(state=state)
        self.stop_btn.config(state="normal" if flag else "disabled")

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
        self._log(f"--- {label}: lines {self.valves} ---")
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
