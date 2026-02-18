# mtf_tools  
**Modular Furnace Control • Adaptive PID • Beamline Data Collection • Experiment Automation**

`mtf_tools` is a modular, beamline‑ready Python toolkit for controlling an LS336‑style furnace, running temperature programs, collecting XRD data, managing dark frames, performing adaptive PID tuning, and logging/plotting thermometry in real time.

It is designed for **beamline experiments**, **local simulation**, and **automated multi‑sample workflows**, with clean abstractions for hardware, scanning, PID control, experiment protocols, and safe shutdown.

---

# 1. High‑Level System Architecture

```text
┌──────────────────────────────────────────────────────────────┐
│                          mtf_tools                           │
└──────────────────────────────────────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────────────────────┐
│                    Runtime / Experiment Layer                 │
│  - MTFExperimentController                                    │
│  - ExperimentProtocol                                         │
│  - MultiSampleCollector                                       │
│  - EndOfRun                                                   │
└──────────────────────────────────────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────────────────────┐
│                Furnace Control + PID Layer                    │
│  - LS336Controller                                            │
│  - Adaptive PID Updater                                       │
│  - PID Models (Polynomial, Piecewise, Blended, IMC)           │
│  - Autotuner                                                  │
└──────────────────────────────────────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────────────────────┐
│                Hardware Abstraction Layer (HAL)               │
│  - FurnaceEnv                                                 │
│  - Motors (x, y, det_x, det_y, det_z)                         │
│  - Scanner (beamline or local)                                │
│  - Ring current                                               │
│  - Fast shutter                                               │
└──────────────────────────────────────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────────────────────┐
│                Logging + Visualization Layer                  │
│  - MTFLogger (CSV)                                            │
│  - MTFPlotter (Matplotlib dashboard)                          │
└──────────────────────────────────────────────────────────────┘
```
---
# 2. ✨ Features
**🔥 Furnace Control (LS336)**
* Unified interface for beamline (EPICS PVs) and local simulation
* Safe ramping with:
	* Setpoint limits
	* Ramp‑rate limits
	* Automatic K↔°C conversion
* Background adaptive PID updater with:
	* Temperature‑dependent PID models
	* Smooth blending across temperature regimes
	* Thread‑safe start/stop
* Full access to:
	* PID parameters
	* Output mode
	* Manual voltage control
	* Ramp status
	* Autotune status
---
# 3. 🧠 PID Modeling & Adaptive Tuning
**New**: Piecewise + Blended PID Models

Located in *pid/model.py* the PID system now includes:
* Piecewise polynomial PID model
	* Independent low‑T and high‑T fits
	* Smooth linear or Hermite blending across a chosen transition window
	* Excellent stability and shape preservation
* Blended spline model
	* Low‑T and high‑T splines
	* Derivative‑matched Hermite blending
	* Eliminates wiggles and preserves curvature
* Data‑Driven IMC PID Model
	* Uses furnace step‑test CSV data
	* Fits K(T) and τ(T)
	* Generates PI gains via IMC tuning
	* Ideal for slow‑response furnaces
**Adaptive PID Updater**
* Runs in a background thread
* Periodically updates PID based on the active model
* Fully interruptible and thread‑safe
* Integrated into furnace programs and manual control
---
# 4. 📡 Hardware Abstraction Layer
**FurnaceEnv bundles:**
* XY sample motors
* Detector XYZ motors
* Scanner (local or beamline)
* Ring current
* Fast shutter
**Local environment uses `python GenericMotor`+ `python LocalScanner` for offline testing.**
---
# 5. 📷 Data Collection
* Single‑sample and multi‑sample collection
* Dark frame management with:
	* Time‑window caching
	* Automatic refresh
	* Optional darks during ramp/hold
* Beamline‑compatible metadata injection
* Clean integration with furnace program loops
---
# 6. 📈 Logging + Live Plotting
* Background CSV logger (MTFLogger) with crash‑safe queue
* Live Matplotlib dashboard (MTFPlotter) featuring:
	* Temperature
	* ΔT
	* Voltage
	* PID parameters
	* Pause toggles
	* Axis controls
	* Visibility toggles

![Furnace Logging Plot](./figures/Logger.png)

