LOCAL_PVS = {
    "chan_c_temp": "LS336:TEMP_C",
    "chan_d_temp": "LS336:TEMP_D",
    "setpoint": "LS336:SETP3",
    "setpoint_rbv": "LS336:SETP3_RBV", # Readback value for setpoint
    "ramp_rate": "LS336:RAMP3",
    "ramping": "RAMP3_ON",
    "range": "LS336:RANGE3",
    "kp": "LS336:P3",
    "ki": "LS336:I3",
    "kd": "LS336:D3",
    "heater_pct": "LS336:HEATER3_OUT",
    "autotune": "LS336:ATUNE3",
}
BL_PVS = {
    "chan_c_temp": "XF:28ID1-ES{LS336:1-Chan:C}T-I",
    "chan_d_temp": "XF:28ID1-ES{LS336:1-Chan:D}T-I",
    "setpoint": "XF:28ID1-ES{LS336:1-Out:3}T-SP",
    "ramp_rate": "XF:28ID1-ES{LS336:1-Out:3}Val:Ramp-SP",
    "ramp_rate_rbv": "XF:28ID1-ES{LS336:1-Out:3}Val:Ramp-SP-RB", # DO NOT YET KNOW
    "ramping": "XF:28ID1-ES{LS336:1-Out:3}Val:Ramp", # DO NOT YET KNOW
    "range": "XF:28ID1-ES{LS336:1-Out:3}Val:Range-Sts",
    "kp": "XF:28ID1-ES{LS336:1-Out:3}Gain:P-SP",
    "ki": "XF:28ID1-ES{LS336:1-Out:3}Gain:I-SP",
    "kd": "XF:28ID1-ES{LS336:1-Out:3}Gain:D-SP",
    "heater_pct": "XF:28ID1-ES{LS336:1-Out:3}Out:Man-RB",
    "autotune": "XF:28ID1-ES{LS336:1-Out:3}Out:Autotune", # DO NOT KNOW YET
}
