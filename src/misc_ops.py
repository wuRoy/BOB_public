# cleaning_app.py
import sys, time, platform
import tkinter as tk
from tkinter import messagebox
from collections import deque
from concurrent.futures import ThreadPoolExecutor

# ---- Import your ops/utils (supports src.* or local) ----
try:
    from src.utils import send_command, wait_for_completion, calculate_steps
    from src.ops import initiation, wash_tubing, purge, add_air_gap
except Exception:
    from utils import send_command, wait_for_completion, calculate_steps
    from ops import initiation, wash_tubing, purge, add_air_gap


# ======================= Touch dialogs (no keyboard) =======================
class NumpadDialog(tk.Toplevel):
    """Large on-screen numpad; returns int via callback."""
    def __init__(self, parent, title, default="0", unit="", on_ok=None):
        super().__init__(parent)
        self.title(title)
        self.configure(bg="#ffffff")
        self.attributes("-topmost", True)
        self.grab_set()
        self.resizable(False, False)
        self.on_ok = on_ok

        big = ("Helvetica", 30, "bold")
        med = ("Helvetica", 22, "bold")

        top = tk.Frame(self, bg="#ffffff")
        top.pack(fill="both", expand=True, padx=14, pady=14)

        self.var = tk.StringVar(value=str(default))
        disp = tk.Label(top, textvariable=self.var, bg="#e9ecef", fg="black",
                        font=big, width=8, height=2)
        disp.grid(row=0, column=0, columnspan=3, sticky="nsew", pady=(0, 10))
        tk.Label(top, text=unit, bg="#ffffff", fg="black", font=med)\
            .grid(row=0, column=3, sticky="w", padx=(10, 0))

        keys = [("7","8","9"), ("4","5","6"), ("1","2","3"), ("C","0","⌫")]
        for r, row in enumerate(keys, start=1):
            for c, key in enumerate(row):
                tk.Button(top, text=key, font=big, bg="#0078d4", fg="white",
                          activebackground="#005a9e", bd=0,
                          command=lambda k=key: self._press(k))\
                    .grid(row=r, column=c, sticky="nsew", padx=6, pady=6, ipadx=8, ipady=8)

        ok = tk.Button(top, text="OK", font=big, bg="#28a745", fg="white",
                       activebackground="#218838", bd=0, command=self._submit)
        ok.grid(row=2, column=3, rowspan=2, sticky="nsew", padx=6, pady=6)

        cancel = tk.Button(top, text="Cancel", font=med, bg="#dc3545", fg="white",
                           activebackground="#c82333", bd=0, command=self.destroy)
        cancel.grid(row=4, column=0, columnspan=2, sticky="nsew", padx=6, pady=6)

        plus = tk.Button(top, text="+", font=big, bg="#6c757d", fg="white",
                         activebackground="#5a6268", bd=0,
                         command=lambda: self._inc(10))
        minus = tk.Button(top, text="−", font=big, bg="#6c757d", fg="white",
                          activebackground="#5a6268", bd=0,
                          command=lambda: self._inc(-10))
        plus.grid(row=4, column=2, sticky="nsew", padx=6, pady=6)
        minus.grid(row=4, column=3, sticky="nsew", padx=6, pady=6)

        for r in range(5):
            top.rowconfigure(r, weight=1)
        for c in range(4):
            top.columnconfigure(c, weight=1)

        self.update_idletasks()
        x = (self.winfo_screenwidth()-self.winfo_width())//2
        y = (self.winfo_screenheight()-self.winfo_height())//3
        self.geometry(f"+{x}+{y}")

    def _press(self, key):
        s = self.var.get()
        if key == "C":
            self.var.set("")
        elif key == "⌫":
            self.var.set(s[:-1])
        else:
            self.var.set(s + key)

    def _inc(self, delta):
        s = self.var.get() or "0"
        try:
            self.var.set(str(max(0, int(s) + delta)))
        except Exception:
            pass

    def _submit(self):
        try:
            value = int(self.var.get())
            if self.on_ok:
                self.on_ok(value)
            self.destroy()
        except Exception as e:
            messagebox.showerror("Invalid number", str(e), parent=self)


