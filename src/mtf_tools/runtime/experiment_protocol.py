# Imports: {{{ 
import yaml
from dataclasses import dataclass, field, asdict
from typing import List
import numpy as np
#}}}
# NOTES ON USAGE: {{{ 
""" 
Dark Management: 
    Case 1: Only darks every x seconds during an experiment: 

        protocol.dark_window = 120
        protocol.darks_during_hold = True
        
    Case 2: One dark for whole experiment:
        protocol.initial_dark = True
        protocol.darks_during_ramp = False
        protocol.darks_during_hold = False
        protocol.dark_window = float("inf")

    Case 3:  Darks but not so often
        protocol.darks_during_ramp = True
        protocol.dark_window = 300  # refresh every 5 minutes

    Case 4: Darks only at stage boundaries
        self.dark.collect_dark(protocol.exposure_time)



"""
#}}}
# ExperimentProtocol: {{{  
@dataclass
class ExperimentProtocol:
    # Required furnace program
    setpoints: List[float]
    ramp_rates: List[float]
    hold_times: List[float]

    # PID Protocol
    # polynomial: normal poly fit throughout range
    # blended: blended low and high regime
    # manual: does not update PID automatically
    pid_mode:str = 'polynomial'

    # Naming
    experiment_name:str = "Experiment" # Used for thermometry logs
    
    # Optional parameters with good defaults
    exposure_time: int = 6
    delay_between_measurements: float = 0.5
    pid_update_rate: float = 1.0
    overshoot_limit: float = 50
    log_plt_interval: float = 3
    
    # Automatic detection parameters
    use_auto_ramp_detection:bool = True 
    use_auto_settle_detection:bool = True

    # Stall Detection Parameters
    stall_min_progress: float = 0.2 # °C/min minimum slope to count as progress
    stall_far_band: float = 10.0 # only consider stall if >10°C away from SP
    stall_time: float = 300 # seconds without progress → stall
    
    # Ramp Detection Parameters
    ramp_end_threshold: float = 0.1        # °C difference to declare ramp complete
    ramp_slope_window: int = 10            # samples for slope calculation
    ramp_slope_min: float = 0.03           # °C/min minimum slope to count as ramping
    ramp_sp_threshold: float = 0.2         # °C SP change threshold (fallback)

    # Settling detection parameters
    settle_band: float = 1.0          # °C window around setpoint
    settle_time: float = 30.0         # seconds inside band required to declare settled
    settle_slope_window: int = 10     # samples for slope check
    settle_slope_max: float = 0.02    # °C/min max slope allowed while settled

    

    # Dark collection options
    initial_dark: bool = True
    darks_during_ramp: bool = False
    darks_during_hold: bool = False
    interval_for_darks: int = 5
    dark_window:float = 300 # seconds


 
    # validate: {{{ 
    def validate(self):
        if not (len(self.setpoints) == len(self.ramp_rates) == len(self.hold_times)):
            raise ValueError("setpoints, ramp_rates, and hold_times must have equal length")
    #}}}
    # save: {{{ 
    def save(self, path: str):
        with open(path, "w") as f:
            yaml.safe_dump(asdict(self), f)
    #}}}
    # load: {{{ 
    @classmethod
    def load(cls, path: str):
        with open(path, "r") as f:
            data = yaml.safe_load(f)
        return cls(**data)
    #}}}
    # segmented_ramp: {{{ 
    @classmethod
    def segmented_ramp(
        cls,
        start: float,
        end: float,
        ramp_rate: float,
        hold_time: float,
        segment_size: float = 100,
        name: str = "Experiment", 
        **kwargs
    ):
        """
        Generate a segmented ramp from start → end with segments of size segment_size.
        Always includes start and end explicitly.
        """
    
        # Determine direction (+1 for heating, -1 for cooling)
        direction = 1 if end > start else -1
    
        # Build intermediate setpoints
        setpoints = [] 
        current = start 
        while True:
            if len(setpoints) == 0:
                setpoints.append(current)
            else:
                next_sp = current + direction * segment_size
    
                # If next_sp would overshoot end, stop
                if (direction == 1 and next_sp >= end) or (direction == -1 and next_sp <= end):
                    break
    
                setpoints.append(next_sp)
                current = next_sp
    
        # Always append the final end point
        setpoints.append(end)
         
        # Build ramp/hold lists
        ramp_rates = [ramp_rate] * (len(setpoints) - 1)
        hold_times = [hold_time] * (len(setpoints) - 1)
    
        return cls(
            setpoints=setpoints,      # controller expects targets only
            ramp_rates=ramp_rates,
            hold_times=hold_times,
            experiment_name=name, 
            **kwargs
        )

    #}}}
    # multi_step: {{{ 
    @classmethod
    def from_steps(cls, steps, name="Experiment", **kwargs):
        """
        Constructor to quickly make a protocol from steps
        Order is: SP, RR, HT
        
        steps: A list of 3-tuples
            steps = [(setpoint, ramp_rate, hold_time), ...]
        """
        setpoints = [s[0] for s in steps]
        ramp_rates = [s[1] for s in steps]
        hold_times = [s[2] for s in steps]
    
        return cls(
            setpoints=setpoints,
            ramp_rates=ramp_rates,
            hold_times=hold_times,
            experiment_name=name, 
            **kwargs
        )

    #}}}
    # from_segments: {{{ 
    @classmethod
    def from_segments(cls, segments, name="Experiment"):
        """
        segments = [
            {"sp": 200, "rr": 50, "ht": 5},
            {"sp": 400, "rr": 25, "ht": 10},
        ]
        """
        return cls(
            setpoints=[s["sp"] for s in segments],
            ramp_rates=[s["rr"] for s in segments],
            hold_times=[s["ht"] for s in segments],
            experiment_name=name,
        )

    #}}}

#}}}
