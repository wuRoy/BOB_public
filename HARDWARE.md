# SPSS — Hardware Reference

This document covers the physical build of the automated peptide synthesizer:
the components, wiring, and valve plumbing. For the step-by-step synthesis
process, see [PROCESS.md](PROCESS.md). For software installation and day-to-day
operation, see the [README](README.md).

---

## Table of Contents

1. [System Overview](#system-overview)
2. [Hardware Setup](#hardware-setup)
3. [Valve Configuration](#valve-configuration)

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

![SPSS system setup diagram](misc/setup.png)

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

> **Next:** for what the machine does during each operation (coupling, deprotection, washes), see [PROCESS.md](PROCESS.md).