class ValvePicker(tk.Toplevel):
    """Tap-to-toggle valve buttons, plus All/None; returns list via callback."""
    def __init__(self, parent, title, valves, default=None, on_ok=None):
        super().__init__(parent)
        self.title(title)
        self.configure(bg="#ffffff")
        self.grab_set()
        self.resizable(False, False)
        self.on_ok = on_ok
        self.valves = list(valves)
        self.selected = set(default or [])
        big = ("Helvetica", 26, "bold")

        outer = tk.Frame(self, bg="#ffffff")
        outer.pack(fill="both", expand=True, padx=16, pady=16)

        grid = tk.Frame(outer, bg="#ffffff")
        grid.pack()
        cols = 4
        for i, v in enumerate(self.valves):
            r, c = divmod(i, cols)
            b = tk.Button(grid, text=str(v), font=big, width=4, height=2, bd=1,
                          bg="#0078d4", fg="white",
                          activebackground="#005a9e",
                          command=lambda vv=v: self._toggle(vv))
            b.grid(row=r, column=c, padx=10, pady=10, sticky="nsew")
            b._valve = v
        for i in range(cols):
            grid.columnconfigure(i, weight=1)
        self._grid = grid
        self._refresh_colors()

        # All/None
        row2 = tk.Frame(outer, bg="#ffffff")
        row2.pack(fill="x", pady=(12,0))
        tk.Button(row2, text="All", font=big, bg="#0078d4", fg="white", bd=0,
                  activebackground="#005a9e", command=self._all)\
            .pack(side="left", expand=True, fill="x", padx=6)
        tk.Button(row2, text="None", font=big, bg="#6c757d", fg="white", bd=0,
                  activebackground="#5a6268", command=self._none)\
            .pack(side="left", expand=True, fill="x", padx=6)

        # Cancel/OK
        row3 = tk.Frame(outer, bg="#ffffff")
        row3.pack(fill="x", pady=(12,0))
        tk.Button(row3, text="Cancel", font=big, bg="#dc3545", fg="white", bd=0,
                  activebackground="#c82333", command=self.destroy)\
            .pack(side="left", expand=True, fill="x", padx=6)
        tk.Button(row3, text="OK", font=big, bg="#28a745", fg="white", bd=0,
                  activebackground="#218838",
                  command=lambda: (self.on_ok and self.on_ok(sorted(self.selected)), self.destroy()))\
            .pack(side="left", expand=True, fill="x", padx=6)

    def _toggle(self, v):
        if v in self.selected: self.selected.remove(v)
        else: self.selected.add(v)
        self._refresh_colors()

    def _refresh_colors(self):
        for child in self._grid.winfo_children():
            v = child._valve
            if v in self.selected:
                child.configure(bg="#28a745", fg="white", activebackground="#218838")
            else:
                child.configure(bg="#0078d4", fg="white", activebackground="#005a9e")

    def _all(self):
        self.selected = set(self.valves); self._refresh_colors()

    def _none(self):
        self.selected = set(); self._refresh_colors()


