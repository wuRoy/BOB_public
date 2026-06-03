# SPSS — Synthesis Process Reference

This document describes the peptide synthesis process step by step — what the
machine does during each operation. These steps map directly to the primitives
in `src/ops.py` (`coupling()`, `deprotection()`, `wash_resin()`, etc.).

For the physical build and wiring, see [HARDWARE.md](HARDWARE.md). For software
installation and operation, see the [README](README.md).

---

## Table of Contents

1. [Overall Peptide Synthesis Cycle](#overall-peptide-synthesis-cycle)
2. [Step 1: System Initiation](#step-1-system-initiation)
3. [Step 2: Purge (Prime Lines)](#step-2-purge-prime-lines)
4. [Step 3: Coupling Reaction](#step-3-coupling-reaction)
5. [Step 4: Deprotection](#step-4-deprotection)
6. [Step 5: Wash Resin](#step-5-wash-resin)
7. [Step 6: Wash Tubing (Maintenance)](#step-6-wash-tubing-maintenance)
8. [Air Gap Addition](#air-gap-addition)

> Valve numbers referenced below follow the [valve configuration](HARDWARE.md#valve-configuration).

---

## Overall Peptide Synthesis Cycle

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

## Step 1: System Initiation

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

## Step 2: Purge (Prime Lines)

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

## Step 3: Coupling Reaction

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

## Step 4: Deprotection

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

## Step 5: Wash Resin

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

## Step 6: Wash Tubing (Maintenance)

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

## Air Gap Addition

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
