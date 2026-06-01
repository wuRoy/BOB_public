# SPSS — Automated Peptide Synthesis System

## Introduction

This repo controls a custom-built solid-phase peptide synthesizer. The current build uses a multi-valve syringe pump (Runze Fluid **SY-03B**), but the code is structured so that any programmable pump exposing a similar ASCII command set should work with minor changes to `src/utils.py`.

Synthesis follows standard Fmoc chemistry: the resin sits in a reaction vessel while the pump cycles reagents through a 12-port selector valve — coupling, deprotection, and washes — until the target peptide is built.

---

## Table of Contents

1. [System Overview](#system-overview)
2. [Hardware Setup](#hardware-setup)
3. [Software Installation](#software-installation)
4. [How to Use](#how-to-use)
5. [Synthesis Process Flow Charts](#synthesis-process-flow-charts)
6. [Valve Configuration](#valve-configuration)
7. [Troubleshooting](#troubleshooting)

---

## System Overview

### Key Components

| Component | Description |
|-----------|-------------|
| **Raspberry Pi** | The controller that drives the whole system |
| **Syringe Pump** | Aspirates and dispenses reagents over serial (`/dev/ttyUSB0`) |
| **Selector Valve (1–12)** | 12-port valve on the pump that picks which reagent line is active |
| **DAQ Device** | USB digital-I/O board that switches the vacuum on/off |
| **Vacuum Pump** | Pulls spent reagent out of the reaction vessel into waste |

### System Diagram

The Raspberry Pi talks to two USB devices: the syringe pump (which carries the 12-port selector valve) and the DAQ that gates the vacuum. Every reagent line and the reaction vessel terminate at one of the 12 valve ports.

```mermaid
flowchart LR
    Pi(["Raspberry Pi"])
    Pump["Syringe Pump<br/>(Runze SY-03B)"]
    DAQ["DAQ Device<br/>(MCC USB DIO)"]
    Vac["Vacuum Pump"]
    Valve{{"12-Port Selector Valve"}}
    RV[("Reaction Vessel<br/>+ Resin")]
    Waste[/"Waste"/]

    Pi -- "USB / serial<br/>/dev/ttyUSB0" --> Pump
    Pi -- "USB" --> DAQ
    DAQ -- "Digital out<br/>(Port B, bit 0)" --> Vac
    Vac -. "draws spent liquid" .-> RV
    Vac --> Waste
    Pump --- Valve

    Valve -- "V1" --- RV
    Valve -- "V2" --- Air["Open Air"]
    Valve -- "V3" --- HBTU["HBTU<br/>(activator)"]
    Valve -- "V4" --- DIPEA["DIPEA<br/>(base)"]
    Valve -- "V5" --- Pip["20% Piperidine<br/>(deprotection)"]
    Valve -- "V6" --- DMF["DMF<br/>(solvent)"]
    Valve -- "V7" --- AA1["Amino acid 1"]
    Valve -- "V8" --- AA2["Amino acid 2"]
    Valve -- "V9" --- AA3["Amino acid 3"]
    Valve -- "V10" --- AA4["Amino acid 4"]
    Valve -- "V11" --- AA5["Amino acid 5"]
    Valve -- "V12" --- Waste

    classDef reagent fill:#FFE4B5,stroke:#333,color:#000
    classDef control fill:#87CEEB,stroke:#333,color:#000
    classDef vessel fill:#90EE90,stroke:#333,color:#000
    class HBTU,DIPEA,Pip,DMF,AA1,AA2,AA3,AA4,AA5,Air reagent
    class Pi,Pump,DAQ,Vac,Valve control
    class RV,Waste vessel
```

> **Flow direction.** During delivery, the pump aspirates from a reagent valve and dispenses through **V1** into the reaction vessel. During waste removal, the vacuum line pulls liquid out of the vessel directly into the waste bottle — that path bypasses the syringe.

---

## Hardware Setup

See the [System Diagram](#system-diagram) above for the full wiring picture.

### Physical Connections

1. **Syringe pump** — Raspberry Pi → USB-to-Serial adapter → pump (enumerates as `/dev/ttyUSB0`).
2. **DAQ device** — Raspberry Pi → USB. Drives the vacuum relay from digital Port B.
3. **Selector valve** — Mounted directly on the syringe pump manifold; one tube per port to the corresponding reagent bottle (see [Valve Configuration](#valve-configuration)).
4. **Touchscreen** — HDMI + USB to the Raspberry Pi.

### Power Requirements

- Raspberry Pi: 5 V, 3 A supply
- Syringe pump: dedicated supply (see SY-03B manual)
- Vacuum pump: dedicated supply

---

## Software Installation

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
- Configure VNC remote desktop
- Set up the WiFi hotspot

### Manual Setup

If you prefer to set up manually, see the [setup.sh](setup.sh) script for individual commands.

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
| **2. Step-by-step** | One amino acid at a time, hand-loaded into the vessel. | Touchscreen GUI: `python src/step_mode.py`. |

#### Mode 1 — Fully Automated (notebook)

Use this when you know the full peptide sequence ahead of time and want the machine to run the entire synthesis unattended. All amino acids are pre-loaded onto valves 7–11, and the notebook walks the sequence from C-terminus to N-terminus.

```bash
conda activate spss-env
jupyter notebook
```

Open one of:
- `run_synthesis_rink.ipynb` — Rink amide resin protocol
- `run_synthesis_trityl.ipynb` — Trityl resin protocol
- `notebooks/peptide_synthesis_calculator.ipynb` — reagent volume calculator

Edit the parameter cell at the top (sequence string, volumes, times, valve mapping) and then **Run All**. The notebook calls `coupling()`, `wash_resin()`, `deprotection()` from `src/ops.py` in a loop.

#### Mode 2 — Step-by-Step (touchscreen GUI)

Use this when you are adding amino acids manually (e.g., custom monomers that don't sit on the rotary valve, or anything you'd rather weigh out fresh each step).

```bash
conda activate spss-env
python src/step_mode.py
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

#### Maintenance: Cleaning System GUI

Separate touchscreen app for priming and cleaning the lines — not for running synthesis.

```bash
conda activate spss-env
python src/misc_ops.py
```

Available operations:
- **Initiation** — reset the syringe pump
- **Wash Tubing** — flush selected tubing lines with DMF
- **Purge** — prime selected lines with their reagent
- **Add Air Gap** — push residual reagent through to the reaction vessel

### Remote Access (VNC)

1. Connect to the `royspss` WiFi network
2. Open a VNC Viewer on your computer
3. Connect to: `raspberrypi.local` (or the Pi's IP address)
4. Log in with your Raspberry Pi credentials

---

## Synthesis Process Flow Charts

### Overall Peptide Synthesis Cycle

```mermaid
flowchart TD
    A[Start] --> B[System Initiation]
    B --> C[Prime/Purge Lines]
    C --> D[Load Resin]
    D --> E{More amino acids?}
    E -->|Yes| F[Coupling]
    F --> G[Deprotection]
    G --> H[Wash Resin]
    H --> E
    E -->|No| I[Final Wash]
    I --> J[Cleavage & Purification]
    J --> K[End]

    style A fill:#90EE90
    style K fill:#FFB6C1
    style F fill:#87CEEB
    style G fill:#DDA0DD
    style H fill:#F0E68C
```

### Step 1: System Initiation

```mermaid
flowchart TD
    A[Start Initiation] --> B[Send Reset Command]
    B --> C[Move Syringe to Home Position]
    C --> D[Wait 1 Second]
    D --> E[Ready]

    style A fill:#90EE90
    style E fill:#87CEEB
```

**What happens:** The syringe pump is reset to its starting position. This ensures consistent starting conditions for all operations.

### Step 2: Purge (Prime Lines)

```mermaid
flowchart TD
    A[Start Purge] --> B[Select Valves to Prime]
    B --> C{For each valve}
    C --> D[Aspirate Reagent]
    D --> E[Dispense to Waste]
    E --> F{More repeats?}
    F -->|Yes| D
    F -->|No| G[Wash Syringe with DMF]
    G --> H{More valves?}
    H -->|Yes| C
    H -->|No| I[End Purge]

    style A fill:#90EE90
    style I fill:#87CEEB
```

**What happens:** Each selected valve line is filled with its reagent, removing air bubbles. The syringe is then cleaned with DMF between valves to prevent cross-contamination.

**Parameters:**
- **Reagent Volume**: Amount to aspirate (default: 2500 µL)
- **DMF Volume**: Amount for washing (default: 1000 µL)
- **Repeats**: How many times to cycle (default: 3)

### Step 3: Coupling Reaction

```mermaid
flowchart TD
    A[Start Coupling] --> B[Aspirate DIPEA<br/>Base]
    B --> C[Deliver to Reaction Tube]
    C --> D[Aspirate Amino Acid]
    D --> E[Deliver to Reaction Tube]
    E --> F{HBTU needed?}
    F -->|Yes| G[Aspirate HBTU<br/>Activator]
    G --> H[Deliver to Reaction Tube]
    F -->|No| H
    H --> I[Add Air Gap]
    I --> J[Wait for Coupling Time<br/>default: 12 minutes]
    J --> K[Coupling Complete]

    style A fill:#90EE90
    style K fill:#87CEEB
    style B fill:#FFE4B5
    style D fill:#98FB98
    style G fill:#ADD8E6
```

**What happens:** The amino acid is activated and coupled to the growing peptide chain on the resin.

**Order of addition:**
1. **DIPEA** (base) - Creates basic environment
2. **Amino Acid** - The building block to add
3. **HBTU** (activator) - Activates the amino acid
4. **Air Gap** - Pushes all reagents to the reaction vessel

**Typical coupling time:** 10-30 minutes (default: 12 minutes)

### Step 4: Deprotection

```mermaid
flowchart TD
    A[Start Deprotection] --> B[Aspirate 20% Piperidine]
    B --> C[Deliver to Reaction Tube]
    C --> D[Add Air Gap]
    D --> E[Wait for Deprotection<br/>default: 5 minutes]
    E --> F[Fmoc Group Removed]
    F --> G[Deprotection Complete]

    style A fill:#90EE90
    style G fill:#87CEEB
    style B fill:#DDA0DD
    style F fill:#98FB98
```

**What happens:** The Fmoc protecting group is removed from the amino acid, exposing the reactive amine for the next coupling step.

**Reagent:** 20% Piperidine in DMF
**Typical time:** 5 minutes

### Step 5: Wash Resin

```mermaid
flowchart TD
    A[Start Wash] --> B[Aspirate DMF]
    B --> C[Deliver to Reaction Tube]
    C --> D[Wait 4 seconds]
    D --> E{Last wash?}
    E -->|No| F[Activate Vacuum]
    F --> G[Remove Liquid]
    G --> H{More repeats?}
    H -->|Yes| B
    E -->|Yes| I[Add Air Gap]
    I --> J[Activate Vacuum]
    J --> K[Wash Complete]

    style A fill:#90EE90
    style K fill:#87CEEB
    style B fill:#87CEEB
```

**What happens:** The resin is washed with DMF to remove excess reagents and byproducts. The vacuum removes liquid between washes.

**Parameters:**
- **Repeats**: Number of wash cycles (default: 3)
- **Volume**: DMF volume per wash (default: 5000 µL)

### Step 6: Wash Tubing (Maintenance)

```mermaid
flowchart TD
    A[Start Tubing Wash] --> B[Select Valves]
    B --> C{For each valve}
    C --> D[Aspirate DMF from Valve 6]
    D --> E[Dispense to Selected Valve]
    E --> F{More repeats?}
    F -->|Yes| D
    F -->|No| G{More valves?}
    G -->|Yes| C
    G -->|No| H[Add Air Gap to Each Valve]
    H --> I[Tubing Wash Complete]

    style A fill:#90EE90
    style I fill:#87CEEB
```

**What happens:** All tubing lines are flushed with DMF to remove any residue and prevent contamination between syntheses.

### Air Gap Addition

```mermaid
flowchart TD
    A[Start Air Gap] --> B[Select Target Valve]
    B --> C[Aspirate Air from Valve 2]
    C --> D[Dispense Air to Target Valve]
    D --> E[Air Gap Complete]

    style A fill:#90EE90
    style E fill:#87CEEB
```

**What happens:** An air slug is pushed through the tubing to ensure all liquid reagents reach the reaction vessel. The tubing has a void volume of ~700 µL, so the default 5000 µL air gap comfortably clears the line.

---

## Valve Configuration

The system uses 12 valves connected to different reagents:

| Valve | Reagent | Purpose |
|-------|---------|---------|
| 1 | Reaction vessel | Delivery line to the resin |
| 2 | Open air | Source for air gaps |
| 3 | HBTU | Coupling activator |
| 4 | DIPEA | Base for coupling |
| 5 | 20% Piperidine | Fmoc deprotection |
| 6 | DMF | Wash solvent |
| 7 | Amino acid 1 | User-defined |
| 8 | Amino acid 2 | User-defined |
| 9 | Amino acid 3 | User-defined |
| 10 | Amino acid 4 | User-defined |
| 11 | Amino acid 5 | User-defined |
| 12 | Waste | Waste collection |

### Changing Amino Acids

Valves 7–11 are designated for amino acids. To swap one out:

1. Run **Purge** on that valve to push the old reagent to waste.
2. Disconnect the tubing from the old reagent bottle.
3. Connect it to the new reagent bottle.
4. Run **Purge** again to fill the line with the new reagent.

---

## Troubleshooting

### Common Issues

| Problem | Possible Cause | Solution |
|---------|---------------|----------|
| Syringe pump not responding | Serial connection issue | Check USB connection, verify `/dev/ttyUSB0` exists |
| Valves not switching | Pump communication error | Restart the application, check pump power |
| Vacuum not working | DAQ device not connected | Check USB connection to DAQ device |
| GUI not starting | Python environment issue | Run `conda activate spss-env` first |
| WiFi hotspot not visible | Hotspot not started | Run `sudo ./setup_hotspot.sh` |

### Checking Serial Connection

```bash
# List all serial devices
ls -la /dev/ttyUSB*

# Check if pump responds
python -c "import serial; s=serial.Serial('/dev/ttyUSB0',9600); s.write(b'/1Q\r'); print(s.read(100))"
```

### Restarting the WiFi Hotspot

```bash
sudo nmcli connection up Hotspot
```

### Getting Help

If you encounter issues not covered here:
1. Check the log output in the GUI
2. Review the terminal messages
3. Contact the system administrator

---

## Quick Reference Card

### Starting a Synthesis

```
1. Power on Raspberry Pi
2. Open terminal
3. cd ~/SPSS_public
4. conda activate spss-env
5. python src/main.py
6. Press "Initiation" button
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
├── README.md              # This file
├── setup.sh               # Automated setup script
├── setup_hotspot.sh       # WiFi hotspot configuration
├── environment.yml        # Python dependencies
├── src/
│   ├── main.py           # Minimal touchscreen launcher (init / stop / quit)
│   ├── step_mode.py      # Mode 2: step-by-step synthesis GUI
│   ├── misc_ops.py       # Cleaning / maintenance GUI
│   ├── ops.py            # Synthesis primitives (coupling, deprotection, washes, step_cycle)
│   ├── utils.py          # Pump serial helpers
│   └── outlet_dict.csv   # Valve mapping
├── notebooks/
│   ├── peptide_synthesis_calculator.ipynb
│   └── test_script.ipynb
├── run_synthesis_rink.ipynb      # End-to-end protocol for Rink amide resin
├── run_synthesis_trityl.ipynb    # End-to-end protocol for trityl resin
└── libuldaq-1.2.1/       # MCC DAQ driver (vacuum control)
```

---

*Last updated: May 2026*