# ======================= Screens =======================
class AirGapScreen(tk.Frame):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.configure(bg="#ffffff")

        # Header
        header = tk.Frame(self, bg="#0078d4", height=100)
        header.pack(fill="x", padx=10, pady=(10, 10))
        tk.Label(header, text="Add Air Gap", bg="#0078d4", fg="white", font=app.F_HUGE)\
            .place(relx=0.5, rely=0.5, anchor="center")

        # Intro
        tk.Label(self,
                 text="Adds an air gap to push remaining reagents.\nSelect valves and specify air-gap volume.",
                 bg="#ffffff", fg="black", font=app.F_STD)\
            .pack(pady=(4, 8))

        self.valves = [6]
        self.volume = 5000

        # Valve picker
        vf = tk.Frame(self, bg="#ffffff")
        vf.pack(pady=10)
        tk.Button(vf, text="Select Valves", font=app.F_BIG, bg="#0078d4", fg="white", bd=0,
                  activebackground="#005a9e",
                  command=lambda: ValvePicker(self, "Select Valves",
                                              valves=[1,3,4,5,6,7,8,9,10,11,12],
                                              default=self.valves,
                                              on_ok=lambda v:(setattr(self, "valves", v),
                                                              v_lbl.config(text=str(v)))))\
            .pack(side="left", padx=(0,10))
        v_lbl = tk.Label(vf, text=str(self.valves), font=app.F_BIG, bg="#e9ecef", fg="black")
        v_lbl.pack(side="left")

        # Volume picker
        line = tk.Frame(self, bg="#ffffff")
        line.pack(pady=10)
        tk.Label(line, text="Air-gap volume (µL):", font=app.F_BIG, bg="#ffffff", fg="black")\
            .pack(side="left", padx=(0,10))
        vol_lbl = tk.Label(line, text=str(self.volume), font=app.F_BIG, bg="#e9ecef", fg="black", width=10)
        vol_lbl.pack(side="left")
        tk.Button(self, text="Set Volume", font=app.F_BIG, bg="#6c757d", fg="white", bd=0,
                  activebackground="#5a6268",
                  command=lambda: NumpadDialog(self, "Set Air-gap Volume",
                                               default=str(self.volume), unit="µL",
                                               on_ok=lambda v:(setattr(self, "volume", v),
                                                               vol_lbl.config(text=str(v)))))\
            .pack(pady=(4,10))

        # Actions (+ status label)
        actions = tk.Frame(self, bg="#ffffff")
        actions.pack(fill="x", padx=10, pady=(10,20))
        self.status = tk.Label(actions, text="", font=self.app.F_STD, bg="#ffffff", fg="black")
        tk.Button(actions, text="Run", font=app.F_BIG, bg="#28a745", fg="white", bd=0,
                  activebackground="#218838",
                  command=self._run)\
            .pack(side="left", ipadx=30, ipady=10)
        self.status.pack(side="left", padx=16)
        tk.Button(actions, text="Back", font=app.F_BIG, bg="#6c757d", fg="white", bd=0,
                  activebackground="#5a6268", command=lambda: app.show_screen(HomeScreen))\
            .pack(side="right", ipadx=20, ipady=10)

    def _run(self):
        def task():
            for v in self.valves:
                add_air_gap(v, self.volume)
                wait_for_completion()
        self.app.run_job("Add Air Gap", task, status_label=self.status)


