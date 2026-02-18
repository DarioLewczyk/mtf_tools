import numpy as np
from scipy.interpolate import UnivariateSpline

def fit_polynomials(temps, kp_vals, ki_vals, kd_vals, deg = 5):
    kp_coeffs = np.polyfit(temps, kp_vals, deg=deg)
    ki_coeffs = np.polyfit(temps, ki_vals, deg=deg)
    kd_coeffs = np.polyfit(temps, kd_vals, deg=deg)
    return kp_coeffs, ki_coeffs, kd_coeffs

def fit_splines(temps, kp_vals, ki_vals, kd_vals):
    kp_spline = UnivariateSpline(temps, kp_vals, s=0.5)
    ki_spline = UnivariateSpline(temps, ki_vals, s=0.5)
    kd_spline = UnivariateSpline(temps, kd_vals, s=0.5)
    return kp_spline, ki_spline, kd_spline

