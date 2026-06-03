# SPSS — Automated Peptide Synthesis System

## Introduction

This repo controls a custom-built solid-phase peptide synthesizer called **BOB** (Benchtop Oligopeptide Builder). The build is based on a Raspberry Pi driving a multi-valve syringe pump (currently a Runze Fluid **SY-03B**), a solenoid valve, and a vacuum pump, plus a gas line for mixing the resin. Optionally, a circulating water bath can be added for temperature control.

The reaction runs in a peptide synthesis vessel with a lower joint (e.g. [this Sigma-Aldrich vessel](https://www.sigmaaldrich.com/GB/en/product/aldrich/synp150100m)) connected to a flask for waste collection. The current 12-valve system holds up to **5 amino acids** at a time — enough for the repetitive sequences it was built for — and can be expanded toward all 20 with additional pumps. Total cost is roughly **£1,500**, and the design adapts to most standard chemistry labs.

Synthesis follows standard Fmoc chemistry: the resin sits in the reaction vessel while the pump cycles reagents through the 12-port selector valve — coupling, deprotection, and washing — until the target peptide is assembled. It has been used to synthesize peptides up to a **36-mer**.

BOB runs in two modes:

1. **Automated** — synthesizes a repetitive peptide from a given sequence, unattended.
2. **Interactive** — you add each amino acid by hand; BOB then adds DIPEA and the coupling reagents, runs deprotection and washing, and prompts you to add the next amino acid.

> **Hardware build, wiring, and valve plumbing live in [HARDWARE.md](HARDWARE.md); the step-by-step synthesis process flow charts live in [PROCESS.md](PROCESS.md).** This README covers software installation and operation only.

---

## Table of Contents

1. [Documentation](#documentation)
2. [Software Installation](#software-installation)
3. [How to Use](#how-to-use)
4. [Quick Reference Card](#quick-reference-card)
5. [File Structure](#file-structure)

---

## Documentation

This project's documentation is split across three files:

| Document | What's inside |
|----------|---------------|
| **[README.md](README.md)** (this file) | Software installation and day-to-day operation |
| **[HARDWARE.md](HARDWARE.md)** | Physical build, wiring, and the 12-port valve configuration |
| **[PROCESS.md](PROCESS.md)** | Step-by-step synthesis process flow charts (coupling, deprotection, washes, etc.) |
| **[src/PUMP_COMMANDS.md](src/PUMP_COMMANDS.md)** | What the Runze pump commands mean, and which files to change to support a different pump (e.g. Hamilton) |

---

## Software Installation

### Step 0: Flash Raspberry Pi OS to the SD Card

If you're starting from a blank SD card, first install Raspberry Pi OS using the
official **Raspberry Pi Imager** and follow Raspberry Pi's official guide:

- Download the imager: <https://www.raspberrypi.com/software/>
- Install the imager and the lastest version of Raspberry Pi OS
- Installation guide: <https://www.raspberrypi.com/documentation/computers/getting-started.html#installing-the-operating-system>

Once the Pi boots into Raspberry Pi OS, put the SD card back and continue with the setup below.

### Quick Setup (Recommended)

Run the automated setup script:

```bash
chmod +x setup.sh
sudo ./setup.sh
```

This will automatically:
- Update and upgrade your Raspberry Pi OS
- Install Miniforge (conda package manager)
- Create the `spss-env` Python environment
- Install VS Code
- Configure VNC remote desktop (RealVNC server, enabled at boot)
- Set up the WiFi hotspot

### Manual Setup

If you prefer to set up manually, see the [setup.sh](setup.sh) script for individual commands.

> Wiring the Raspberry Pi to the pump, DAQ, and vacuum is covered in [HARDWARE.md](HARDWARE.md#hardware-setup).

---

## How to Use

### Starting the System

1. **Power on** the Raspberry Pi
2. The system will automatically create a WiFi hotspot: **SSID:** `royspss`, **Password:** `raspberry123`
3. Connect to this WiFi network from your laptop/phone for remote access

### Running Peptide Synthesis

The system supports **two modes of operation**, depending on how much you want to automate.

| Mode | Best for | How to launch |
|------|----------|----------------|
| **1. Fully automated** | A defined peptide sequence; the whole run is unattended. | Edit + run a notebook (`run_synthesis_rink.ipynb` / `run_synthesis_trityl.ipynb`). |
| **2. Step-by-step** | One amino acid at a time, hand-loaded into the vessel. | Touch GUI: `python step_mode.py`. |

> Both GUIs (`step_mode.py` and `clean_mode.py`) use an Apple-style, **responsive** touch layout: large tap targets and an on-screen numpad, panels that sit side-by-side on a laptop or tablet-landscape and stack into a single scrollable column on a phone or tablet-portrait. They're equally usable over VNC from a phone/tablet or directly on the Pi's touchscreen. Press **Esc** to leave full-screen.

#### Mode 1 — Fully Automated (notebook)

Use this when you know the full peptide sequence ahead of time and want the machine to run the entire synthesis unattended. All amino acids are pre-loaded onto valves 7–11, and the notebook walks the sequence from C-terminus to N-terminus.

```bash
conda activate spss-env
jupyter notebook
```

Open one of the notebooks in `notebooks/`:
- `notebooks/run_synthesis_rink.ipynb` — Rink amide resin protocol
- `notebooks/run_synthesis_trityl.ipynb` — trityl resin protocol
- `notebooks/peptide_synthesis_calculator.ipynb` — reagent volume calculator

Edit the parameter cell at the top (sequence string, volumes, times, valve mapping), then **Run All**. The notebook calls `coupling()`, `wash_resin()`, and `deprotection()` from `src/ops.py` in a loop.

> Launch `jupyter notebook` from the repo root so the notebooks can import the `src` package.

> The valve → reagent mapping these notebooks expect is documented in [HARDWARE.md](HARDWARE.md#valve-configuration).

#### Mode 2 — Step-by-Step (touchscreen GUI)

Use this when you are adding amino acids manually (e.g., custom monomers that don't sit on the rotary valve, or anything you'd rather weigh out fresh each step).

```bash
conda activate spss-env
python step_mode.py
```

Workflow per amino acid:

1. Manually add the amino acid solution to the reaction vessel.
2. Confirm the parameters on screen (HBTU, DIPEA, DMF volumes; coupling / deprotection times; wash settings) — tap **Set** on any row to change it.
3. Press **START CYCLE**.
4. The machine then runs, in order:
   - Dispense **DIPEA → HBTU → DMF** into the reaction vessel
   - Wait `coupling_time` seconds for the coupling reaction
   - Vacuum + DMF wash
   - 20% piperidine deprotection
   - Vacuum + DMF wash
5. The step counter advances. Add the next amino acid and repeat.

The **Status** panel shows live progress. Press **Stop** at any time to halt the pump and abort the cycle.

> For a detailed breakdown of what happens in each step, see the [synthesis flow charts](PROCESS.md).

#### Maintenance: Cleaning the Lines

Priming and cleaning the tubing is **not** part of a synthesis run — do it before/after a run. There are two ways:

**Recommended — notebook:** for thorough or scripted cleaning, use `notebooks/washing.ipynb`. Edit the valve list / volumes / repeats in the cells and run them. Launch `jupyter notebook` from the repo root so `import src` works.

```bash
conda activate spss-env
jupyter notebook        # then open notebooks/washing.ipynb
```

**Interactive — touchscreen GUI:** for quick, point-and-click cleaning of specific lines, use the line-cleaning GUI. Tap **Select Lines** to choose which valves to act on, set the volumes/repeats, then press **WASH TUBING**, **PURGE**, or **ADD AIR GAP**. **Stop** aborts after the current line.

```bash
conda activate spss-env
python clean_mode.py
```

Available operations (both methods):
- **Wash Tubing** — flush the selected lines with DMF
- **Purge** — prime the selected lines with their reagent (then DMF-wash the syringe)
- **Add Air Gap** — push residual reagent through the selected lines
- **Initiation** — reset the syringe pump

### Remote Access (VNC)

`setup.sh` configures VNC with these defaults:

| Setting | Default |
|---------|---------|
| Server | RealVNC (`vncserver-x11-serviced`), enabled at boot |
| Display server | X11 (required by RealVNC; Wayland is switched off) |
| Address | `raspberrypi.local:1` (port `5900`) |
| Login | Your Raspberry Pi user credentials |
| Password | Set on first connect, or run `vncpasswd` as the user |

To connect:

1. Connect to the `royspss` WiFi network
2. Open a VNC Viewer on your computer
3. Connect to: `raspberrypi.local` (or the Pi's IP address)
4. Log in with your Raspberry Pi credentials

---

## Quick Reference Card

### Starting a Synthesis

```
1. Power on Raspberry Pi
2. Open terminal
3. cd ~/SPSS_public
4. conda activate spss-env
5. python step_mode.py
6. Press "Init Pump", then "START CYCLE"
```

### Emergency Stop

Press the **Stop** button in the GUI, or press `Ctrl+C` in the terminal.

### Remote Access

- **WiFi:** Connect to `royspss` (password: `raspberry123`)
- **VNC:** Connect to `raspberrypi.local`

---

## File Structure

```
SPSS_public/
├── README.md              # This file — software setup & usage
├── HARDWARE.md            # Hardware build, wiring, valve configuration
├── PROCESS.md             # Step-by-step synthesis process flow charts
├── setup.sh               # Automated setup script
├── setup_hotspot.sh       # WiFi hotspot configuration
├── environment.yml        # Python dependencies
├── step_mode.py           # Mode 2: step-by-step synthesis GUI (main entry point)
├── clean_mode.py          # Line-cleaning GUI: wash / purge / air-gap selected lines
├── src/
│   ├── main.py             # Minimal touchscreen launcher (init / stop / quit)
│   ├── ui_kit.py           # Apple-style responsive touch toolkit (buttons, cards, numpad, valve picker)
│   ├── misc_ops.py         # Legacy cleaning GUI + original touch widgets
│   ├── ops.py              # Synthesis primitives (coupling, deprotection, washes, step_cycle)
│   ├── utils.py            # Pump serial helpers
│   ├── outlet_dict.csv     # Valve mapping
│   └── PUMP_COMMANDS.md    # Pump command reference & porting guide
├── notebooks/
│   ├── run_synthesis_rink.ipynb      # End-to-end protocol for Rink amide resin
│   ├── run_synthesis_trityl.ipynb    # End-to-end protocol for trityl resin
│   ├── peptide_synthesis_calculator.ipynb
│   └── test_script.ipynb
└── libuldaq-1.2.1/         # MCC DAQ driver (vacuum control)
```

---

*Last updated: June 2026*
