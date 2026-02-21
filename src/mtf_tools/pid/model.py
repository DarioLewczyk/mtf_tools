# Authorship: {{{ 
"""  
Written by: Dario C. Lewczyk
Date: 02/12/26
"""
#}}}
# Imports: {{{ 
import numpy as np
import pandas as pd
import hashlib
import importlib.resources as resources
from pathlib import Path
from typing import Tuple
from mtf_tools.pid.pid_importer import load_pid_csv
from mtf_tools.pid.fit import fit_polynomials
from scipy.interpolate import UnivariateSpline
from mtf_tools.runtime.experiment_protocol import ExperimentProtocol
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
# _hermite: {{{ 
def _hermite(x):
    # smoothstep-like Hermite
    return x*x*(3 - 2*x)
#}}}
# _blend_weight: {{{ 
def _blend_weight(T, T0, width):
    if T <= T0 - width:
        return 0.0
    if T >= T0 + width:
        return 1.0
    x = (T - (T0 - width)) / (2*width)
    return _hermite(x)
#}}}
# BasePIDModel: {{{ 
class BasePIDModel: 
    def __init__(self):
        self._loaded_filename = None
        self._temps = None
        self._kp = None
        self._ki = None
        self._kd = None
        self.sources = {
            'normal': 'pid_calibration_02_2026.csv',
            'aggressive': 'aggr_pid_calibration_02_2026.csv',
        }
        self._loaded_hash = None

    # _resolve_filename: {{{ 
    def _resolve_filename(self, protocol:ExperimentProtocol, pid_source):
        if protocol is None:
            return self.sources.get('normal')  
        # pid_source is already resolved per-stage by controller 
        csv = self.sources.get(pid_source)
        if csv is not None:
            return csv
        else:
            print(f'[PID] PID Source "{pid_source}" is not defined')
            print('[PID] PID defaulting to "normal"')
            return self.sources.get('normal')
    #}}}
    # _hash_file: {{{ 
    def _hash_file(self, filename):
        path = resources.files("mtf_tools.pid.data").joinpath(filename)
        data = path.read_bytes()
        return hashlib.sha256(data).hexdigest()

    #}}}        
    # _load_csv: {{{ 
    def _load_csv(self, filename):
        temps, kp, ki, kd = load_pid_csv(filename)
        self._temps = temps
        self._kp = kp
        self._ki = ki
        self._kd = kd
        self._loaded_filename = filename
        self._loaded_hash = self._hash_file(filename)
    #}}}
    # ensure_loaded: {{{ 
    def ensure_loaded(self, protocol:ExperimentProtocol, pid_source):
        filename = self._resolve_filename(protocol, pid_source)
        file_hash = self._hash_file(filename)

        if filename != self._loaded_filename or file_hash != self._loaded_hash:
            self._load_csv(filename) 
            return True # CSV changed -> Subclass recalc
        return False # CSV unchanged
    #}}}
    # get_pid: TO BE OVERWRITTEN BY SUBCLASSES: {{{ 
    # Subclasses override this
    def get_pid(self, T, ctrl):
        raise NotImplementedError
    #}}}
    # resolve_pid_source: {{{
    def resolve_pid_source(self, ctrl):
        """
        Determine which PID source to use.
        Works with or without an ExperimentProtocol.
        """
        protocol = getattr(ctrl, "current_protocol", None)
        if protocol is None:
            return "normal"
        
        stage = getattr(ctrl, "current_stage_index", 0)
        return protocol.get_pid_source_for_stage(stage)
    # }}}

#}}}
# PIDModel: {{{ 
class PIDModel(BasePIDModel):
    def __init__(self):
        super().__init__()
        self.kp_poly = None
        self.ki_poly = None
        self.kd_poly = None
    # _fit_polynomials: {{{ 
    def _fit_polynomials(self):
        self.kp_poly = np.poly1d(np.polyfit(self._temps, self._kp, 3))
        self.ki_poly = np.poly1d(np.polyfit(self._temps, self._ki, 3))
        self.kd_poly = np.poly1d(np.polyfit(self._temps, self._kd, 3))
    #}}}
    # get_pid: {{{ 
    def get_pid(self, T, ctrl) -> Tuple[float, float, float]:
        pid_source = self.resolve_pid_source(ctrl)
        protocol = getattr(ctrl, "current_protocol", None)

        csv_changed = self.ensure_loaded(protocol, pid_source)
        
        #If CSV changed refit
        if csv_changed or self.kp_poly is None:
            self._fit_polynomials()
                
        return (
            float(self.kp_poly(T)),
            float(self.ki_poly(T)),
            float(self.kd_poly(T)),
        )
    #}}}  

