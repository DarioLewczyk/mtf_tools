# mtf_tools  
**Modular Furnace Control, Adaptive PID, Beamline Data Collection, and Experiment Automation**

`mtf_tools` is a modular, beamline‑ready Python toolkit for controlling an LS336‑style furnace, running temperature programs, collecting XRD data, managing dark frames, performing adaptive PID tuning, and logging/plotting thermometry in real time.

It is designed for **beamline experiments**, **local simulation**, and **automated multi‑sample workflows**, with clean abstractions for hardware, scanning, PID control, and experiment protocols.

---

## ✨ Features

### 🔥 Furnace Control (LS336)
- Unified interface for **beamline** (EPICS PVs) and **local simulation**
- Safe ramping with:
  - Setpoint limits  
  - Ramp‑rate limits  
  - Automatic K↔°C conversion  
- Background **adaptive PID updater** using a polynomial calibration model  
- Full access to:
  - PID parameters  
  - Output mode  
  - Manual voltage control  
  - Ramp status  
  - Autotune status  

### 🧠 Adaptive PID Tuning
- Temperature‑dependent PID model (`PIDModel`)
- Background PID update thread (`start_adaptive_pid`)
- Full autotuner (`FurnaceAutotuner`) with:
  - Ramp detection  
  - Settling detection  
  - Overshoot analysis  
  - Automatic PID adjustment  
  - Clean report printing  

### 📡 Hardware Abstraction Layer
- `FurnaceEnv` bundles:
  - XY sample motors  
  - Detector XYZ motors  
  - Scanner (local or beamline)  
  - Ring current  
  - Fast shutter  
- Local environment uses `GenericMotor` + `LocalScanner` for offline testing

### 📷 Data Collection
- Single‑sample and multi‑sample collection
- Dark frame management with:
  - Time‑window caching  
  - Automatic refresh  
  - Optional darks during ramp/hold  
- Beamline‑compatible metadata injection

### 📈 Logging + Live Plotting
- Background CSV logger (`MTFLogger`) with crash‑safe queue
- Live Matplotlib dashboard (`MTFPlotter`) with:
  - Temperature  
  - ΔT  
  - Voltage  
  - PID parameters  
  - Pause toggles  
  - Axis controls  
  - Visibility toggles  

### 🧪 Experiment Protocol System
- YAML‑serializable `ExperimentProtocol` describing:
  - Setpoints  
  - Ramp rates  
  - Hold times  
  - Dark logic  
  - PID update rate  
  - Settling/stall detection parameters  
- Helpers for:
  - Segmented ramps  
  - Multi‑step programs  
  - Loading/saving  

### 🧹 End‑of‑Run Cleanup
- Stops PID updater  
- Stops logging  
- Closes shutter  
- Ramps furnace to 0 °C safely  

---

## 📦 Package Structure

mtf_tools/
│
├── autotune/
│   └── autotuner.py          # FurnaceAutotuner state machine
│
├── dev/
│   └── hardware.py           # Motors, scanners, FurnaceEnv
│
├── darks/
│   └── darkcollector.py      # Dark frame management
│
├── pid/
│   ├── model.py              # Polynomial PID model
│   ├── fit.py                # Fitting utilities
│   └── pidimporter.py       # CSVV loader
│
├── runtime/
│   ├── experiment_controller.py
│   ├── experiment_protocol.py
│   ├── multisamplee.py
│   └── endoff_run.py
│
├── temp_controller/
│   ├── controller.py         # LS336Controller
│   ├── pvs.py                # PV definitions
│   ├── utils.py              # k↔c conversions
│   └── config.py             # Limits + constants
│
├── templogging//
│   ├── logger.py             # Background CSV logger
│   └── plotter.py            # Live Matplotlib dashboard
│
└── shutter/
└── shuttercontrollerr.py # Fast shutter control



---

## 🚀 Quickstart

### 1. Local Simulation Environment

```python
from mtf_tools.runtime.experiment_controller import MTFExperimentController
from mtf_tools.runtime.experiment_protocol import ExperimentProtocol

ctrl = MTFExperimentController(mode=1)  # local simulation

protocol = ExperimentProtocol(
    setpoints=[200, 400, 600],
    ramp_rates=[50, 25, 25],
    hold_times=[5, 10, 10],
    experiment_name="local_test",
)

ctrl.furnace_collection(
    sample_index=0,
    sample_xy_coords=(0, 0),
    protocol=protocol,
)
```

### 2. Beamline Environment
```python
ctrl = MTFExperimentController(mode=0)  # beamline

```

### 3. Run Furnace Program Asynchronously

```python

ctrl.run_furnace_async(
    sample_index=0,
    sample_xy_coords=(x, y),
    protocol=protocol,
)

```

### 4. Stop Furnace Program
```python

ctrl.stop_furnace_program()

```
### 5. Adaptive PID Example
```python
ctrl.start_adaptive_pid(update_rate=1.0)
# ...
ctrl.stop_adaptive_pid()

```
### 6. Dark Frame Example
```python
uid = ctrl.dark.get_dark_uid(exposure_time=5)

```
### 7. Saving & Loading Protocols
```python
protocol.save("my_protocol.yaml")
loaded = ExperimentProtocol.load("my_protocol.yaml")

```

### 8. Multi-Sample Collection
```python
ctrl.multi.collect_samples(
    t0=time.time(),
    sample_indices=[0, 1, 2],
    exposure_time=5,
    sample_xycoords=[(x0,y0), (x1,y1), (x2,y2)],
)

```

### 9. Cleanup
```python
ctrl.end.cleanup()

```

### 10. Installation: 

```python
export PYTHONPATH=/path/to/mtf_tools

```
or

```python
import sys
sys.path.append("/path/to/mtf_tools")

```
