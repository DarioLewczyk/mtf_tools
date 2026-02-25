# Imports: {{{ 
import yaml
import numpy as np
import importlib.resources as resources
import matplotlib.pyplot as plt
from mtf_tools.voltage_profiles.fitting import fit_voltage_profile
from mtf_tools.temp_controller.config import FurnaceConstants

#}}}
# Example Usage: {{{ 
""" 
model = VoltageProfileModel()

fit_10 = model.fit_and_add_profile(
    rate=10,
    times=times_10c,
    volts=volt_10c,
    start_idx=start_10c,
    end_idx=end_10c,
    deg=4
)
model.save()

V10 = model.get_profile(10) # 10C/min curve
voltage_at_600 = V10(600) # Extrap 600C/min curve

v = V10(time) # voltage at time 
"""
#}}}
# VoltageProfileModel: {{{ 
class VoltageProfileModel:
    def __init__(self, filename="voltage_profiles.yaml"):
        self.filename = filename
        self.data = self._load_yaml(filename)
        self._build_polynomials()
        self._const = FurnaceConstants() # SAFETY
    # ------------------------------------
    # Saving and Loading
    # ------------------------------------ 
    # _load_yaml: {{{ 
    def _load_yaml(self, filename):
        """ YAML MUST BE IN DATA DIR """
        path = resources.files(
            "mtf_tools.voltage_profiles.data").joinpath(filename)
        return yaml.safe_load(path.read_text())
    #}}}
    # save: {{{ 
    def save(self):
        path = resources.files(
            "mtf_tools.voltage_profiles.data").joinpath(self.filename)
        with open(path, "w") as f:
            yaml.safe_dump(self.data, f)
    #}}}
    # _build_polynomials: {{{ 
    def _build_polynomials(self):
        """ Loads and sorts known voltage profiles """
        self.profiles = {}
        for rate, info in self.data["profiles"].items():
            rate = float(rate)
            coeffs = info["coeffs"]
            self.profiles[rate] = np.poly1d(coeffs)

        self.known_rates = sorted(self.profiles.keys())
    #}}}
    # fit_and_add_profile: {{{ 
    def fit_and_add_profile(
        self, 
        rate, 
        times, volts, 
        start_idx, end_idx, 
        deg=4
    ):
        """ 
        Allows you to quickly add a new voltage profile to the working profiles

        rate: targeted rate (C/min)
        times: array of times (min)
        volts: array of volts (V)
        start_idx: where to start fitting
        end_idx: where to stop fitting 
        """
        fit = fit_voltage_profile(times, volts, start_idx, end_idx, deg)

        # Insert into YAML structure
        self.data["profiles"][str(rate)] = fit
    
        # Rebuild polynomials so the model is immediately usable
        self._build_polynomials()
    
        return fit

    #}}}
    # ------------------------------------
    # Core interpolation / extrapolation
    # ------------------------------------
    # get_voltage: {{{ 
    def get_voltage(self, ramp_rate, T_degC):
        """
        Return voltage at temperature T_degC for arbitrary ramp_rate.
        Interpolates the evaluated curves, not the coefficients.
        """
        rates = self.known_rates
        low = rates[0]
        high = rates[-1]

        #print(f"[VOLT] get_voltage(rate={ramp_rate}, T={T_degC})")
        #print(f"[VOLT] known_rates={self.known_rates}")


        try:
            V_low = float(self.profiles[low](T_degC))
            V_high = float(self.profiles[high](T_degC))
            #print(f"[VOLT] V_low={V_low}, V_high={V_high}")

        except Exception:
            print(f'[VoltageModel] Invalid polynomial eval at T = {T_degC}')
            return None
            
        # If poly returns nan or masked vals: 
        if V_low is None or V_high is None:
            return None
        if np.isnan(V_low) or np.isnan(V_high):
            return None
        w = (ramp_rate - low) / (high - low)
     
        return (1 - w) * V_low + w * V_high

    #}}}
    # get_profile: {{{ 
    def get_profile(self, ramp_rate):
        """
        Returns V(T): voltage as a function of temp (Deg C)
        """
        return lambda T_degC: self.get_voltage(ramp_rate, T_degC)
        
    #}}}
    # ----------------------------------------
    # Convenience tools
    # ----------------------------------------
    # evaluate_profile: {{{ 
    def evaluate_profile(self, ramp_rate, T_array):
        """ 
        This will give you voltages for a given array of Temps
        """
        V = self.get_profile(ramp_rate)
        return np.array([V(T) for T in T_array])
    #}}}
    # plot_profile: {{{ 
    def plot_profile(self, ramp_rate, T_min=25, T_max=1000, num=500): 
        T = np.linspace(T_min, T_max, num)
        V = self.evaluate_profile(ramp_rate, T)

        plt.plot(T, V, label=f"{ramp_rate} C/min")
        plt.xlabel("Temperature (°C)")
        plt.ylabel("Voltage (V)")
        plt.legend()
        plt.show()

    #}}}
    # available_rates: {{{ 
    def available_rates(self):
        return self.known_rates
    #}}}
    # add_profile: {{{  
    def add_profile(self, rate, coeffs, deg, r2, rmse):
        self.data["profiles"][str(rate)] = {
            "deg": deg,
            "coeffs": list(coeffs),
            "r2": float(r2),
            "rmse": float(rmse),
        }
        self._build_polynomials()
    #}}}
    # ----------------------------------------
    # SAFETY TOOLS 
    # ----------------------------------------
    # clamp_voltage:  {{{ 
    def clamp_voltage(self, V):
        Vmin = 0.0
        Vmax = self._const.psu_max_voltage
        return max(Vmin, min(Vmax, V))
    #}}}
    # voltage_to_pct: {{{ 
    def voltage_to_pct(self, V):
        V = self.clamp_voltage(V)
        return 100.0 * V / self._const.psu_max_voltage
    #}}}
    # clamp_pct: {{{ 
    def clamp_pct(self, pct):
        return max(0.0, min(100.0, pct))
    #}}}
       

#}}}
