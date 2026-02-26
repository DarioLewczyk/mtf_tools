LOCAL_PVS = {
    "chan_c_temp": "LS336:TEMP_C",
    "chan_d_temp": "LS336:TEMP_D",
    "setpoint": "LS336:SETP3",
    "setpoint_rbv": "LS336:SETP3_RBV", # Readback value for setpoint
    "ramp_rate": "LS336:RAMP3",
    "ramping": "LS336:RAMP3_ON",
    "range": "LS336:RANGE3",
    "kp": "LS336:P3",
    "ki": "LS336:I3",
    "kd": "LS336:D3",
    "heater_pct": "LS336:HEATER3_OUT",
    "manual_pct": "LS336:MANUAL3_OUT",
    "manual_pct_rbv": "LS336:MANUAL3_OUT_RBV", 
    "mode": "LS336:OUTMODE3",
    "mode_rbv": "LS336:OUTMODE3_RBV",

    "autotune": "LS336:ATUNE3",
    "autotune_rbv": "LS336:ATUNE3_RBV",
    "autotune_term": "LS336:ATUNE3_TERM",
    
    "tunest_raw":      "LS336:TUNEST3_RBV",       # raw multi-field string if you keep it
    "tunest_status":   "LS336:TUNEST3_STATUS",    # 0=idle, 1=running
    "tunest_stage":    "LS336:TUNEST3_STAGE",     # stage number
    "tunest_error":    "LS336:TUNEST3_ERROR",     # error code
    
}
BL_PVS = {
    #"chan_c_temp": "XF:28ID1-ES{LS336:1-Chan:C}T-I", # in K
    #"chan_d_temp": "XF:28ID1-ES{LS336:1-Chan:D}T-I", # in K
    "chan_c_temp": "XF:28ID1-ES{LS336:1-Chan:C}T:C-I", # in C
    "chan_d_temp": "XF:28ID1-ES{LS336:1-Chan:D}T:C-I", # in C
    "setpoint": "XF:28ID1-ES{LS336:1-Out:3}T-SP",
    "setpoint_rbv": "XF:28ID1-ES{LS336:1-Out:3}T-RB", #
    "ramp_rate": "XF:28ID1-ES{LS336:1-Out:3}Val:Ramp-SP",
    "ramp_rate_rbv": "XF:28ID1-ES{LS336:1-Out:3}Val:Ramp-RB", #
    "ramping": "XF:28ID1-ES{LS336:1-Out:3}Enbl:Ramp-Sel", #
    "range": "XF:28ID1-ES{LS336:1-Out:3}Val:Range-Sel", #
    "kp": "XF:28ID1-ES{LS336:1-Out:3}Gain:P-SP",
    "ki": "XF:28ID1-ES{LS336:1-Out:3}Gain:I-SP",
    "kd": "XF:28ID1-ES{LS336:1-Out:3}Gain:D-SP",
    "heater_pct": "XF:28ID1-ES{LS336:1-Out:3}Out-I", # IS NOT WHAT I WANT
    "manual_pct": "XF:28ID1-ES{LS336:1-Out:3}Out:Man-SP",
    "manual_pct_rbv": "XF:28ID1-ES{LS336:1-Out:3}Out:Man-RB", 
    "mode": "XF:28ID1-ES{LS336:1-Out:3}Mode-Sel", #
    "mode_rbv": "XF:28ID1-ES{LS336:1-Out:3}Mode-Sts", #

    "autotune": "XF:28ID1-ES{LS336:1-Out:3}Mode:ATune-Sel", # This is fine
    "autotune_rbv": "XF:28ID1-ES{LS336:1-Out:3}Mode:ATune-Sts", # This is fine
    "autotune_term": "", # DONT KNOW
    
    "tunest_raw":      "",  # DONT KNOW     # raw multi-field string if you keep it
    "tunest_status":   "",  # DONT KNOW  # 0=idle, 1=running
    "tunest_stage":    "",   # DONT KNOW  # stage number
    "tunest_error":    "",   # DONT KNOW  # error code
}
