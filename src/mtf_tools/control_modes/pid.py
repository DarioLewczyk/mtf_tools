# Imports: {{{ 
from mtf_tools.control_modes.base import ControlStrategy
import time
#}}}
# PIDControllerStrategy: {{{ 
class PIDControlStrategy(ControlStrategy):
    """Uses the Lakeshore 336 PID Mode"""

    def __init__(self, manual_pct=None):
        self.manual_pct = manual_pct

    # start: {{{ 
    def start(self, ctrl, sp, rr):
        rs = ctrl.run_state
        rs.control_mode = "pid"
        rs.stage_index = getattr(ctrl, "current_stage_index", 0)
        rs.pid_active = True
        rs.hybrid_handoff = False
        rs.manual_pct_cmd = None
        rs.target_temp = sp
        rs.target_ramp_rate = rr

        # OPTIONAL: Manual boost
        if self.manual_pct is not None:
            ctrl.manual_out = self.manual_pct
            rs.manual_pct_cmd = self.manual_pct
            time.sleep(.5)
            print(f'[PIDStrategy] Applied manual boost: {self.manual_pct}%')
        else:
            pass
            if ctrl.manual_out != 0:
                print(f'[PIDStrategy] MOut is currently: {ctrl.manual_out}%')
                print('IF YOU WANT TO SET TO 0: do ctrl.manual_out = 0')
                #    ctrl.manual_out = 0

        ctrl.output3_mode = 1
        ctrl.ramp_furnace(setpoint=sp, ramp_rate=rr, start_adaptive_pid=False)
        ctrl.start_adaptive_pid(
            update_rate=getattr(ctrl.current_protocol, "pid_update_rate", 1.0)
        )
    #}}}
        
    # update: {{{ 
    def update(self, ctrl):
        pass
    #}}}

    # stop: {{{ 
    def stop(self, ctrl):
        ctrl.stop_pid_updater()
    #}}}

#}}}
