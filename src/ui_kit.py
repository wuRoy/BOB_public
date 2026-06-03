# ui_kit.py
# Shared Apple-style touch toolkit for the BOB GUIs (step_mode / clean_mode).
#
# Goals:
#   - Phone / tablet friendly: large tap targets, generous spacing, layouts that
#     reflow between side-by-side (landscape / laptop) and stacked (portrait /
#     phone) without anything getting clipped.
#   - Apple look: SF system font, iOS system colours, rounded "pill" buttons,
#     grouped light-grey background with white cards.
#
# This module is pure UI — it has no dependency on the pump/ops code, so it can
# be imported from anywhere and unit-constructed without hardware attached.

import platform
import tkinter as tk
from tkinter import font as tkfont


# ============================================================================
# Palette — Apple system colours (light mode)
# ============================================================================
COLORS = {
    "bg":            "#F2F2F7",   # systemGroupedBackground
    "card":          "#FFFFFF",   # secondary grouped background (cards)
    "hairline":      "#E5E5EA",   # separators / borders
    "field":         "#EFEFF4",   # inset value field
    "label":         "#1C1C1E",   # primary text
    "secondary":     "#8A8A8E",   # secondary text
    "blue":          "#007AFF",   # systemBlue (accent)
    "blue_press":    "#0063CC",
    "green":         "#34C759",   # systemGreen (go / confirm)
    "green_press":   "#28A745",
    "red":           "#FF3B30",   # systemRed (stop / destructive)
    "red_press":     "#D70015",
    "gray":          "#8E8E93",   # systemGray (neutral button)
    "gray_press":    "#6D6D72",
    "disabled":      "#D1D1D6",   # systemGray4 fill when disabled
    "disabled_fg":   "#8E8E93",
}

# Layout breakpoint: at or above this width we lay panels out side-by-side;
# below it (phone / tablet-portrait) we stack them and allow vertical scroll.
WIDE_BREAKPOINT = 820


# ============================================================================
# Fonts — SF on macOS, the Pi's default sans elsewhere, scaled to the screen
# ============================================================================
def make_fonts(root):
    """Return a dict of named fonts sized for the current screen.

    Touch screens vary a lot in pixel density, so we scale off the larger
    screen dimension and clamp to a sensible range.
    """
    system = platform.system()
    if system == "Darwin":
        family = "SF Pro Text"
        mono = "SF Mono"
    else:
        family = "DejaVu Sans"      # ships with Raspberry Pi OS
        mono = "DejaVu Sans Mono"

    # Fall back gracefully if the preferred family is missing.
    available = set(tkfont.families(root))
    if family not in available:
        family = "Helvetica"
    if mono not in available:
        mono = "Courier"

    long_edge = max(root.winfo_screenwidth(), root.winfo_screenheight())
    scale = min(1.5, max(0.95, long_edge / 1280))
    s = lambda px: int(round(px * scale))

    return {
        "scale":   scale,
        "title":   tkfont.Font(root=root, family=family, size=s(30), weight="bold"),
        "h1":      tkfont.Font(root=root, family=family, size=s(22), weight="bold"),
        "h2":      tkfont.Font(root=root, family=family, size=s(17), weight="bold"),
        "body":    tkfont.Font(root=root, family=family, size=s(15)),
        "small":   tkfont.Font(root=root, family=family, size=s(13)),
        "value":   tkfont.Font(root=root, family=family, size=s(17), weight="bold"),
        "btn":     tkfont.Font(root=root, family=family, size=s(18), weight="bold"),
        "btn_lg":  tkfont.Font(root=root, family=family, size=s(24), weight="bold"),
        "mono":    tkfont.Font(root=root, family=mono, size=s(13)),
        "numpad":  tkfont.Font(root=root, family=family, size=s(26), weight="bold"),
    }


