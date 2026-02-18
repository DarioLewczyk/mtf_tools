# Authorship: {{{ 
"""  
Written by: Dario C. Lewczyk
Date: 02/12/26
"""
#}}}
# Imports: {{{ 
import numpy as np
import pandas as pd
from pathlib import Path
from mtf_tools.pid.pid_importer import load_pid_csv
from mtf_tools.pid.fit import fit_polynomials
from scipy.interpolate import UnivariateSpline
#}}}
# _safe_spline: {{{ 
def _safe_spline(x, y, s, k=3):
    m = len(x)
    if m <= 1:
        raise ValueError("Not enough points to fit a spline")
    if m <= k:
        k = m - 1
    return UnivariateSpline(x, y, s=s, k=k)

#}}}
def _hermite(x):
    # smoothstep-like Hermite
    return x*x*(3 - 2*x)

def _blend_weight(T, T0, width):
    if T <= T0 - width:
        return 0.0
    if T >= T0 + width:
        return 1.0
    x = (T - (T0 - width)) / (2*width)
    return _hermite(x)

# PIDModel: {{{ 

class PIDModel:
    def __init__(self):
        temps, kp_vals, ki_vals, kd_vals = load_pid_csv()
        kp_coeffs, ki_coeffs, kd_coeffs = fit_polynomials(
            temps, kp_vals, ki_vals, kd_vals
        )
        self.kp_poly = np.poly1d(kp_coeffs)
        self.ki_poly = np.poly1d(ki_coeffs)
        self.kd_poly = np.poly1d(kd_coeffs)

    def get_pid(self, T):
        return (
            float(self.kp_poly(T)),
            float(self.ki_poly(T)),
            float(self.kd_poly(T)),
        )

#}}}
# PiecewisePIDModel: {{{ 
class PiecewisePIDModel:
    """
    Two independent polynomial fits (low-T and high-T),
    with a simple linear blend between T_blend_low and T_blend_high.
    """

    def __init__(self,
                 T_blend_low=200,
                 T_blend_high=300,
                 deg_low=2,
                 deg_high=3):

        temps, kp_vals, ki_vals, kd_vals = load_pid_csv()
        temps = np.asarray(temps, float)

        self.TL = T_blend_low
        self.TH = T_blend_high

        # Masks
        low_mask  = temps <= T_blend_low
        high_mask = temps >= T_blend_high

        # Extract regions
        T_low  = temps[low_mask]
        T_high = temps[high_mask]

        P_low  = kp_vals[low_mask]
        P_high = kp_vals[high_mask]

        I_low  = ki_vals[low_mask]
        I_high = ki_vals[high_mask]

        D_low  = kd_vals[low_mask]
        D_high = kd_vals[high_mask]

        # Fit low/high polynomials
        self.P_low_poly  = np.poly1d(np.polyfit(T_low,  P_low,  deg_low))
        self.P_high_poly = np.poly1d(np.polyfit(T_high, P_high, deg_high))

        self.I_low_poly  = np.poly1d(np.polyfit(T_low,  I_low,  deg_low))
        self.I_high_poly = np.poly1d(np.polyfit(T_high, I_high, deg_high))

        self.D_low_poly  = np.poly1d(np.polyfit(T_low,  D_low,  deg_low))
        self.D_high_poly = np.poly1d(np.polyfit(T_high, D_high, deg_high))

    # Linear weight between TL and TH
    def w(self, T):
        if T <= self.TL:
            return 0.0
        if T >= self.TH:
            return 1.0
        return (T - self.TL) / (self.TH - self.TL)

    def blend(self, low, high, T):
        w = self.w(T)
        return (1 - w)*low(T) + w*high(T)

    def get_pid(self, T):
        P = self.blend(self.P_low_poly, self.P_high_poly, T)
        I = self.blend(self.I_low_poly, self.I_high_poly, T)
        D = self.blend(self.D_low_poly, self.D_high_poly, T)
        if I <0: 
            I = 0
        if P <0:
            P = 0
        if D <0:
            D = 0
        return float(P), float(I), float(D)

