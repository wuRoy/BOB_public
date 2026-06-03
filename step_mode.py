# step_mode.py
# Step-by-step (manual amino-acid) synthesis GUI.
#
# Workflow per cycle:
#   1) User manually adds the next amino acid solution to the reaction vessel.
#   2) User presses "Start Cycle".
#   3) Machine dispenses DIPEA, HBTU, DMF -> coupling wait -> wash -> deprotect
#      -> wash. Status panel shows progress.
#   4) Step counter advances; user adds the next amino acid and repeats.

import sys
import time
import platform
import threading
import tkinter as tk
from tkinter import messagebox
from concurrent.futures import ThreadPoolExecutor

try:
    from src.ops import initiation, step_cycle, StepCycleAborted
    from src.utils import send_command
    from src.misc_ops import NumpadDialog
except Exception:
    from ops import initiation, step_cycle, StepCycleAborted
    from utils import send_command
    from misc_ops import NumpadDialog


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
        self.step_no = 0
        self.busy = False
        self.stop_event = threading.Event()
        self.pool = ThreadPoolExecutor(max_workers=1)

        self._build_ui()
        self._log("Ready. Add the first amino acid, then press Start Cycle.")

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self):
        # Header
        header = tk.Frame(self, bg="#0078d4", height=80)
        header.pack(fill="x")
        tk.Label(header, text="Step-by-Step Synthesis",
                 bg="#0078d4", fg="white", font=self.F_HUGE)\
            .place(relx=0.5, rely=0.5, anchor="center")

        body = tk.Frame(self, bg="#ffffff")
        body.pack(fill="both", expand=True, padx=16, pady=12)

        # Left: parameter grid
        left = tk.Frame(body, bg="#ffffff")
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))

        tk.Label(left, text="Parameters", font=self.F_BIG,
                 bg="#ffffff", fg="black").pack(anchor="w", pady=(0, 6))

        self._param_labels = {}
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

        # Right: status + controls
        right = tk.Frame(body, bg="#ffffff")
        right.pack(side="right", fill="both", expand=True)

        # Step counter
        step_frame = tk.Frame(right, bg="#ffffff")
        step_frame.pack(fill="x", pady=(0, 8))
        tk.Label(step_frame, text="Next amino acid:",
                 font=self.F_BIG, bg="#ffffff", fg="black").pack(side="left")
        self.step_lbl = tk.Label(step_frame, text=f"#{self.step_no + 1}",
                                 font=self.F_HUGE, bg="#ffffff", fg="#0078d4")
        self.step_lbl.pack(side="left", padx=(8, 0))
        tk.Button(step_frame, text="Reset count", font=self.F_STD,
                  bg="#6c757d", fg="white", bd=0,
                  activebackground="#5a6268",
                  command=self._reset_step).pack(side="right")

        # Big Start button
        self.start_btn = tk.Button(
            right, text="START CYCLE", font=self.F_HUGE,
            bg="#28a745", fg="white", bd=0,
            activebackground="#218838",
            command=self._on_start,
        )
        self.start_btn.pack(fill="x", ipady=24, pady=(0, 8))

        # Secondary controls
        sec = tk.Frame(right, bg="#ffffff")
        sec.pack(fill="x", pady=(0, 8))
        self.stop_btn = tk.Button(
            sec, text="Stop", font=self.F_BIG,
            bg="#dc3545", fg="white", bd=0,
            activebackground="#c82333",
            command=self._on_stop, state="disabled",
        )
        self.stop_btn.pack(side="left", expand=True, fill="x",
                           padx=(0, 4), ipady=10)
        tk.Button(sec, text="Init Pump", font=self.F_BIG,
                  bg="#0078d4", fg="white", bd=0,
                  activebackground="#005a9e",
                  command=self._on_init)\
            .pack(side="left", expand=True, fill="x",
                  padx=(4, 4), ipady=10)
        tk.Button(sec, text="Quit", font=self.F_BIG,
                  bg="#6c757d", fg="white", bd=0,
                  activebackground="#5a6268",
                  command=self._quit)\
            .pack(side="left", expand=True, fill="x",
                  padx=(4, 0), ipady=10)

        # Status log
        tk.Label(right, text="Status", font=self.F_BIG,
                 bg="#ffffff", fg="black", anchor="w")\
            .pack(fill="x", pady=(8, 4))
        self.log = tk.Text(right, font=self.F_MONO, height=14,
                           wrap="word", bg="#fafafa")
        self.log.pack(fill="both", expand=True)
        sb = tk.Scrollbar(self.log, command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)

    # ------------------------------------------------------------------
    # Param editing
    # ------------------------------------------------------------------
    def _edit_param(self, key, label, unit):
        def apply(v):
            self.params[key] = int(v)
            self._param_labels[key].config(text=str(v))
        NumpadDialog(self, f"Set {label}",
                     default=str(self.params[key]), unit=unit, on_ok=apply)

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
        self.start_btn.config(state="disabled" if flag else "normal")
        self.stop_btn.config(state="normal" if flag else "disabled")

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