# ============================================================================
# RoundedButton — a canvas-drawn iOS-style pill button
# ============================================================================
class RoundedButton(tk.Canvas):
    """Flat, rounded, touch-sized button drawn on a Canvas.

    Supports the small slice of the tk.Button API the apps actually use:
    a ``command`` callback and ``set_enabled()`` to toggle the disabled look.
    """

    def __init__(self, parent, text="", command=None, *,
                 fill="#007AFF", press_fill=None, fg="#FFFFFF",
                 font=None, radius=18, height=58, container_bg=None):
        container_bg = container_bg or parent.cget("bg")
        super().__init__(parent, highlightthickness=0, bd=0,
                         bg=container_bg, height=height)
        self.command = command
        self._fill = fill
        self._press = press_fill or fill
        self._fg = fg
        self._text = text
        self._font = font
        self._radius = radius
        self._enabled = True
        self._pressed = False

        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    # -- drawing -------------------------------------------------------------
    def _round_rect(self, x1, y1, x2, y2, r, **kw):
        # Smooth polygon trick: duplicate the corner points so smoothing rounds
        # them into arcs while the straight edges stay straight.
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
               x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
               x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.create_polygon(pts, smooth=True, **kw)

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1 or h <= 1:
            return
        r = min(self._radius, h // 2, w // 2)
        if not self._enabled:
            fill, fg = COLORS["disabled"], COLORS["disabled_fg"]
        elif self._pressed:
            fill, fg = self._press, self._fg
        else:
            fill, fg = self._fill, self._fg
        self._round_rect(1, 1, w - 1, h - 1, r, fill=fill, outline=fill)
        self.create_text(w // 2, h // 2, text=self._text, fill=fg, font=self._font)

    # -- interaction ---------------------------------------------------------
    def _on_press(self, _e):
        if not self._enabled:
            return
        self._pressed = True
        self._draw()

    def _on_release(self, e):
        if not self._enabled:
            return
        was_inside = 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height()
        self._pressed = False
        self._draw()
        if was_inside and self.command:
            self.command()

    # -- public API ----------------------------------------------------------
    def set_enabled(self, flag):
        self._enabled = bool(flag)
        self._pressed = False
        self._draw()

    def set_text(self, text):
        self._text = text
        self._draw()


# ============================================================================
# Card — a white rounded panel that hosts grouped content
# ============================================================================
class Card(tk.Frame):
    """White padded container with a hairline border, à la grouped table cells."""

    def __init__(self, parent, padding=16, **kw):
        super().__init__(parent, bg=COLORS["card"],
                         highlightbackground=COLORS["hairline"],
                         highlightthickness=1, bd=0, **kw)
        self.inner = tk.Frame(self, bg=COLORS["card"])
        self.inner.pack(fill="both", expand=True, padx=padding, pady=padding)


# ============================================================================
# ScrollFrame — vertically scrollable content that still fills when it's short
# ============================================================================
class ScrollFrame(tk.Frame):
    """A scrollable area. Add widgets to ``.body``.

    When the content is taller than the viewport (phone / portrait) it scrolls
    via drag or wheel; when it's shorter (laptop / landscape) the body is
    stretched to fill so grid weights can expand things like the status log.
    """

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=COLORS["bg"], **kw)
        self.canvas = tk.Canvas(self, bg=COLORS["bg"], highlightthickness=0, bd=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar = tk.Scrollbar(self, orient="vertical",
                                      command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._on_scroll)

        self.body = tk.Frame(self.canvas, bg=COLORS["bg"])
        self._win = self.canvas.create_window((0, 0), window=self.body, anchor="nw")

        self.canvas.bind("<Configure>", self._fit)
        self.body.bind("<Configure>", lambda _e: self._fit())

        # Wheel (desktop) + drag-to-scroll (touch) on empty areas.
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind_all(seq, self._on_wheel)
        self.canvas.bind("<ButtonPress-1>", lambda e: self.canvas.scan_mark(e.x, e.y))
        self.canvas.bind("<B1-Motion>",
                         lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1))

    def _fit(self, _e=None):
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        req = self.body.winfo_reqheight()
        # Match width to the canvas; stretch height to fill when content is short.
        self.canvas.itemconfigure(self._win, width=cw, height=max(req, ch))
        self.canvas.configure(scrollregion=(0, 0, cw, max(req, ch)))

    def _on_scroll(self, lo, hi):
        # Only show the scrollbar when there's something to scroll.
        if float(lo) <= 0.0 and float(hi) >= 1.0:
            self.scrollbar.pack_forget()
        else:
            self.scrollbar.pack(side="right", fill="y")
        self.scrollbar.set(lo, hi)

    def _on_wheel(self, e):
        if e.num == 4:
            self.canvas.yview_scroll(-1, "units")
        elif e.num == 5:
            self.canvas.yview_scroll(1, "units")
        else:
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")


# ============================================================================
# Header — large iOS-style title bar
# ============================================================================
def make_header(parent, fonts, title, subtitle=""):
    bar = tk.Frame(parent, bg=COLORS["card"],
                   highlightbackground=COLORS["hairline"], highlightthickness=1)
    inner = tk.Frame(bar, bg=COLORS["card"])
    inner.pack(fill="x", padx=22, pady=(14, 14))
    tk.Label(inner, text=title, bg=COLORS["card"], fg=COLORS["label"],
             font=fonts["title"], anchor="w").pack(fill="x")
    if subtitle:
        tk.Label(inner, text=subtitle, bg=COLORS["card"], fg=COLORS["secondary"],
                 font=fonts["small"], anchor="w").pack(fill="x", pady=(2, 0))
    return bar


# ============================================================================
# Value pill — an inset rounded field that shows a parameter's current value
# ============================================================================
def value_pill(parent, fonts, textvariable=None, text="", width=8):
    return tk.Label(parent, textvariable=textvariable, text=text,
                    font=fonts["value"], bg=COLORS["field"], fg=COLORS["label"],
                    width=width, anchor="center", padx=10, pady=8)


# ============================================================================
# Touch dialogs (Apple-styled, no physical keyboard required)
# ============================================================================
class NumpadDialog(tk.Toplevel):
    """Large on-screen numpad; returns an int via the ``on_ok`` callback.

    Same call signature as the original in misc_ops so it's a drop-in
    replacement: ``NumpadDialog(parent, title, default, unit, on_ok)``.
    """

    def __init__(self, parent, title, default="0", unit="", on_ok=None):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=COLORS["bg"])
        self.attributes("-topmost", True)
        self.grab_set()
        self.resizable(False, False)
        self.on_ok = on_ok
        self._fonts = getattr(parent, "fonts", None) or make_fonts(self)
        f = self._fonts

        wrap = tk.Frame(self, bg=COLORS["bg"])
        wrap.pack(fill="both", expand=True, padx=18, pady=18)

        tk.Label(wrap, text=title, bg=COLORS["bg"], fg=COLORS["label"],
                 font=f["h2"], anchor="w").grid(row=0, column=0, columnspan=4,
                                                sticky="w", pady=(0, 10))

        self.var = tk.StringVar(value=str(default))
        disp = tk.Label(wrap, textvariable=self.var, bg=COLORS["card"],
                        fg=COLORS["label"], font=f["title"], anchor="e",
                        padx=16, pady=14, width=7,
                        highlightbackground=COLORS["hairline"], highlightthickness=1)
        disp.grid(row=1, column=0, columnspan=3, sticky="nsew", pady=(0, 12))
        tk.Label(wrap, text=unit, bg=COLORS["bg"], fg=COLORS["secondary"],
                 font=f["h2"]).grid(row=1, column=3, sticky="w", padx=(12, 0))

        def pad(text, r, c, cmd, fill=COLORS["card"], fg=COLORS["label"],
                press=COLORS["field"], cspan=1):
            b = RoundedButton(wrap, text=text, command=cmd, fill=fill, fg=fg,
                              press_fill=press, font=f["numpad"], height=64,
                              radius=16, container_bg=COLORS["bg"])
            b.grid(row=r, column=c, columnspan=cspan, sticky="nsew", padx=5, pady=5)
            return b

        keys = [("7", "8", "9"), ("4", "5", "6"), ("1", "2", "3")]
        for r, row in enumerate(keys, start=2):
            for c, key in enumerate(row):
                pad(key, r, c, lambda k=key: self._press(k))
        pad("C", 5, 0, lambda: self.var.set(""))
        pad("0", 5, 1, lambda: self._press("0"))
        pad("⌫", 5, 2, self._backspace)

        # Right column: −10 / +10 nudges and OK, stacked.
        pad("−", 2, 3, lambda: self._inc(-10), fill=COLORS["gray"], fg="white",
            press=COLORS["gray_press"])
        pad("+", 3, 3, lambda: self._inc(10), fill=COLORS["gray"], fg="white",
            press=COLORS["gray_press"])
        ok = RoundedButton(wrap, text="OK", command=self._submit,
                           fill=COLORS["green"], press_fill=COLORS["green_press"],
                           fg="white", font=f["btn"], height=64, radius=16,
                           container_bg=COLORS["bg"])
        ok.grid(row=4, column=3, rowspan=2, sticky="nsew", padx=5, pady=5)

        RoundedButton(wrap, text="Cancel", command=self.destroy,
                      fill=COLORS["card"], press_fill=COLORS["field"],
                      fg=COLORS["red"], font=f["btn"], height=58, radius=16,
                      container_bg=COLORS["bg"])\
            .grid(row=6, column=0, columnspan=4, sticky="nsew", padx=5, pady=(10, 0))

        for r in range(2, 6):
            wrap.rowconfigure(r, weight=1)
        for c in range(4):
            wrap.columnconfigure(c, weight=1)

        self._center(parent)

    def _center(self, parent):
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        try:
            x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
        except Exception:
            x = (self.winfo_screenwidth() - w) // 2
            y = (self.winfo_screenheight() - h) // 3
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _press(self, key):
        self.var.set((self.var.get() or "") + key)

    def _backspace(self):
        self.var.set(self.var.get()[:-1])

    def _inc(self, delta):
        try:
            self.var.set(str(max(0, int(self.var.get() or "0") + delta)))
        except ValueError:
            pass

    def _submit(self):
        try:
            value = int(self.var.get())
        except ValueError:
            self.var.set("0")
            return
        if self.on_ok:
            self.on_ok(value)
        self.destroy()


