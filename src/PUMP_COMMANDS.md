# Pump Command Reference & Porting Guide

This file explains the serial commands the software sends to the **Runze SY-03B**
syringe pump, and shows exactly which files to edit if you want to drive a
**different pump** (e.g. a Hamilton PSD) that uses a different command set.

> TL;DR — every pump-specific string lives in just two files:
> **`src/utils.py`** (framing, status codes, step resolution) and
> **`src/ops.py`** (the per-operation command strings). Nothing else talks to
> the pump directly.

---

## 1. Anatomy of a Runze command

All commands follow the same shape:

```
/1  <body>  R  \r
│   │       │   └── carriage return — line terminator
│   │       └────── "R" = Run / execute the queued body
│   └────────────── body: one or more tokens (see below)
└────────────────── "/1" = address prefix (pump #1 on the bus)
```

Example, the coupling aspirate-and-deliver step:

```
/1 I4 A312 O1 A0 R\r
│  │  │    │  │  └ run
│  │  │    │  └─── move syringe to step 0  (i.e. dispense everything)
│  │  │    └────── valve → OUTPUT port 1   (the reaction vessel)
│  │  └─────────── move syringe to step 312 (i.e. aspirate that volume)
│  └────────────── valve → INPUT port 4    (DIPEA bottle)
└───────────────── pump address
```

So the sentence reads: *"From valve 4, draw 312 steps of liquid, switch to
valve 1, push it all out."*

### Token dictionary

| Token | Meaning | Notes |
|-------|---------|-------|
| `/1`        | Address of pump #1 | All commands start with this |
| `Z`         | Initialize / home the syringe | See `initiation()` |
| `I{n}`      | Move selector valve to **input** port `n` | Aspirate side |
| `O{n}`      | Move selector valve to **output** port `n` | Dispense side |
| `A{steps}`  | Move syringe to **absolute** position `steps` | `A0` = fully empty |
| `G{n}`      | Repeat the preceding block `n` times | Used for purge/wash loops |
| `R`         | Run / execute the command | Required to act |
| `Q`         | Query status | Returns busy/idle code |
| `T`         | Terminate / stop immediately | Emergency stop |
| `\r`        | Carriage return — terminates the line | |

### Volume ↔ steps

The pump moves in **integer steps**, not microliters. The full syringe stroke
is **6000 steps**, so:

```
steps = round( volume_uL / syringe_uL * 6000 )
```

This conversion lives in `calculate_steps()` (`src/utils.py`), which assumes a
**5000 µL** syringe and a **6000-step** full stroke.

### Status replies

`get_device_status()` (`src/utils.py`) sends `/1Q\r` and compares the raw reply:

| Reply bytes | Meaning |
|-------------|---------|
| `b'\xff/0@\x03\r\n'` | **Busy** (still moving) |
| `b'\xff/0`\x03\r\n'`  | **Idle / done** |

`wait_for_completion()` polls this until the pump reports idle.

---

## 2. Where each command is used

All command strings are built in **`src/ops.py`**:

| Operation (function) | Command pattern |
|----------------------|-----------------|
| `initiation()`            | `/1ZR\r` |
| `purge()`                 | `/1I{valve}A{steps}A0G{repeats}R\r` and `/1I6A{steps}I12A0G{repeats}R\r` |
| `add_air_gap()`           | `/1I2A{steps}O{valve}A0R\r` |
| `coupling()`              | `/1I{valve}A{steps}O1A0R\r` / `/1I{valve}A{steps}I1A0R\r` |
| `deprotection()`          | `/1I{valve}A{steps}O1A0R\r` |
| `wash_resin()`            | `/1I6A{steps}O1A0R\r` |
| `wash_tubing()`           | `/1I6A{steps}I{valve}A0G{repeats}R\r` |
| `coupling_manual_aa()`    | `/1I{valve}A{steps}O1A0R\r` |

The **stop** command `/1T\r` is also sent from the GUIs
(`src/main.py` and `step_mode.py`).

---

## 3. Porting to a different pump (e.g. Hamilton PSD)

Good news: most lab syringe pumps (Hamilton, Cavro/Tecan, Tricontinent,
Amotech, Runze …) share the **same OEM/"DT" ASCII protocol** — same
`/1 … R\r` framing and the same `Z`/`A`/`I`/`O`/`Q`/`T` letters. So switching
is usually a matter of tweaking a few values, not rewriting logic.

### Typical differences to watch for

| What | Runze SY-03B | Hamilton PSD (example) |
|------|--------------|------------------------|
| Full-stroke steps | **6000** | **3000** (standard) / 24000 (fine) |
| Initialize letter | `Z` | `Y` or `Z` |
| Loop syntax | `G{n}` | `g … G{n}` (separate start marker) |
| Status reply bytes | see table above | different bytes — check the manual |
| Framing | plain ASCII `/1…R\r` | "Terminal" mode = same; "OEM" mode adds `STX/ETX` + checksum |

### Files to change — in order

1. **`src/utils.py`** — the pump dialect lives here:
   - `calculate_steps()` → change `6000` (and the `syringe` default) to your
     pump's full-stroke resolution and syringe size.
   - `get_device_status()` → update the busy/idle reply byte patterns to match
     your pump's status response.
   - `send_command()` → only touch this if your pump needs different serial
     settings (baud rate, parity) or non-plain framing (e.g. Hamilton OEM mode
     with a checksum). For Hamilton **Terminal** mode, no change is needed.

2. **`src/ops.py`** — the command strings:
   - Update the per-operation strings listed in section 2 if your pump uses
     different command letters (e.g. `Z` → `Y`, or a different loop syntax).
   - The structure (aspirate → switch valve → dispense) stays the same; you're
     only swapping the letters/format.

3. **`src/outlet_dict.csv`** *(only if the wiring changes)* — this maps reagents
   to valve ports. It's hardware wiring, **not** pump grammar, so leave it alone
   unless you physically re-plumb the valve. See
   [../HARDWARE.md](../HARDWARE.md#valve-configuration).

That's it — `step_mode.py`, `misc_ops.py`, the notebooks, and `main.py` all call
the `ops.py` / `utils.py` helpers, so they need **no changes**.

> Tip: before a real run, print the command strings (or watch the GUI log) and
> compare them line-by-line against your pump's manual. Confirm the step
> resolution and the busy/idle status bytes first — those are the two most
> common porting mistakes.