#}}}
# BlendedPIDModel: {{{ 
class BlendedPIDModel:
    """
    Low‑T spline + high‑T spline with derivative‑matched Hermite blending.
    This preserves high‑T curvature and eliminates wiggles.
    """

    def __init__(self, T0=300, width=20, s_low=0.1, s_high=0.1):
        temps, kp_vals, ki_vals, kd_vals = load_pid_csv()

        low_mask  = temps <= T0
        high_mask = temps >= T0

        # Fit splines
        self.kp_low  = _safe_spline(temps[low_mask],  kp_vals[low_mask],  s=s_low)
        self.kp_high = _safe_spline(temps[high_mask], kp_vals[high_mask], s=s_high)

        self.ki_low  = _safe_spline(temps[low_mask],  ki_vals[low_mask],  s=s_low)
        self.ki_high = _safe_spline(temps[high_mask], ki_vals[high_mask], s=s_high)

        self.kd_low  = _safe_spline(temps[low_mask],  kd_vals[low_mask],  s=s_low)
        self.kd_high = _safe_spline(temps[high_mask], kd_vals[high_mask], s=s_high)

        self.T0 = T0
        self.width = width

    # Hermite window
    def hermite(self, x):
        return x*x*(3 - 2*x)

    def w(self, T):
        if T <= self.T0 - self.width:
            return 0.0
        if T >= self.T0 + self.width:
            return 1.0
        x = (T - (self.T0 - self.width)) / (2*self.width)
        return self.hermite(x)

    # Derivative‑matched blend
    def blend(self, low, high, T):
        w = self.w(T)

        if w == 0:
            return low(T)
        if w == 1:
            return high(T)

        # First‑order Taylor expansions around T0
        L0 = low(self.T0)
        H0 = high(self.T0)

        L1 = low.derivative()(self.T0)
        H1 = high.derivative()(self.T0)

        # Blend the Taylor expansions, not the raw curves
        blended = (1-w)*(L0 + L1*(T - self.T0)) + w*(H0 + H1*(T - self.T0))
        return blended

    def get_pid(self, T):
        kp = self.blend(self.kp_low, self.kp_high, T)
        ki = self.blend(self.ki_low, self.ki_high, T)
        kd = self.blend(self.kd_low, self.kd_high, T)
        return float(kp), float(ki), float(kd)

#}}}
# PythonPIDModel: {{{ 
class DataDrivenPIDModel:
    """
    Loads furnace step-test data from CSV and provides 
    temperature-dependent
    PI gains using IMC tuning with user-selected lambda and ki scaling.
    """

    def __init__(self, csv_path, lam_factor=0.2, ki_scale=0.5):
        self.csv_path = csv_path
        self.lam_factor = lam_factor
        self.ki_scale = ki_scale

        # Load and process data
        self.mid_T, self.K_vals, self.tau_vals = self._load_and_process()
        self.K_fit_coeffs = np.polyfit(self.mid_T, self.K_vals, deg=1)

        # Use average tau (your data shows tau ≈ constant)
        self.tau_avg = float(np.nanmean(self.tau_vals))

    # ------------------------------------------------------------
    # Load CSV and compute K(T) and tau(T)
    # ------------------------------------------------------------
    def _load_and_process(self):
        df = pd.read_csv(self.csv_path)

        # Expect columns: step, T_mid, dV, dT, K, tau
        mid_T = df["T_mid"].values
        K_vals = df["K"].values
        tau_vals = df["tau"].values

        return mid_T, K_vals, tau_vals

    # ------------------------------------------------------------
    # Evaluate K(T) from fitted polynomial
    # ------------------------------------------------------------
    def K_of_T(self, T):
        return np.polyval(self.K_fit_coeffs, T)

    # ------------------------------------------------------------
    # Main API: return kp, ki, kd for a given temperature
    # ------------------------------------------------------------
    def get_pid(self, T):
        K = self.K_of_T(T)
        tau = self.tau_avg

        lam = self.lam_factor * tau

        kp = tau / (K * lam)
        ki = (1.0 / tau) * self.ki_scale
        kd = 0.0

        return kp, ki, kd

#}}}