**New: Thread‑Safe Logging Shutdown**
* Logging can only be stopped from the main thread
* Furnace program shutdown now respects this
* Prevents deadlocks and terminal lock‑ups
---
# 7. 🧪 Experiment Protocol System
**YAML‑serializable ```python ExperimentProtocoldescribing```:**
* Setpoints
* Ramp rates
* Hold times
* Dark logic
* PID update rate
* Settling/stall detection parameters
* Overshoot limits
* Auto‑ramp and auto‑settle detection
**Includes helpers for:**
* Segmented ramps
* Multi‑step programs
* Loading/saving
---
# 8. 🧹 End‑of‑Run Cleanup
The `python EndOfRun` dataclass performs a safe, beamline‑friendly shutdown:
* Stops adaptive PID
* Stops logging (main thread only)
* Closes shutter
* Ramps furnace to 0 °C
* Prints clear status messages
**New: Integrated into furnace program termination**
* stop_furnace_program() now triggers a clean shutdown
* Background threads exit reliably
* Terminal control returns immediately
---
# 9.🧵 Threading & Runtime Behavior
**New**: Responsive Furnace Program Interruption
* stop_furnace_program() sets a stop event
* All loops check the event frequently
* Sleep intervals are broken into short slices
* Prevents long blocking waits
* Ensures .join() returns promptly
**New**: Background furnace thread wrapper
* Catches exceptions
* Ensures cleanup runs even on error
* Prevents orphaned threads
---
# 9. 📦 Package Structure
```text
mtf_tools/
│
├── autotune/
│   └── autotuner.py
│
├── dev/
│   └── hardware.py
│
├── darks/
│   └── darkcollector.py
│
├── pid/
│   ├── model.py              # Piecewise, blended, IMC PID models
│   ├── fit.py                # Polynomial/spline fitting utilities
│   └── pid_importer.py       # CSV loader
│
├── runtime/
│   ├── experiment_controller.py
│   ├── experiment_protocol.py
│   ├── multi_sample.py
│   └── end_of_run.py
│
├── temp_controller/
│   ├── controller.py         # LS336Controller
│   ├── pvs.py
│   ├── utils.py
│   └── config.py
│
├── temp_logging/
│   ├── logger.py
│   └── plotter.py
│
└── shutter/
    └── shutter_controller.py
```
# 🚀 Quickstart
## 1. Local Simulation Environment

```python
from mtf_tools.runtime.experiment_controller import MTFExperimentController
from mtf_tools.runtime.experiment_protocol import ExperimentProtocol

ctrl = MTFExperimentController(mode=1)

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
## 2. Beamline Environment
```python
ctrl = MTFExperimentController(mode=0)
```
## 3. Run Furnace Program Asynchronously
```python
ctrl.run_furnace_async(
    sample_index=0,
    sample_xy_coords=(x, y),
    protocol=protocol,
)

```
## 4. Stop Furnace Program
```python
ctrl.stop_furnace_program()

```

---
### 4a. Furnace Program Execution Flow

```text
┌──────────────────────────────┐
│ run_furnace_async()          │
└───────────────┬──────────────┘
                │  (background thread)
                ▼
┌──────────────────────────────┐
│ _furnace_collection_wrapper  │
└───────────────┬──────────────┘
                ▼
┌──────────────────────────────┐
│ furnace_collection()         │
│  - Start logging             │
│  - Start adaptive PID        │
│  - Loop over setpoints       │
│  - Ramp → Settle → Hold      │
│  - Collect data              │
└───────────────┬──────────────┘
                ▼
┌──────────────────────────────┐
│ EndOfRun.cleanup()           │
│  - Stop PID updater          │
│  - Stop logging (main thread)│
│  - Close shutter             │
│  - Ramp furnace to 0         │
└──────────────────────────────┘
```

---

## 5. Adaptive PID Example
```python
ctrl.start_adaptive_pid(update_rate=1.0)
# ...
ctrl.stop_adaptive_pid()

```

## 6. Dark Frame Example
```python
uid = ctrl.dark.get_dark_uid(exposure_time=5)

```
## 7. Saving & Loading Protocols
```python
protocol.save("my_protocol.yaml")
loaded = ExperimentProtocol.load("my_protocol.yaml")

```
## 8. Multi-Sample Collection

```python
ctrl.multi.collect_samples(
    t0=time.time(),
    sample_indices=[0, 1, 2],
    exposure_time=5,
    sample_xycoords=[(x0,y0), (x1,y1), (x2,y2)],
)

```
## 9. Cleanup

```python
ctrl.end.cleanup()

```

## 10. Installation
```bash
export PYTHONPATH=/path/to/mtf_tools

```

or

```python
import sys
sys.path.append("/path/to/mtf_tools")

```


