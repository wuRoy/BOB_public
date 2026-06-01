# main.py
import sys
import time
import tkinter as tk
from tkinter import messagebox
from concurrent.futures import ThreadPoolExecutor

# ---- Try both src.* and local imports ----
try:
    from src.ops import initiation
except Exception:
    from ops import initiation

try:
    from src.utils import send_command, wait_for_completion, calculate_steps
except Exception:
    from utils import send_command, wait_for_completion, calculate_steps


class TouchApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Peptide Touch (Tk)")
        self.configure(bg="white")

        # Fullscreen kiosk
        self.attributes("-fullscreen", True)
        self.bind("<Escape>", self._toggle_fullscreen)  # toggle fullscreen
        self.bind("<Control-q>", lambda e: self._quit())

        # Thread pool for background tasks
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.busy = False

        # Styles
        self.btn_style = {
            "font": ("Arial", 28),
            "bg": "#f2f2f2",
            "activebackground": "#e6e6e6",
            "relief": "raised",
            "bd": 2,
            "height": 2,
            "width": 12,
        }

        # Layout
        outer = tk.Frame(self, bg="white")
        outer.pack(fill="both", expand=True, padx=20, pady=20)

        grid = tk.Frame(outer, bg="white")
        grid.pack(fill="both", expand=False)

        self.btn_init = tk.Button(grid, text="Initiation", command=self.on_initiation, **self.btn_style)
        self.btn_stop = tk.Button(grid, text="Stop", command=self.on_stop, **self.btn_style)
        self.btn_quit = tk.Button(grid, text="Quit", command=self._quit, **self.btn_style)

        self.btn_init.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")
        self.btn_stop.grid(row=0, column=1, padx=16, pady=16, sticky="nsew")
        self.btn_quit.grid(row=1, column=0, columnspan=2, padx=16, pady=16, sticky="nsew")

        for c in range(2):
            grid.columnconfigure(c, weight=1)
        for r in range(2):
            grid.rowconfigure(r, weight=1)

        # Log area
        log_frame = tk.Frame(outer, bg="white")
        log_frame.pack(fill="both", expand=True, pady=(20, 0))

        lbl = tk.Label(log_frame, text="Log", bg="white", anchor="w", font=("Arial", 16))
        lbl.pack(fill="x")

        self.txt = tk.Text(log_frame, font=("Consolas", 14), height=12, wrap="word", bg="#fafafa")
        self.txt.pack(fill="both", expand=True)
        self.scroll = tk.Scrollbar(self.txt, command=self.txt.yview)
        self.txt.configure(yscrollcommand=self.scroll.set)

        self._log("Ready.")

    # ---- Utilities ----
    def _toggle_fullscreen(self, _evt=None):
        self.attributes("-fullscreen", not self.attributes("-fullscreen"))

    def _quit(self):
        self.destroy()
        sys.exit(0)

    def _log(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        self.txt.insert("end", f"[{ts}] {msg}\n")
        self.txt.see("end")

    def _set_busy(self, flag: bool):
        self.busy = flag
        state = "disabled" if flag else "normal"
        self.btn_init.config(state=state)
        self.btn_stop.config(state="normal")  # keep STOP enabled

    # ---- Button callbacks ----
    def on_initiation(self):
        if self.busy:
            self._log("Busy… please wait.")
            return
        self._set_busy(True)
        self._log("Starting Initiation…")
        self.pool.submit(self._job_initiation)

    def on_stop(self):
        try:
            # Adjust stop command to your pump if needed
            send_command("/1T\r")
            self._log("Stop command sent.")
        except Exception as e:
            self._log(f"Stop error: {e}")
            messagebox.showerror("Stop Error", str(e))

    # ---- Jobs (run in background thread) ----
    def _job_initiation(self):
        try:
            initiation()  # your ops.initiation()
            self.after(0, lambda: self._log("Initiation completed."))
        except Exception as e:
            self.after(0, lambda: (self._log(f"Initiation error: {e}"),
                                   messagebox.showerror("Initiation Error", str(e))))
        finally:
            self.after(0, lambda: self._set_busy(False))


if __name__ == "__main__":
    TouchApp().mainloop()