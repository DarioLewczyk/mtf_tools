import pandas as pd
import importlib.resources as resources
#from pathlib import Path

def load_pid_csv():
    with resources.files("mtf_tools.pid.data").joinpath(
        'pid_calibration_02_2026.csv'
        ).open('r') as f:
        df = pd.read_csv(f, delimiter='\t') 
    return (
        df["SP"].values,
        df["P"].values,
        df["I"].values,
        df["D"].values,
    )

