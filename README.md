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

Every stage of an experiment is governed by a **ControlStrategy** object.

```text
ExperimentProtocol → chooses strategy → controller executes it
```

Each strategy implements the same interface: 

```python
class ControlStrategy:
    def start(self, ctrl, sp, rr): ...
    def update(self, ctrl): ...
    def stop(self, ctrl): ...


```

This gives all modes a consistent lifecycle:
* start() — called when entering a stage
* update() — called every control loop tick
* stop() — called when leaving a stage

The controller never needs to know which strategy is active; it just calls these three methods.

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

## Mode Synchronization (New)
LS336Controller now synchronizes run_state.control_mode with LS336 output3_mode:

- 1 → pid
- 3 → manual (voltage or hybrid)
- 0 → off

Strategies override this when they start.


## 🔥 Hybrid Ramp Control (New)
The HybridRampStrategy provides a modern hybrid controller combining open‑loop feedforward and closed‑loop PID:

- Open‑loop voltage feedforward below a handoff temperature
- Virtual temperature trajectory: T_target(t) = T_start + ramp_rate * t
- Dynamic correction to maintain positive dT/dt and suppress overshoot
- Smooth, self‑contained handoff to LS336 PID:
  - LS336 setpoint snapped to current temperature
  - LS336 ramp rate synchronized
  - PID gains computed from active PID model
  - Adaptive PID thread started automatically
- Zero discontinuity in heater output at handoff
- Hybrid logic is fully contained inside the strategy (no ramp_furnace calls)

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

## PID Mode & PID Source (Per‑Stage)
ExperimentProtocol now supports stage‑specific PID behavior:

- pid_mode: selects which PID model to use (polynomial, piecewise, blended, IMC)
- pid_source: selects which calibration CSV to load (normal, aggressive, etc.)

The LS336Controller automatically:
- Reads the current stage index
- Selects the correct PID model and source
- Loads the appropriate CSV
- Computes PID gains for the current temperature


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

## Virtual vs LS336 Setpoint (New)
The controller now exposes get_effective_setpoint(), which selects:

* Hybrid mode → virtual target temperature
* PID mode → LS336 setpoint
* Voltage mode → None

This ensures the logger and plotter always display the correct trajectory.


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
* ControlStrategy
* PID update rate
* Settling/stall detection parameters
* Overshoot limits
* Auto‑ramp and auto‑settle detection
**Includes helpers for:**
* Segmented ramps
* Multi‑step programs
* Loading/saving

The ExperimentProtocol contains both global defaults and per‑stage overrides:

```python
control_mode: str = "pid"
control_modes: List[str] | None = None

```

If `control_modes` is provided, each stage uses its own mode.
Otherwise, the global `control_mode` applies to all stages.
The `protocol` constructs the correct strategy via:

```python
strategy = protocol.make_strategy_for_stage(i)

```

This returns one of:

* `PIDControlStrategy`
* `VoltageControlStrategy`
* `HybridRampStrategy`

Each strategy is initialized with the correct per‑stage parameters (manual voltage %, hybrid ramp rate, handoff temp, etc.).

## 7a). The Three Built‑In Control Modes

### 7.1 PID Mode — Closed‑Loop LS336 Control
>* Class: `PIDControltrategy`
>* Use case: Standard furnace control using LS336 PID loops.

**Behavior**

* Switches LS336 to PID mode (`output3mode = 1`)
* Calls `ctrl.rampfurnace(setpoint, ramp_rate)`
* Starts adaptive PID updates at the protocol’s `pidupdate_rate`
* Optionally applies a manual boost if `manualpid_pct` is set

**Run‑state fields updated**

* `controlmode = "pid"`
* `pidactive = True`
* `targettemp = sp`
* target_ramp_rate = rr

**When to use**

* Normal ramps
* Holds
* Any stage where LS336 should fully own the control loop


### 7.2 Voltage Mode — Open‑Loop Manual Output
>* Class: `VoltageControltrategy`
>* Use case: Fixed manual voltage output (e.g., debugging, special experiments)

**Behavior**

* Switches LS336 to manual mode (`output3mode = 3`)
* Sets `ctrl.manualout = voltage_pct`
* No PID activity

**Run‑state fields updated**

* `controlmode = "voltage"`
* `manualpct_cmd = voltage_pct`
* `pidactive = False`

**When to use**

* Manual heating
* Testing voltage profiles
* Experiments where PID is undesirable

