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
    def is_ramping(self, protocol: ExperimentProtocol) -> bool:
        temps, sps, times = self._get_arrays()
        if len(temps) < 10:
            return True
    
        cfg = self._cfg(protocol)
        temp_now = temps[-1]
        target = self._ramp_target
        t_now = times[-1]
    
        # -------------------------
        # 1. Temperature distance from target
        # -------------------------
        temp_far = abs(temp_now - target) > cfg.ramp_end_threshold
    
        # -------------------------
        # 2. Temperature slope (smoothed)
        # -------------------------
        window = min(max(cfg.ramp_slope_window, 20), len(temps) - 1)
        dT = temps[-1] - temps[-window]
        dt_min = (times[-1] - times[-window]) / 60.0
        slope = dT / dt_min if dt_min > 0 else 0.0
    
        slope_high = abs(slope) >= cfg.ramp_slope_min
    
        # -------------------------
        # 3. Minimum ramp time (hard guardrail)
        # -------------------------
        elapsed = time.time() - self._ramp_start_time
        if elapsed < self._min_ramp_time:
            self._last_progress_time = t_now
            return True

        # -------------------------
        # Final decision
        # -------------------------
        if temp_far or slope_high:
            self._last_progress_time = t_now
            return True
    
        return False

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


