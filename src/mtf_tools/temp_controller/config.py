# Authorship: {{{  
"""  
Written by: Dario C. Lewczyk
Date: 02/06/2026
"""
#}}}
from dataclasses import dataclass

@dataclass(frozen=True)
class FurnaceLimits:
    """Physical and safety limits for the furnace."""
    ramp_rate_limit: float = 1000.0  # K/min
    setpoint_limit: float = 1250.0   # °C

@dataclass(frozen=True)
class FurnaceConstants:
    """Static constants for the furnace + PSU."""
    psu_max_voltage: float = 33.0
    input_c_units: str = "c"  # controller expects °C for setpoint
    # For TC D units: beamline uses K, local uses C