#}}}
# PiecewisePIDModel: {{{ 
class PiecewisePIDModel(BasePIDModel):
    def __init__(
        self, 
        T_blend_low=200, 
        T_blend_high=300, 
        deg_low=2, 
        deg_high=3
    ):
        super().__init__()
        self.TL = T_blend_low
        self.TH = T_blend_high
        self.deg_low = deg_low
        self.deg_high = deg_high

        self.P_low_poly = None
        self.P_high_poly = None
        self.I_low_poly = None
        self.I_high_poly = None
        self.D_low_poly = None
        self.D_high_poly = None
    # fit_piecewise: {{{ 
    def _fit_piecewise(self):
        temps = self._temps
        kp_vals = self._kp
        ki_vals = self._ki
        kd_vals = self._kd

        low_mask  = temps <= self.TL
        high_mask = temps >= self.TH
        # P: {{{ 
        self.P_low_poly  = np.poly1d(
            np.polyfit(
                temps[low_mask],  
                kp_vals[low_mask],  
                self.deg_low
            )
        )
        self.P_high_poly = np.poly1d(
            np.polyfit(
                temps[high_mask], 
                kp_vals[high_mask], 
                self.deg_high
            )
        )
        #}}}
        # I: {{{ 
        self.I_low_poly  = np.poly1d(
            np.polyfit(
                temps[low_mask],  
                ki_vals[low_mask],  
                self.deg_low
            )
        )
        self.I_high_poly = np.poly1d(
            np.polyfit(
                temps[high_mask], 
                ki_vals[high_mask], 
                self.deg_high
            )
        )
        #}}}
        # D: {{{ 
        self.D_low_poly  = np.poly1d(
            np.polyfit(
                temps[low_mask],  
                kd_vals[low_mask],  
                self.deg_low
            )
        )
        self.D_high_poly = np.poly1d(
            np.polyfit(
                temps[high_mask], 
                kd_vals[high_mask], 
                self.deg_high
            )
        )
        #}}}
    #}}}
    # w: {{{ 
    def w(self, T):
        if T <= self.TL: return 0.0
        if T >= self.TH: return 1.0
        return (T - self.TL) / (self.TH - self.TL)
    #}}}
    # blend: {{{ 
    def blend(self, low, high, T):
        w = self.w(T)
        return (1 - w)*low(T) + w*high(T)
    #}}}
    # get_pid: {{{
    def get_pid(self, T, ctrl) -> Tuple[float,float,float]:
        """
        Unified signature:
        - Works with or without an ExperimentProtocol
        - Resolves pid_source internally
        - Ensures CSV is loaded
        - Fits piecewise polynomials if needed
        """
        pid_source = self.resolve_pid_source(ctrl)
        protocol = getattr(ctrl, "current_protocol", None)

        csv_changed = self.ensure_loaded(protocol, pid_source)

        # -----------------------------------------
        # Fit polynomials if CSV changed or not ready
        # -----------------------------------------
        if csv_changed or self.P_low_poly is None:
            self._fit_piecewise()

        # -----------------------------------------
        # Compute blended PID
        # -----------------------------------------
        P = self.blend(self.P_low_poly,  self.P_high_poly,  T)
        I = self.blend(self.I_low_poly,  self.I_high_poly,  T)
        D = self.blend(self.D_low_poly,  self.D_high_poly,  T)

        return float(max(P, 0)), float(max(I, 0)), float(max(D, 0))
    # }}}

#}}}
# BlendedPIDModel: {{{ 
class BlendedPIDModel(BasePIDModel):
    def __init__(self, T0=300, width=20, s_low=0.1, s_high=0.1):
        super().__init__()
        self.T0 = T0
        self.width = width
        self.s_low = s_low
        self.s_high = s_high

        self._splines_ready = False
    # _fit_splines: {{{ 
    def _fit_splines(self):
        temps = self._temps
        kp_vals = self._kp
        ki_vals = self._ki
        kd_vals = self._kd

        low_mask  = temps <= self.T0
        high_mask = temps >= self.T0

        # P: {{{ 
        self.kp_low  = _safe_spline(
            temps[low_mask],  
            kp_vals[low_mask],  
            s=self.s_low
        )
        self.kp_high = _safe_spline(
            temps[high_mask], 
            kp_vals[high_mask], 
            s=self.s_high
        )
        #}}}
        # I: {{{ 
        self.ki_low  = _safe_spline(
            temps[low_mask],  
            ki_vals[low_mask],  
            s=self.s_low
        )
        self.ki_high = _safe_spline(
            temps[high_mask], 
            ki_vals[high_mask], 
            s=self.s_high
        )
        #}}}
        # D: {{{ 
        self.kd_low  = _safe_spline(
            temps[low_mask],  
            kd_vals[low_mask],  
            s=self.s_low
        )
        self.kd_high = _safe_spline(
            temps[high_mask], 
            kd_vals[high_mask], 
            s=self.s_high
        )
        #}}}
        self._splines_ready = True
    #}}}
    # hermite: {{{ 
    def hermite(self, x):
        return x*x*(3 - 2*x)

    #}}}
    # w: {{{ 
    def w(self, T):
        if T <= self.T0 - self.width: return 0.0
        if T >= self.T0 + self.width: return 1.0
        x = (T - (self.T0 - self.width)) / (2*self.width)
        return self.hermite(x)
    #}}}
    # blend: {{{ 
    def blend(self, low, high, T):
        w = self.w(T)
        if w == 0: return low(T)
        if w == 1: return high(T)

        L0 = low(self.T0)
        H0 = high(self.T0)
        L1 = low.derivative()(self.T0)
        H1 = high.derivative()(self.T0)

        return (1-w)*(L0 + L1*(T - self.T0)) + w*(H0 + H1*(T - self.T0))
    #}}}
    # get_pid: {{{ 
    def get_pid(self, T, ctrl) -> Tuple[float,float,float]:
        pid_source = self.resolve_pid_source(ctrl)
        protocol = getattr(ctrl, "current_protocol", None)

        csv_changed = self.ensure_loaded(protocol, pid_source)

        if csv_changed or not self._splines_ready:
            self._fit_splines()

        kp = self.blend(self.kp_low, self.kp_high, T)
        ki = self.blend(self.ki_low, self.ki_high, T)
        kd = self.blend(self.kd_low, self.kd_high, T)

        return (
            float(max(float(kp), 0)), 
            float(max(float(ki), 0)), 
            float(max(float(kd), 0))
        )
    #}}}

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