### 7.3 Hybrid Mode — Feedforward Ramp → PID Handoff

>* Class: `HybridRampStrategy`
>* Use case: Fast, smooth ramps using a feedforward voltage model until a handoff temperature.

**Behavior (before handoff)**

* Starts in manual mode (`output_mode = 3`)
* Computes a virtual target temperature based on elapsed time and ramp rate
* Uses a voltage profile model to compute feedforward voltage
* Applies a kick‑start boost if the furnace is lagging
* Tracks run state fields:
>* `target_temp`
>* `target_ramp_rate`
>* `manualpct_cmd`

**Handoff Condition**
```python
T_actual >= handoff_temp

```
**Hybrid mode:**

1. Switches to PID mode
2. Sets LS336 setpoint to the current temperature (snap‑to‑setpoint)
3. Sets a very high ramp rate to eliminate lag
4. Loads stage‑specific PID mode/source
5. Starts adaptive PID
6. Updates run‑state to reflect PID ownership

**Run‑state fields updated**

**Before handoff:**

* `controlmode = "hybrid"`
* `pidactive = False`
* `hybridhandoff = False`

**After handoff:**

* `control_mode = "pid"`
* `pidactive = True`
* `hybridhandoff = True`

**When to use**

* High‑speed ramps
* Situations where PID alone is too slow
* Experiments requiring smooth transitions into PID control

## 7b). How Strategies Integrate With the Controller

**The controller maintains:**

* `currentprotocol`
* `currentstage_index`
* `run_state` (for plotting + logging)
* LS336 interface (`output_mode`, manualout, setpoint, etc.)

The controller’s stage‑transition logic looks like:

```python
strategy = protocol.make_strategy_for_stage(i)
strategy.start(ctrl, sp, rr)

while stage_active:
    strategy.update(ctrl)

```

When the stage ends:

```python
strategy.stop(ctrl)

```

This keeps the controller logic clean and mode‑agnostic.

## 7b). How Plotting and Logging Use Run‑State

The `run_state` object is updated by each strategy so that:

* The plotter knows whether to show PID or manual output
* The logger records the correct control mode
* Hybrid handoff events appear clearly in the data stream

Example fields:

```python
run_state.control_mode
run_state.pid_active
run_state.hybrid_handoff
run_state.manual_pct_cmd
run_state.target_temp
run_state.target_ramp_rate

```

## 7c). Adding a New Control Mode

**To add a new mode:**

1. Create a new class inheriting `ControlStrategy2`. Implement `start()`, `update()`, and `stop()`
3. Add a new string identifier (e.g., "bangbang")
4. Extend `ExperimentProtocol.make_strategy_for_stage()` to return your new class
5. Add any new protocol parameters if needed

The system is intentionally modular so new modes drop in cleanly.

## 7d). Summary

**The control‑mode architecture provides:**

* Protocol‑driven behavior
* Clean separation of concerns
* Extensible strategy classes
* Transparent run‑state for plotting/logging
* Robust hybrid control with smooth PID handoff

This structure makes experiments reproducible, debuggable, and easy to extend as new control ideas emerge.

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

## Unified FurnaceRunState (New)
A single authoritative runtime state object tracks both LS336 truth and strategy intent:

* control_mode: pid / hybrid / voltage / off
* target_temp: virtual trajectory (hybrid)
* target_ramp_rate
* manual_pct_cmd: strategy output
* pid_active, hybrid_handoff
* LS336 truth:
  * ls_setpoint
  * ls_ramp_rate
  * ls_mode
  * ls_manual_pct
* elapsed_min

Logging and plotting seamlessly switch between LS336 truth and strategy truth.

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
### Hybrid → PID Handoff (New)
HybridRampStrategy performs a self‑contained handoff:

1. Stops manual voltage control
2. Snaps LS336 setpoint to current temperature
3. Sets LS336 ramp rate to match hybrid ramp rate
4. Switches LS336 to PID mode
5. Computes PID gains for the handoff temperature
6. Starts adaptive PID
7. Marks run_state.hybrid_handoff = True

No ramp_furnace() call is needed or allowed during handoff.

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
## Hybrid Ramp Example
```python
protocol = ExperimentProtocol(
    setpoints=[350],
    ramp_rates=[5],
    hold_times=[10],
    pid_mode="piecewise",
    pid_source="normal",
    control_mode="hybrid",
    handoff_temp=300,
)
ctrl.furnace_collection(protocol=protocol, sample_index=0, sample_xy_coords=(0,0))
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