class WashTubingScreen(tk.Frame):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.configure(bg="#ffffff")

        # Header
        header = tk.Frame(self, bg="#0078d4", height=100)
        header.pack(fill="x", padx=10, pady=(10, 10))
        tk.Label(header, text="Wash Tubing", bg="#0078d4", fg="white", font=app.F_HUGE)\
            .place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(self,
                 text="Rinses selected tubing lines with DMF.\nPick valves, set volume (µL) and repeats.",
                 bg="#ffffff", fg="black", font=app.F_STD).pack(pady=(4,8))

        self.valves = [3,4,5,7,8,9,10,11,12]
        self.volume = 5000
        self.repeats = 3

        pane = tk.Frame(self, bg="#ffffff"); pane.pack(expand=True, fill="both", padx=16, pady=8)

        # Valve picker
        vf = tk.Frame(pane, bg="#ffffff"); vf.pack(pady=8)
        tk.Button(vf, text="Select Valves", font=app.F_BIG, bg="#0078d4", fg="white", bd=0,
                  activebackground="#005a9e",
                  command=lambda: ValvePicker(self, "Valves", valves=range(3,13),
                                              default=self.valves,
                                              on_ok=lambda v:(setattr(self, "valves", v), v_lbl.config(text=str(v)))))\
            .pack(side="left", padx=(0,10))
        v_lbl = tk.Label(vf, text=str(self.valves), font=app.F_BIG, bg="#e9ecef", fg="black"); v_lbl.pack(side="left")

        # Volume
        line1 = tk.Frame(pane, bg="#ffffff"); line1.pack(pady=8)
        tk.Label(line1, text="Volume (µL):", font=app.F_BIG, bg="#ffffff", fg="black").pack(side="left", padx=(0,10))
        vol_lbl = tk.Label(line1, text=str(self.volume), font=app.F_BIG, bg="#e9ecef", fg="black", width=10); vol_lbl.pack(side="left")
        tk.Button(pane, text="Set Volume", font=app.F_BIG, bg="#6c757d", fg="white", bd=0,
                  activebackground="#5a6268",
                  command=lambda: NumpadDialog(self, "Volume per wash", default=str(self.volume), unit="µL",
                                               on_ok=lambda v:(setattr(self, "volume", v), vol_lbl.config(text=str(v)))))\
            .pack(pady=(2,10))

        # Repeats
        line2 = tk.Frame(pane, bg="#ffffff"); line2.pack(pady=8)
        tk.Label(line2, text="Repeats:", font=app.F_BIG, bg="#ffffff", fg="black").pack(side="left", padx=(0,10))
        rep_lbl = tk.Label(line2, text=str(self.repeats), font=app.F_BIG, bg="#e9ecef", fg="black", width=10); rep_lbl.pack(side="left")
        tk.Button(pane, text="Set Repeats", font=app.F_BIG, bg="#6c757d", fg="white", bd=0,
                  activebackground="#5a6268",
                  command=lambda: NumpadDialog(self, "Repeats", default=str(self.repeats), unit="x",
                                               on_ok=lambda v:(setattr(self, "repeats", v), rep_lbl.config(text=str(v)))))\
            .pack(pady=(2,10))

        # Actions + status
        actions = tk.Frame(self, bg="#ffffff"); actions.pack(fill="x", padx=16, pady=(8,16))
        self.status = tk.Label(actions, text="", font=self.app.F_STD, bg="#ffffff", fg="black")
        tk.Button(actions, text="Run", font=app.F_BIG, bg="#28a745", fg="white", bd=0,
                  activebackground="#218838",
                  command=lambda: self.app.run_job("Wash Tubing",
                                                   lambda: wash_tubing(list(self.valves), int(self.repeats), int(self.volume)),
                                                   status_label=self.status))\
            .pack(side="left", ipadx=26, ipady=10)
        self.status.pack(side="left", padx=16)
        tk.Button(actions, text="Back", font=app.F_BIG, bg="#6c757d", fg="white", bd=0,
                  activebackground="#5a6268", command=lambda: self.app.show_screen(HomeScreen))\
            .pack(side="right", ipadx=22, ipady=10)


