#  Authorship: {{{ 
"""  
Written by: Dario C. Lewczyk
Date: 02-11-26
"""
#}}}
# Imports: {{{ 
import time
import threading
from dataclasses import dataclass
from mtf_tools.runtime.experiment_protocol import ExperimentProtocol
#}}}
# AutotuneParams{{{ 
@dataclass
class AutotuneParams:
    sp_threshold: float = 2.0        # °C change to detect ramp
    settle_band: float = 1.5         # ±°C for settling
    settle_time: float = 120.0       # seconds inside band
    target_overshoot: float = 2.0    # °C
    target_settling: float = 20.0    # minutes
    max_change_frac: float = 0.10    # 10% max PID change per iteration
#}}}
#  FurnaceAutotuner: {{{ 
class FurnaceAutotuner:
    """
    Automatic PID tuner for the MTFV5PID controller.
    Runs in its own thread and interacts with the controller
    through a clean interface.
    """

    def __init__(self, controller):
        self.ctrl = controller
        self.params = AutotuneParams()

        # State machine
        self.enabled = False
        self._state = "IDLE"
        self._ramp_start_idx = None
        self._autotune_thread = None
        self._stop_event = threading.Event()

    # -------------------------
    # Public API
    # -------------------------
    #  enable: {{{ 
    def enable(self, flag: bool = True):
        self.enabled = flag
        print(f"[Autotune] Enabled = {flag}")

    #}}}
    # start: {{{ 
    def start(self):
        if self._autotune_thread is None or not self._autotune_thread.is_alive():
            self._stop_event.clear()
            self._autotune_thread = threading.Thread(
                target=self._loop,
                daemon=True
            )
            self._autotune_thread.start()
            print("[Autotune] Thread started.")
    #}}}
    # stop: {{{ 
    def stop(self):
        if self._autotune_thread is not None:
            self._stop_event.set()
            self._autotune_thread.join(timeout=1.0)
            self._autotune_thread = None
            print("[Autotune] Thread stopped.")

    #}}}
    # is_ramping: {{{ 
    def is_ramping(self, protocol: ExperimentProtocol =None):
        sps = self.ctrl.setpoint_data
        temps = self.ctrl.thermocouple_c_data
        times = self.ctrl.time_data
    
        # If protocol not provided, fall back to internal params
        if protocol is None:
            sp_thresh = self.params.sp_threshold
            end_thresh = 0.1
            slope_window = 10
            slope_min = 0.05
        else:
            sp_thresh = protocol.ramp_sp_threshold
            end_thresh = protocol.ramp_end_threshold
            slope_window = protocol.ramp_slope_window
            slope_min = protocol.ramp_slope_min
        
        # 0. Pre-check
        if len(sps) < 10 or not hasattr(self.ctrl, "current_ramp_target"):
            # Not enough info yet -> Resume ramp
            return True
        # 1. Check if SP is close enough to target
        target = self.ctrl.current_ramp_target
        if abs(sps[-1] - target) <= end_thresh:
            return False
    
        # 2. Slope-based detection
        if len(sps) > slope_window:
            ds = sps[-1] - sps[-slope_window]
            dt = (times[-1] - times[-slope_window]) / 60.0
            slope = ds / dt if dt > 0 else 0
            if abs(slope) > slope_min:
                return True
    
        # 3. Fallback: SP difference over last few samples
        if len(sps) > 5 and abs(sps[-1] - sps[-5]) >= sp_thresh:
            return True
    
        return False

   #}}} 
   # is_settled: {{{
    def is_settled(self, protocol=None):
        temps = self.ctrl.thermocouple_c_data
        sps = self.ctrl.setpoint_data
        times = self.ctrl.time_data
    
        if len(temps) < 20:
            return False
    
        sp = sps[-1]
        t_now = times[-1]
    
        # Pull protocol parameters
        if protocol is None:
            band = self.params.settle_band
            settle_time = self.params.settle_time
            slope_window = 10
            slope_max = 0.02
        else:
            band = protocol.settle_band
            settle_time = protocol.settle_time
            slope_window = protocol.settle_slope_window
            slope_max = protocol.settle_slope_max
    
        # 1. Check if temperature is inside the band
        if abs(temps[-1] - sp) > band:
            # Reset timer
            self._last_outside_band = t_now
            return False
    
        # Initialize timer if needed
        if not hasattr(self, "_last_outside_band"):
            self._last_outside_band = t_now
    
        # 2. Check slope (temperature should not be drifting)
        if len(temps) > slope_window:
            dT = temps[-1] - temps[-slope_window]
            dt = (times[-1] - times[-slope_window]) / 60.0
            slope = dT / dt if dt > 0 else 0
    
            if abs(slope) > slope_max:
                # Still drifting → not settled
                self._last_outside_band = t_now
                return False
    
        # 3. Check if we've been inside the band long enough
        return (t_now - self._last_outside_band) >= settle_time
    
    #}}}
    # is_stalled: {{{ 
    def is_stalled(
        self,
        min_progress=0.2,      # °C/min minimum slope to count as progress
        far_band=10.0,         # only consider stall if >10°C away from SP
        stall_time=300         # seconds without progress → stall
    ):
        temps = self.ctrl.thermocouple_c_data
        sps = self.ctrl.setpoint_data
        times = self.ctrl.time_data
    
        if len(temps) < 20:
            return False
    
        sp = sps[-1]
        t_now = times[-1]
    
        # 1. Compute slope over last N seconds
        window = 10  # samples
        if len(temps) < window + 1:
            return False
    
        dT = temps[-1] - temps[-window]
        dt = (times[-1] - times[-window]) / 60.0  # minutes
        slope = dT / dt if dt > 0 else 0
    
        # 2. If we are close to the setpoint, slow movement is expected
        if abs(temps[-1] - sp) < far_band:
            return False
    
        # 3. Track last time we made progress
        if not hasattr(self, "_last_progress_time"):
            self._last_progress_time = t_now
    
        if slope > min_progress:
            self._last_progress_time = t_now
            return False
    
        # 4. If no progress for too long → stalled
        return (t_now - self._last_progress_time) > stall_time
    
    #}}}
    # -------------------------
    # Internal logic
    # -------------------------
    # _print_autotune_report: {{{ 
    def _print_autotune_report(self, metrics, new_pid):
        print("\n================ AUTOTUNE REPORT ================")
        print(f"Ramp start index:     {self._ramp_start_idx}")
        print(f"Final setpoint:       {metrics['final_sp']:.2f} °C")
        print(f"Peak temperature:     {metrics['peak_temp']:.2f} °C")
        print(f"Overshoot:            {metrics['overshoot']:.2f} °C")
        print(f"Settling time:        {metrics['settling_time']:.2f} min")
        print(f"Rise time:            {metrics['rise_time']:.2f} min")
        print(f"Ramp slope:           {metrics['slope']:.3f} °C/min")
        print("--------------------------------------------------")
        print(f"Old PID:              P={metrics['old_kp']:.3f}, "
            f"I={metrics['old_ki']:.3f}, D={metrics['old_kd']:.3f}")
        print(f"New PID:              P={new_pid['kp']:.3f}, "
            f"I={new_pid['ki']:.3f}, D={new_pid['kd']:.3f}")
        print("==================================================\n")

    #}}}
    #  _detect_ramp: {{{ 
    def _detect_ramp(self):
        sps = self.ctrl.setpoint_data
        if len(sps) < 5:
            return False

        # Compare last 5 samples to first of those 5
        if abs(sps[-1] - sps[-5]) >= self.params.sp_threshold:
            return True
        return False
    #}}}
    # _detect_settled: {{{ 
    def _detect_settled(self):
        temps = self.ctrl.thermocouple_c_data
        sps = self.ctrl.setpoint_data
        times = self.ctrl.time_data

        if len(temps) < 20:
            return False

        final_sp = sps[-1]
        lower = final_sp - self.params.settle_band
        upper = final_sp + self.params.settle_band

        # Find earliest time still within band
        recent_idx = -1
        t_now = times[-1]
        # loop through temps: {{{ 
        for i in range(len(temps)-1, -1, -1):
            if lower <= temps[i] <= upper:
                recent_idx = i
            else:
                break
        #}}}

        if recent_idx == -1:
            return False

        t_in_band = (t_now - times[recent_idx]) * 60.0  # minutes → seconds
        return t_in_band >= self.params.settle_time

    #}}}
    # _loop: {{{ 
    def _loop(self):
        while not self._stop_event.is_set():
            if not self.enabled:
                time.sleep(1)
                continue
    #}}}
            # -------------------------
            # State machine
            # -------------------------
            #  if IDLE: {{{ 
            if self._state == "IDLE":
                if self._detect_ramp():
                    self._state = "RAMPING"
                    self._ramp_start_idx = len(self.ctrl.time_data) - 5
                    print("[Autotune] Ramp detected.")
            #}}}
            # If RAMPING: {{{ 
            elif self._state == "RAMPING":
                if not self._detect_ramp():
                    # Freeze after ramp finishes
                    self.ctrl.freeze_pid() 
                    self._state = "SETTLING"
                    print("[Autotune] Ramp ended, waiting for settling.")
            #}}}
            # If SETTLING: {{{ 
            elif self._state == "SETTLING":
                if self._detect_settled():
                    self._state = "READY_TO_TUNE"
                    print("[Autotune] System settled, analyzing ramp.")
            #}}}
            #  if READY_TO_TUNE: {{{ 
            elif self._state == "READY_TO_TUNE":
                metrics = self.ctrl.analyze_last_ramp(
                    sp_threshold=self.params.sp_threshold,
                    settle_band=self.params.settle_band,
                )
                if metrics:
                    new_pid = self.ctrl.auto_adjust_pid_from_metrics(
                        metrics,
                        target_overshoot=self.params.target_overshoot,
                        target_settling=self.params.target_settling,
                        max_change_frac=self.params.max_change_frac,
                        apply= False,
                    )

                    # Print a clean report and apply PID: 
                    self._print_autotune_report(metrics, new_pid)
                    self.ctrl.set_pid(
                        new_pid['kp'],
                        new_pid['ki'],
                        new_pid['kd']
                    )
                    # 
                self.ctrl.unfreeze_pid()
                self._state = "IDLE"
                print("[Autotune] Tuning complete. Waiting for next ramp.")
            #}}}
            time.sleep(1)

#}}}
