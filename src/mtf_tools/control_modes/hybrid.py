# Imports: {{{ 
import time

from mtf_tools.control_modes.base import ControlStrategy
from mtf_tools.voltage_profiles.model import VoltageProfileModel
#}}}
# HybridRampStrategy: {{{  
class HybridRampStrategy(ControlStrategy):
    """ 
    Hybrid control:
    - Below handoff_temp: open-loop voltage feedforward in manual mode
    - After handoff_temp: LS336 PID with stage-specific PID mode/source
    """

    def __init__(
        self, 
        ramp_rate, 
        handoff_temp, 
        voltage_model: VoltageProfileModel | None = None,
    ):
        self.ramp_rate = ramp_rate
        self.handoff_temp = handoff_temp
        self.model = voltage_model or VoltageProfileModel()
        self.V = self.model.get_profile(ramp_rate)
        self.handed_off = False

    # start: {{{ 
    def start(self, ctrl, sp, rr):
        # Start in manual (open-loop) mode
        ctrl.output3_mode = 3  # manual mode
        self.start_time = time.time()
        self.handed_off = False
        self.start_temp = ctrl.temperature_c_degc
        self.last_temp = self.start_temp
        self.last_time = time.time()

        # Run-state bookkeeping
        rs = ctrl.run_state
        rs.control_mode = "hybrid"
        rs.stage_index = getattr(ctrl, "current_stage_index", 0)
        rs.pid_active = False
        rs.hybrid_handoff = False
        rs.manual_pct_cmd = None  # will be filled in update
        rs.target_temp = self.start_temp  # initial virtual target
        rs.target_ramp_rate = self.ramp_rate
    #}}}

    # update: {{{ 
    def update(self, ctrl):
        if self.handed_off:
            return
    
        elapsed_min = (time.time() - self.start_time) / 60.0
    
        # --- 1. Compute virtual target temperature ---
        T0 = self.start_temp
        T_target = T0 + self.ramp_rate * elapsed_min
    
        # --- 2. Read actual temperature ---
        T_actual = ctrl.temperature_c_degc
    
        # --- 3. Compute tracking error ---
        error = T_actual - T_target
    
        # --- 4. Compute feedforward voltage ---
        V_ff = self.V(T_target) # This is the current target
        pct_ff = self.model.clamp_pct(self.model.voltage_to_pct(V_ff))
    
        # --- 5. Estimate slope (dT/dt) ---
        now = time.time()
        dt_min = (now - self.last_time) / 60.0
        dT = T_actual - self.last_temp
        slope = dT / dt_min if dt_min > 0 else 0.0
    
        self.last_temp = T_actual
        self.last_time = now
    
        # --- 6. Dynamic correction ---
        pct = pct_ff
    
        # Overshoot correction
        if error > 0:
            pct -= min(20, 5 * error)  # tunable
            if slope > 0.05:
                pct -= 10
            if slope < 0:
                pct += 5
    
        # Undershoot correction
        elif error < -2:
            pct += min(10, -2 * error)
    
        pct = self.model.clamp_pct(pct)
        ctrl.manual_out = pct

        # Update run_state with virtual trajectory + command
        rs = ctrl.run_state
        rs.target_temp = T_target
        rs.target_ramp_rate = self.ramp_rate
        rs.manual_pct_cmd = pct
        rs.hybrid_handoff = False
    
        # --- 7. Handoff logic ---
        if T_actual >= self.handoff_temp: 
            self.handed_off = True
            ctrl.ramp_rate = 1000 # Need PID Mode to instantly go to the current 
            # Switch to PID mode
            ctrl.output3_mode = 1
            # Set the setpoint in the LS336 to the current temp
            ctrl.setpoint = T_actual 
            

            # Use stage-specific PID mode/source via controller's calibration
            ctrl.update_pid_prms(ctrl.temperature_c_degc, silent=True)

            # Start adaptive PID with protocol's update rate
            protocol = getattr(ctrl, "current_protocol", None)
            update_rate = getattr(protocol, "pid_update_rate", 1.0)
            ctrl.start_adaptive_pid(update_rate=update_rate)

            # Run-state: now PID is active, hybrid handoff done
            rs.pid_active = True
            rs.hybrid_handoff = True
            rs.manual_pct_cmd = None  # we stop commanding manual
            rs.target_temp = ctrl.setpoint  # now the “target” is the LS setpoint

            print(
                f"[Hybrid] Handoff at {ctrl.temperature_c_degc:.1f} °C "
                f"(handoff_temp={self.handoff_temp} °C)"
            )
            return "handoff"
    #}}}

    # stop: {{{ 
    def stop(self, ctrl):
        ctrl.stop_pid_updater()
    #}}}
#}}}