class PurgeScreen(tk.Frame):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.configure(bg="#ffffff")

        # Header
        header = tk.Frame(self, bg="#0078d4", height=100)
        header.pack(fill="x", padx=10, pady=(10, 10))
        tk.Label(header, text="Purge", bg="#0078d4", fg="white", font=app.F_HUGE)\
            .place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(self,
                 text="Primes each selected line with reagent, then washes syringe with DMF.\n"
                      "Pick valves, set reagent & DMF volumes and repeats.",
                 bg="#ffffff", fg="black", font=app.F_STD).pack(pady=(4,8))

        self.valves = [3,4,5,6,7,8,9,10,11]
        self.repeats = 3
        self.reagent_volume = 2500
        self.dmf_volume = 1000

        pane = tk.Frame(self, bg="#ffffff"); pane.pack(expand=True, fill="both", padx=16, pady=8)

        # Valves
        vf = tk.Frame(pane, bg="#ffffff"); vf.pack(pady=8)
        tk.Button(vf, text="Select Valves", font=app.F_BIG, bg="#0078d4", fg="white", bd=0,
                  activebackground="#005a9e",
                  command=lambda: ValvePicker(self, "Valves", valves=range(3,13),
                                              default=self.valves,
                                              on_ok=lambda v:(setattr(self, "valves", v), v_lbl.config(text=str(v)))))\
            .pack(side="left", padx=(0,10))
        v_lbl = tk.Label(vf, text=str(self.valves), font=app.F_BIG, bg="#e9ecef", fg="black"); v_lbl.pack(side="left")

        # Reagent vol
        line1 = tk.Frame(pane, bg="#ffffff"); line1.pack(pady=8)
        tk.Label(line1, text="Reagent vol (µL):", font=app.F_BIG, bg="#ffffff", fg="black").pack(side="left", padx=(0,10))
        r_lbl = tk.Label(line1, text=str(self.reagent_volume), font=app.F_BIG, bg="#e9ecef", fg="black", width=10); r_lbl.pack(side="left")
        tk.Button(pane, text="Set Reagent Volume", font=app.F_BIG, bg="#6c757d", fg="white", bd=0,
                  activebackground="#5a6268",
                  command=lambda: NumpadDialog(self, "Reagent volume", default=str(self.reagent_volume), unit="µL",
                                               on_ok=lambda v:(setattr(self, "reagent_volume", v), r_lbl.config(text=str(v)))))\
            .pack(pady=(2,10))

        # DMF vol
        line2 = tk.Frame(pane, bg="#ffffff"); line2.pack(pady=8)
        tk.Label(line2, text="DMF wash vol (µL):", font=app.F_BIG, bg="#ffffff", fg="black").pack(side="left", padx=(0,10))
        d_lbl = tk.Label(line2, text=str(self.dmf_volume), font=app.F_BIG, bg="#e9ecef", fg="black", width=10); d_lbl.pack(side="left")
        tk.Button(pane, text="Set DMF Volume", font=app.F_BIG, bg="#6c757d", fg="white", bd=0,
                  activebackground="#5a6268",
                  command=lambda: NumpadDialog(self, "DMF wash volume", default=str(self.dmf_volume), unit="µL",
                                               on_ok=lambda v:(setattr(self, "dmf_volume", v), d_lbl.config(text=str(v)))))\
            .pack(pady=(2,10))

        # Repeats
        line3 = tk.Frame(pane, bg="#ffffff"); line3.pack(pady=8)
        tk.Label(line3, text="Repeats:", font=app.F_BIG, bg="#ffffff", fg="black").pack(side="left", padx=(0,10))
        rep_lbl = tk.Label(line3, text=str(self.repeats), font=app.F_BIG, bg="#e9ecef", fg="black", width=10); rep_lbl.pack(side="left")
        tk.Button(pane, text="Set Repeats", font=app.F_BIG, bg="#6c757d", fg="white", bd=0,
                  activebackground="#5a6268",
                  command=lambda: NumpadDialog(self, "Repeats", default=str(self.repeats), unit="x",
                                               on_ok=lambda v:(setattr(self, "repeats", v), rep_lbl.config(text=str(v)))))\
            .pack(pady=(2,10))

        # Actions + status
        actions = tk.Frame(self, bg="#ffffff"); actions.pack(fill="x", padx=16, pady=(8,16))
        self.status = tk.Label(actions, text="", font=self.app.F_STD, bg="#ffffff", fg="black")
        tk.Button(actions, text="Run", font=app.F_BIG, bg="#28a745", fg="white", bd=0,
                  activebackground="#218838",
                  command=lambda: self.app.run_job("Purge",
                                                   lambda: purge(list(self.valves), int(self.repeats),
                                                                 int(self.reagent_volume), int(self.dmf_volume)),
                                                   status_label=self.status))\
            .pack(side="left", ipadx=26, ipady=10)
        self.status.pack(side="left", padx=16)
        tk.Button(actions, text="Back", font=app.F_BIG, bg="#6c757d", fg="white", bd=0,
                  activebackground="#5a6268", command=lambda: self.app.show_screen(HomeScreen))\
            .pack(side="right", ipadx=22, ipady=10)


