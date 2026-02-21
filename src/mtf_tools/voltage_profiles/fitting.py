import numpy as np
import yaml
from pathlib import Path

def fit_voltage_profile(times, volts, start_idx, end_idx, deg=4):
    """Fit a polynomial and compute R² and RMSE."""
    x = times[start_idx:end_idx]
    y = volts[start_idx:end_idx]

    coeffs = np.polyfit(x, y, deg)
    poly = np.poly1d(coeffs)

    y_pred = poly(x)
    ss_res = np.sum((y - y_pred)**2)
    ss_tot = np.sum((y - np.mean(y))**2)
    r2 = 1 - ss_res/ss_tot
    rmse = np.sqrt(np.mean((y - y_pred)**2))

    return {
        "deg": deg,
        "coeffs": coeffs.tolist(),
        "r2": float(r2),
        "rmse": float(rmse),
    }


def export_profiles_to_yaml(output_path, profiles_dict):
    """
    profiles_dict = {
        "5": {deg, coeffs, r2, rmse},
        "25": {...}
    }
    """
    data = {"profiles": profiles_dict}

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w") as f:
        yaml.safe_dump(data, f)

    print(f"[VoltageProfiles] Exported to {output_path}")

