import pandas as pd
import importlib.resources as resources
#from pathlib import Path
DEFAULT_PID_CSV = "pid_calibration_02_2026.csv"

def load_pid_csv(filename = None):
    if filename is None:
        filename = DEFAULT_PID_CSV
    with resources.files("mtf_tools.pid.data").joinpath(filename).open('r') as f:
        df = pd.read_csv(f, delimiter='\t') 
    return (
        df["SP"].values,
        df["P"].values,
        df["I"].values,
        df["D"].values,
    )

