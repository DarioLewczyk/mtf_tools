# Authorship: {{{ 
"""  
Written by: Dario C. Lewczyk
Date: 02/12/26
"""
#}}}
# Imports: {{{ 
import numpy as np
from pathlib import Path
from mtf_tools.pid.pid_importer import load_pid_csv
from mtf_tools.pid.fit import fit_polynomials
#}}}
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
