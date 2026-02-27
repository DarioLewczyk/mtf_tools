# Imports: {{{ 
from dataclasses import dataclass
import time
from mtf_tools.runtime.experiment_protocol import ExperimentProtocol
#}}}
# FurnaceStateParams: {{{ 
@dataclass
class FurnaceStateParams:
    # Fallbacks only; protocol overrides these
    settle_band: float = 1.0
    settle_time: float = 30.0
    settle_slope_window: int = 10
    settle_slope_max: float = 0.02

    ramp_end_threshold: float = 0.1
    ramp_slope_window: int = 10
    ramp_slope_min: float = 0.03

    stall_min_progress: float = 0.2
    stall_far_band: float = 10.0
    stall_time: float = 300.0
#}}}
# FurnaceStateDetector: {{{ 
class FurnaceStateDetector:
    """
    Modernized state detector using controller.data arrays.
    Handles:
    - ramp detection (temperature-based)
    - settling detection (stable-band + slope + time)
    - stall detection (slope + distance)
    """

    def __init__(
        self, 
        controller, 
        params: 
        FurnaceStateParams | None = None
    ):
        self.ctrl = controller
        self.params = params or FurnaceStateParams()

        self._ramp_target = None
        self._ramp_start_time = None
        self._last_outside_band = None
        self._last_progress_time = None
        self._min_ramp_time = 0.0   # updated per-ramp by controller

    # -------------------------
    # Lifecycle
    # -------------------------
    # start_ramp: {{{ 
    def start_ramp(self, target_sp: float, min_ramp_time: float):
        """Called immediately after issuing ramp_furnace()."""
        self._ramp_target = target_sp
        self._ramp_start_time = time.time()
        self._last_progress_time = self._ramp_start_time
        self._min_ramp_time = min_ramp_time
    #}}}

    # -------------------------
    # Helpers
    # -------------------------
    # _get_arrays: {{{ 
    def _get_arrays(self):
        d = self.ctrl.data
        return d.temp_c, d.sp, d.time
    #}}}
    # _cfg: {{{ 
    def _cfg(self, protocol):
        return protocol if protocol is not None else self.params
    #}}}

    # -------------------------
    # Ramp detection
    # -------------------------
    # is_ramping: {{{ 
    def is_ramping(self, protocol: ExperimentProtocol, stage_idx:int = 0) -> bool:
        temps, sps, times = self._get_arrays()
        if len(temps) < 10:
            return True
    
        cfg = self._cfg(protocol)
    
        # --- 1. True target is the protocol setpoint, not LS336 snapped SP ---
        target = self._ramp_target   # this is the protocol SP (e.g., 300°C)
        temp_now = temps[-1]
        t_now = times[-1]
    
        # --- 2. 30-second moving average for ΔT and slope ---
        # Find indices covering last 30 seconds
        window_sec = 30
        t_cut = t_now - window_sec
        idx = next((i for i, t in enumerate(times) if t >= t_cut), 0)
    
        temps_win = temps[idx:]
        times_win = times[idx:]
    
        # Average temperature over window
        temp_avg = sum(temps_win) / len(temps_win)
    
        # Compute slope over window (°C/min)
        dT = temps_win[-1] - temps_win[0]
        dt_min = (times_win[-1] - times_win[0]) / 60.0
        slope_avg = dT / dt_min if dt_min > 0 else 0.0
    
        # --- 3. Condition A: Reached the protocol setpoint ---
        if abs(temp_avg - target) <= cfg.ramp_end_threshold:
            print(f"[STATE] Ramp complete: reached target {target}°C "
                f"(avg={temp_avg:.2f}, Δ={temp_avg-target:.2f})")
            return False
    
        # --- 4. Condition B: Not keeping up with expected ramp rate ---
        if stage_idx > len(protocol.ramp_rates):
            stage_idx = 0
        expected_slope = protocol.ramp_rates[stage_idx]  # °C/min
        # Allow 20% margin
        min_slope = expected_slope * 0.8
    
        if slope_avg < min_slope:
            print(f"[STATE] Ramp stalled: slope {slope_avg:.3f} < {min_slope:.3f} °C/min")
            return False
    
        # --- 5. Condition C: Minimum ramp time guardrail ---
        elapsed = time.time() - self._ramp_start_time
        if elapsed < self._min_ramp_time:
            return True
    
        # --- 6. Default: still ramping ---
        return True

    #}}}
    # -------------------------
    # Settling detection
    # -------------------------
    # is_settled: {{{ 
    def is_settled(
        self, 
        protocol: ExperimentProtocol | None = None
    ) -> bool:
        temps, sps, times = self._get_arrays()
        if len(temps) < 30:
            return False
    
        cfg = self._cfg(protocol)
        target = self._ramp_target if self._ramp_target is not None else sps[-1]
        t_now = times[-1]
    
        # -------------------------
        # 1. Band check with hysteresis
        # -------------------------
        dist = abs(temps[-1] - target)
    
        enter_band = dist <= cfg.settle_band
        exit_band  = dist >= cfg.settle_band * 1.5   # hysteresis
    
        if exit_band:
            self._last_outside_band = t_now
            return False
    
        if self._last_outside_band is None:
            self._last_outside_band = t_now
    
        # -------------------------
        # 2. Slope check (median slope over window)
        # -------------------------
        window = min(max(cfg.settle_slope_window, 20), len(temps) - 1)
        dT = temps[-1] - temps[-window]
        dt_min = (times[-1] - times[-window]) / 60.0
        slope = dT / dt_min if dt_min > 0 else 0.0
    
        # slope must be small
        if abs(slope) > cfg.settle_slope_max:
            self._last_outside_band = t_now
            return False
    
        # -------------------------
        # 3. Time-in-band check
        # -------------------------
        time_in_band = t_now - self._last_outside_band
        return time_in_band >= cfg.settle_time

    #}}}
    # -------------------------
    # Stall detection
    # -------------------------
    # is_stalled: {{{ 
    def is_stalled(
        self, 
        protocol: ExperimentProtocol | None = None
    ) -> bool:
        temps, sps, times = self._get_arrays()
        if len(temps) < 20:
            return False

        cfg = self._cfg(protocol)
        sp = sps[-1]
        t_now = times[-1]

        window = 10
        if len(temps) < window + 1:
            return False

        dT = temps[-1] - temps[-window]
        dt_min = (times[-1] - times[-window]) / 60.0
        slope = dT / dt_min if dt_min > 0 else 0.0

        # If close to SP, slow movement is expected → not stalled
        if abs(temps[-1] - sp) < cfg.stall_far_band:
            return False

        if self._last_progress_time is None:
            self._last_progress_time = t_now

        # If slope shows progress → reset timer
        if slope > cfg.stall_min_progress:
            self._last_progress_time = t_now
            return False

        # No progress for too long → stalled
        return (t_now - self._last_progress_time) > cfg.stall_time
    #}}}

#}}}
# FurnaceRunState: {{{ 
@dataclass
class FurnaceRunState:
    # Stage info
    stage_index: int = 0
    control_mode: str = "pid"

    # Target trajectory (virtual setpoint)
    target_temp: float = None
    target_ramp_rate: float = None

    # Strategy outputs
    manual_pct_cmd: float = None
    pid_active: bool = False
    hybrid_handoff: bool = False

    # LS336 reported values
    ls_setpoint: float = None
    ls_ramp_rate: float = None
    ls_mode: int = None
    ls_manual_pct: float = None

    # Timing
    elapsed_min: float = 0.0

#}}}


