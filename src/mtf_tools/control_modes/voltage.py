# Imports: {{{ 
from mtf_tools.control_modes.base import ControlStrategy
#}}}
# VoltageControlStrategy: {{{ 
class VoltageControlStrategy(ControlStrategy):
    """Open-loop voltage control via LS336 manual mode."""

    def __init__(self, voltage_pct):
        self.voltage_pct = voltage_pct

    def start(self, ctrl, sp, rr):
        ctrl.output3_mode = 3
        ctrl.manual_out = self.voltage_pct

        rs = ctrl.run_state
        rs.control_mode = "voltage"
        rs.stage_index = getattr(ctrl, "current_stage_index", 0)
        rs.pid_active = False
        rs.hybrid_handoff = False
        rs.manual_pct_cmd = self.voltage_pct
        rs.target_temp = None
        rs.target_ramp_rate = None

    def update(self, ctrl):
        pass

    def stop(self, ctrl):
        ctrl.manual_out = 0

#}}}