class ValvePicker(tk.Toplevel):
    """Tap-to-toggle valve grid with All / None; returns a sorted list.

    Drop-in for the misc_ops version:
    ``ValvePicker(parent, title, valves, default, on_ok)``.
    """

    def __init__(self, parent, title, valves, default=None, on_ok=None):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=COLORS["bg"])
        self.attributes("-topmost", True)
        self.grab_set()
        self.resizable(False, False)
        self.on_ok = on_ok
        self.valves = list(valves)
        self.selected = set(default or [])
        self._fonts = getattr(parent, "fonts", None) or make_fonts(self)
        f = self._fonts
        self._buttons = {}

        wrap = tk.Frame(self, bg=COLORS["bg"])
        wrap.pack(fill="both", expand=True, padx=18, pady=18)

        tk.Label(wrap, text=title, bg=COLORS["bg"], fg=COLORS["label"],
                 font=f["h2"], anchor="w").pack(fill="x", pady=(0, 10))

        grid = tk.Frame(wrap, bg=COLORS["bg"])
        grid.pack(fill="both", expand=True)
        cols = 4
        for i, v in enumerate(self.valves):
            r, c = divmod(i, cols)
            b = RoundedButton(grid, text=str(v),
                              command=lambda vv=v: self._toggle(vv),
                              font=f["btn_lg"], height=74, radius=18,
                              container_bg=COLORS["bg"])
            b.grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
            self._buttons[v] = b
        for c in range(cols):
            grid.columnconfigure(c, weight=1)
        for r in range((len(self.valves) + cols - 1) // cols):
            grid.rowconfigure(r, weight=1)
        self._refresh()

        row2 = tk.Frame(wrap, bg=COLORS["bg"])
        row2.pack(fill="x", pady=(12, 0))
        RoundedButton(row2, text="All", command=self._all, fill=COLORS["card"],
                      press_fill=COLORS["field"], fg=COLORS["blue"],
                      font=f["btn"], height=54, container_bg=COLORS["bg"])\
            .pack(side="left", expand=True, fill="x", padx=(0, 6))
        RoundedButton(row2, text="None", command=self._none, fill=COLORS["card"],
                      press_fill=COLORS["field"], fg=COLORS["blue"],
                      font=f["btn"], height=54, container_bg=COLORS["bg"])\
            .pack(side="left", expand=True, fill="x", padx=(6, 0))

        row3 = tk.Frame(wrap, bg=COLORS["bg"])
        row3.pack(fill="x", pady=(10, 0))
        RoundedButton(row3, text="Cancel", command=self.destroy,
                      fill=COLORS["card"], press_fill=COLORS["field"],
                      fg=COLORS["red"], font=f["btn"], height=58,
                      container_bg=COLORS["bg"])\
            .pack(side="left", expand=True, fill="x", padx=(0, 6))
        RoundedButton(row3, text="Done", command=self._done, fill=COLORS["green"],
                      press_fill=COLORS["green_press"], fg="white",
                      font=f["btn"], height=58, container_bg=COLORS["bg"])\
            .pack(side="left", expand=True, fill="x", padx=(6, 0))

    def _toggle(self, v):
        self.selected.discard(v) if v in self.selected else self.selected.add(v)
        self._refresh()

    def _refresh(self):
        for v, b in self._buttons.items():
            if v in self.selected:
                b._fill, b._press, b._fg = COLORS["blue"], COLORS["blue_press"], "white"
            else:
                b._fill, b._press, b._fg = COLORS["card"], COLORS["field"], COLORS["label"]
            b._draw()

    def _all(self):
        self.selected = set(self.valves)
        self._refresh()

    def _none(self):
        self.selected = set()
        self._refresh()

    def _done(self):
        if self.on_ok:
            self.on_ok(sorted(self.selected))
        self.destroy()
