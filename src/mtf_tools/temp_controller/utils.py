# Authorship: {{{ 
"""  
Written by Dario C. Lewczyk
Date: 02/06/2026
"""
#}}}
# Imports: {{{ 
import numpy as np
#}}}
# k_to_c: {{{ 
def k_to_c(t: float, decimals: int = 2) -> float:
    return float(np.around(t - 273.15, decimals))
#}}}
# c_to_k: {{{ 
def c_to_k(t: float, decimals: int = 2) -> float:
    return float(np.around(t + 273.15, decimals))
#}}}