# ======================= Home Screen =======================
class HomeScreen(tk.Frame):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.configure(bg="#ffffff")

        # Header
        header = tk.Frame(self, bg="#0078d4", height=90)
        header.pack(fill="x", padx=10, pady=(10, 10))
        tk.Label(header, text="Cleaning System", bg="#0078d4", fg="white", font=app.F_HUGE)\
            .place(relx=0.5, rely=0.5, anchor="center")

        # Tiles
        grid = tk.Frame(self, bg="#ffffff")
        grid.pack(expand=True, fill="both", padx=16, pady=16)

        def tile(text, cmd, color="#0078d4"):
            return tk.Button(grid, text=text, font=app.F_BIG, bg=color, fg="white", bd=0,
                             activebackground="#005a9e", command=cmd)

        b1 = tile("Initiation", lambda: app.run_job("Initiation", initiation, status_label=self._home_status))
        b2 = tile("Wash Tubing", lambda: app.show_screen(WashTubingScreen))
        b3 = tile("Purge", lambda: app.show_screen(PurgeScreen))
        b4 = tile("Add Air Gap", lambda: app.show_screen(AirGapScreen))

        for i, b in enumerate((b1,b2,b3,b4)):
            r, c = divmod(i,2)
            b.grid(row=r, column=c, padx=16, pady=16, sticky="nsew", ipadx=20, ipady=30)
        for r in range(2): grid.rowconfigure(r, weight=1)
        for c in range(2): grid.columnconfigure(c, weight=1)

        # A tiny status line for “Initiation” results on home
        self._home_status = tk.Label(self, text="", font=app.F_STD, bg="#ffffff", fg="black")
        self._home_status.pack(pady=(0,12))


# ======================= App shell =======================
class CleaningApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Cleaning System")
        self.attributes("-fullscreen", True)
        self.bind("<Escape>", self._toggle_fullscreen)

        base = ".SF NS Text" if platform.system()=="Darwin" else "Helvetica"
        self.F_HUGE = (base, 28, "bold")
        self.F_BIG  = (base, 22, "bold")
        self.F_STD  = (base, 16)

        self.pool = ThreadPoolExecutor(max_workers=1)
        self.busy = False
        self.recent = deque(maxlen=2)

        # Banner (still shows last two events)
        self.banner = tk.Frame(self, bg="#0078d4", height=80)
        self.banner.pack(fill="x")
        self.banner_lbl = tk.Label(self.banner, text="Ready", bg="#0078d4", fg="white",
                                   font=self.F_BIG)
        self.banner_lbl.place(relx=0.5, rely=0.5, anchor="center")

        # Screen container
        self.container = tk.Frame(self, bg="#ffffff")
        self.container.pack(fill="both", expand=True)
        self._current = None
        self.show_screen(HomeScreen)

    # ----- navigation -----
    def show_screen(self, ScreenCls):
        if self._current is not None:
            self._current.destroy()
        self._current = ScreenCls(self)
        self._current.pack(fill="both", expand=True)

    # ----- banner -----
    def _push_banner(self, msg):
        ts = time.strftime("%H:%M:%S")
        self.recent.appendleft(f"[{ts}] {msg}")
        self.banner_lbl.config(text="\n".join(self.recent))

    # ----- helper to set a small status label beside Run -----
    def _set_status(self, label_widget, text, color=None):
        if not label_widget:
            return
        label_widget.config(text=text)
        if color:
            label_widget.config(fg=color)

    # ----- job runner with per-action status label -----
    def run_job(self, label, fn, *args, status_label=None, **kwargs):
        if self.busy:
            self._push_banner("Busy…")
            self._set_status(status_label, "Busy…", "#6c757d")
            return
        self.busy = True
        self._push_banner(f"{label}…")
        self._set_status(status_label, "Running…", "#000000")

        def go():
            try:
                fn(*args, **kwargs)
                self.after(0, lambda: (self._push_banner(f"{label} done."),
                                       self._set_status(status_label, "Done", "#28a745")))
            except Exception as e:
                # show error beside the action (red) + in banner
                err = str(e)
                self.after(0, lambda: (self._push_banner(f"{label} error: {err}"),
                                       self._set_status(status_label, f"Error: {err}", "#dc3545")))
            finally:
                self.after(0, lambda: setattr(self, "busy", False))

        self.pool.submit(go)

    # ----- utils -----
    def _toggle_fullscreen(self, _=None):
        self.attributes("-fullscreen", not self.attributes("-fullscreen"))


if __name__ == "__main__":
    CleaningApp().mainloop()