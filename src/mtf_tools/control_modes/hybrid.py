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
        if self.ramp_rate is None:
            self.ramp_rate = rr
            #print(f"[HYBRID.start] WARNING: ramp_rate was None, using stage rr={rr}")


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
        #print("\n[HYBRID.update] -----------------------------")
        #print(f"[HYBRID.update] handed_off={self.handed_off}")
        #print(f"[HYBRID.update] ramp_rate={self.ramp_rate}")
        #print(f"[HYBRID.update] start_temp={self.start_temp}")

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
        #print(f"[HYBRID.update] V_ff={V_ff}")

        if V_ff is None:
            print("[Hybrid] Voltage model returned None, Using fallback")
            V_ff = 0.05 * ctrl._const.psu_max_voltage

        pct_ff = self.model.clamp_pct(self.model.voltage_to_pct(V_ff))
        #print(f"[HYBRID.update] pct_ff(before clamp)={self.model.voltage_to_pct(V_ff) if V_ff is not None else None}")

    
        # --- 5. Estimate slope (dT/dt) ---
        now = time.time()
        dt_min = (now - self.last_time) / 60.0
        dT = T_actual - self.last_temp
        slope = dT / dt_min if dt_min > 0 else 0.0
    
        self.last_temp = T_actual
        self.last_time = now
    
        # --- 6. Kick-start or normal feedforward ---
        kick_threshold = 20.0   # °C below target to trigger boost
        boost_factor = 1.5 # 50% larger than feedforward

        if T_actual < T_target - kick_threshold:
            # Furnace is cold and lagging → kick-start
            pct = pct_ff * boost_factor
        else:
            # Furnace is tracking reasonably → use pure feedforward
            pct = pct_ff

    
        pct = self.model.clamp_pct(pct)
        #print(f"[HYBRID.update] pct={pct}")
        #print(f"[HYBRID.update] run_state.control_mode={ctrl.run_state.control_mode}")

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
             
            # 1. Switch to PID mode
            ctrl.output3_mode = 1
            # 2. Set the setpoint in the LS336 to the current temp
            ctrl.setpoint = T_actual 
            # 3. snap to the setpoint
            ctrl.ramp_rate = 1000 # Need PID Mode to instantly go to the current 
            

            # 4. Use stage-specific PID mode/source via controller's calibration
            ctrl.update_pid_prms(ctrl.temperature_c_degc, silent=True)

            # 5. Start adaptive PID with protocol's update rate
            protocol = getattr(ctrl, "current_protocol", None)
            update_rate = getattr(protocol, "pid_update_rate", 1.0)
            ctrl.start_adaptive_pid(update_rate=update_rate)
 
            # 6. Update run_state so plotting switches to LS336 truth
            rs = ctrl.run_state
            rs.control_mode = "pid"          # <-- THIS IS THE IMPORTANT ONE
            rs.pid_active = True
            rs.hybrid_handoff = True
            rs.manual_pct_cmd = None
            rs.target_temp = ctrl.setpoint   # now LS336 owns the target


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

