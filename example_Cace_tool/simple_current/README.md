# Simple 2-Transistor NMOS Current Mirror Characterization (Sky130A + CACE)

Automated schematic-level characterization of a **25 µA Simple 2-Transistor NMOS Current Mirror** built using the open-source **SkyWater 130nm (`sky130A`)** PDK, **Xschem**, **Ngspice**, and **CACE 5.2**, complete with custom interactive HTML Monte Carlo statistical reporting.

---

## 1. Circuit Overview & Design Specifications

* **Topology:** Simple 2-Transistor NMOS Current Mirror ($I_{\text{ref}} = 25\ \mu\text{A}$, $V_{\text{ov}} \approx 200\ \text{mV}$)
* **PDK & Environment:** SkyWater 130nm (`sky130A`) running inside `iic-osic-tools` (Ubuntu / Docker / WSL2)
* **Test Conditions:** $V_{\text{DD}} = 1.8\ \text{V}$, nominal $V_{\text{out}} = 0.9\ \text{V}$, nominal temperature $27\ ^\circ\text{C}$

| Parameter | Symbol | Target / Spec Limits | Characterization Method |
| :--- | :--- | :--- | :--- |
| **Output Current** | $I_{\text{out}}$ | $23.5\ \mu\text{A}$ to $26.5\ \mu\text{A}$ (Typ: $25.0\ \mu\text{A}$) | `.op` PVT corners & Monte Carlo (`tt_mm`) |
| **Current Mirror Gain Error** | $\text{gain\_err}$ | $-5.0\%$ to $+5.0\%$ (Typ: $0.0\%$) | Relative deviation from $I_{\text{ref}}$ |
| **Output Impedance** | $Z_{\text{out}}$ | $\ge 250.0\ \text{k}\Omega$ (Typ: $390.0\ \text{k}\Omega$) | Small-signal $1 / g_{ds}$ at $V_{\text{out}} = 0.9\ \text{V}$ |
| **Input Impedance** | $Z_{\text{in}}$ | $\le 10.0\ \text{k}\Omega$ | Small-signal $1 / (g_m + g_{ds})$ |
| **Minimum Compliance Voltage** | $V_{\text{out,min}}$ | $\le 0.3\ \text{V}$ | DC sweep of $V_{\text{out}}$ |

---

## 2. Repository Structure

```text
simple_current/
├── cace/
│   ├── simple_current_mirror.yaml   # CACE 5.2 datasheet, corners, conditions & spec limits
│   └── templates/                   # SPICE testbench templates (tb_op, tb_dc, tb_mc)
├── schem/                           # Xschem schematic files (.sch / .sym)
├── scripts/
│   └── generate_mc_report.py        # YAML-driven Python script generating interactive HTML reports
├── simulations/                     # Standalone Xschem/Ngspice verification testbenches
├── doc/                             # Auto-generated CACE documentation output
├── run_dc_sweep/                    # Archived PVT DC sweep run results
├── run_mc/                          # Archived Monte Carlo run (N = 20 samples)
├── run_mc_NE/                       # Archived Monte Carlo run (N = 100 samples)
└── Makefile                         # Automation targets for PVT, DC sweep & Monte Carlo runs
