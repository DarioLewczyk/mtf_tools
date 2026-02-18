# Imports: {{{ 
from dataclasses import dataclass
import time
from mtf_tools.runtime.experiment_protocol import ExperimentProtocol
#}}}
# FurnaceStateParams: {{{ 
@dataclass
class FurnaceStateParams:
    # Defaults are just fallbacks; protocol overrides them
    settle_band: float = 1.0          # °C
    settle_time: float = 30.0         # seconds
    settle_slope_window: int = 10     # samples
    settle_slope_max: float = 0.02    # °C/min

    ramp_end_threshold: float = 0.1   # °C to declare ramp complete (SP vs target)
    ramp_slope_window: int = 10       # samples
    ramp_slope_min: float = 0.05      # °C/min (SP or T, depending on mode)

    stall_min_progress: float = 0.2   # °C/min
    stall_far_band: float = 10.0      # °C away from SP
    stall_time: float = 300.0         # seconds

#}}}
# FurnaceStateDetector: {{{ 
class FurnaceStateDetector:
    """
    Dedicated state detector for furnace ramps, settling, and stalls.

    - Uses controller's logged arrays: time_data, thermocouple_c_data, setpoint_data
    - Driven by ExperimentProtocol parameters when available.
    - Completely independent from the autotuner.
    """
    #  __init__: {{{ 
    def __init__(self, controller, params: FurnaceStateParams | None = None):
        self.ctrl = controller
        self.params = params or FurnaceStateParams()

        self._ramp_target = None
        self._ramp_start_time = None
        self._last_outside_band = None
        self._last_progress_time = None
    #}}}

    # -------------------------
    # Lifecycle
    # -------------------------
    # start_ramp: {{{ 
    def start_ramp(self, target_sp: float):
        """Call this right after issuing ramp_furnace()."""
        self._ramp_target = target_sp
        self._ramp_start_time = time.time()
        self._last_progress_time = self._ramp_start_time
    #}}}

    # -------------------------
    # Helpers
    # -------------------------
    # _get_arrays: {{{ 
    def _get_arrays(self):
        temps = self.ctrl.thermocouple_c_data
        sps = self.ctrl.setpoint_data
        times = self.ctrl.time_data
        return temps, sps, times
    #}}}
    # _get_protocol_or_default: {{{ 
    def _get_protocol_or_default(
            self, protocol: ExperimentProtocol | None
    ):
        p = self.params
        if protocol is None:
            return p
        # Build a lightweight view that mirrors FurnaceStateParams
        class View:
            pass
        v = View()
        v.settle_band = protocol.settle_band
        v.settle_time = protocol.settle_time
        v.settle_slope_window = protocol.settle_slope_window
        v.settle_slope_max = protocol.settle_slope_max

        v.ramp_end_threshold = protocol.ramp_end_threshold
        v.ramp_slope_window = protocol.ramp_slope_window
        v.ramp_slope_min = protocol.ramp_slope_min

        v.stall_min_progress = protocol.stall_min_progress
        v.stall_far_band = protocol.stall_far_band
        v.stall_time = protocol.stall_time
        return v
    #}}}

    # -------------------------
    # Ramp detection
    # -------------------------
    #  is_ramping: {{{ 
    def is_ramping(self, protocol: ExperimentProtocol | None = None) -> bool:
        """
        True while we consider the furnace to still be in a ramp toward _ramp_target.
        Uses SP proximity + temperature slope + hysteresis.
        """
        temps, sps, times = self._get_arrays()
        if self._ramp_target is None or len(temps) < 5 or len(sps) < 5:
            return False

        cfg = self._get_protocol_or_default(protocol)
        sp_now = sps[-1]
        t_now = times[-1]

        # 1. SP close enough to target → ramp done (SP side)
        if abs(sp_now - self._ramp_target) <= cfg.ramp_end_threshold:
            return False

        # 2. Temperature slope: if essentially flat and still far from target → suspicious
        window = min(cfg.ramp_slope_window, len(temps) - 1)
        if window >= 2:
            dT = temps[-1] - temps[-window]
            dt_min = (times[-1] - times[-window]) / 60.0
            slope = dT / dt_min if dt_min > 0 else 0.0
        else:
            slope = 0.0

        # If slope is still above minimum → clearly ramping
        if abs(slope) >= cfg.ramp_slope_min:
            self._last_progress_time = t_now
            return True

        # If slope is tiny but we are still far from target, we *might* be stalled,
        # but from the perspective of "ramping vs done", we say still ramping.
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
        if len(temps) < 20:
            return False

        cfg = self._get_protocol_or_default(protocol)
        sp = sps[-1]
        t_now = times[-1]

        # 1. Band check
        if abs(temps[-1] - sp) > cfg.settle_band:
            self._last_outside_band = t_now
            return False

        # Initialize if needed
        if self._last_outside_band is None:
            self._last_outside_band = t_now

        # 2. Slope check
        window = min(cfg.settle_slope_window, len(temps) - 1)
        if window >= 2:
            dT = temps[-1] - temps[-window]
            dt_min = (times[-1] - times[-window]) / 60.0
            slope = dT / dt_min if dt_min > 0 else 0.0
            if abs(slope) > cfg.settle_slope_max:
                self._last_outside_band = t_now
                return False

        # 3. Time-in-band check
        return (t_now - self._last_outside_band) >= cfg.settle_time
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

        cfg = self._get_protocol_or_default(protocol)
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

        if slope > cfg.stall_min_progress:
            self._last_progress_time = t_now
            return False

        return (t_now - self._last_progress_time) > cfg.stall_time
    #}}}

#}}}

