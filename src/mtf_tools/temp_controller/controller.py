# Authorship: {{{ 
"""  
Written by Dario C. Lewczyk
Date: 02/06/2026
"""
#}}}
# Imports: {{{ 
from __future__ import annotations

import time
import threading
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional, List
from pathlib import Path

from epics import caget, caput

from mtf_tools.autotune.autotuner import FurnaceAutotuner
from mtf_tools.temp_controller.pvs import BL_PVS, LOCAL_PVS
from mtf_tools.temp_controller.utils import k_to_c, c_to_k
from mtf_tools.temp_controller.config import FurnaceLimits, FurnaceConstants
from mtf_tools.temp_logging.logger import MTFLogger
from mtf_tools.temp_logging.plotter import MTFPlotter
from mtf_tools.pid.model import PIDModel, BlendedPIDModel, PiecewisePIDModel
from mtf_tools.temp_controller.furnace_state import FurnaceStateDetector, FurnaceRunState
from mtf_tools.temp_logging.furnace_data import FurnaceData

#}}}
# pv_exists: {{{ 
def pv_exists(pvname:str) -> bool:
    try:
        print(pvname, caget(pvname))
        val = caget(pvname, timeout=0.2)
        return val is not None
    except Exception:
        return False
#}}}
# PV: {{{ 

@dataclass
class PV:
    """Simple wrapper for EPICS PVs."""
    read: str
    write: Optional[str] = None

    def get(self) -> float:
        return caget(self.read)

    def put(self, value: float) -> float:
        if self.write is None:
            raise RuntimeError(f"PV {self.read} is read-only")
        caput(self.write, value)
        time.sleep(0.02)
        return self.get()
#}}}
# NullPV: {{{ 
@dataclass
class NullPV:
    """ 
    Fallback PV used when a real PV doesn't exist
    """
    def __init__(self, name:str):
        self.name = name
    def get(self):
        return None
    def put(self,value):
        raise RuntimeError(f"PV '{self.name}' is not available in this IOC")
#}}}
# MTFPVConfig: {{{ 
class MTFPVConfig:
    """
    Handles initialization and definition of all PVs used by the controller.
    mode = 0 → beamline PVs
    mode = 1 → local PVs
    """

    def __init__(self, mode: int) -> None:
        if mode == 0:
            pvs = BL_PVS
        elif mode == 1:
            pvs = LOCAL_PVS
        else:
            raise ValueError("Mode must be 0 (beamline) or 1 (local)")


        # Here we keep them as raw strings; you can also wrap them as PV objects if you prefer.
        self.heater_pct = self._make_pv(pvs["heater_pct"])
        self.manual_pct = self._make_pv(pvs["manual_pct"], pvs["manual_pct"])
        self.manual_pct_rbv = self._make_pv(pvs["manual_pct_rbv"])
        self.chan_c_temp = self._make_pv(pvs["chan_c_temp"])
        self.chan_d_temp = self._make_pv(pvs["chan_d_temp"])
     
        self.ramp_rate = self._make_pv(pvs["ramp_rate"], pvs["ramp_rate"])
        self.ramping = self._make_pv(pvs["ramping"], pvs["ramping"])
     
        self.setpoint = self._make_pv(pvs["setpoint_rbv"], pvs["setpoint"])
        self.setpoint_rbv = self._make_pv(pvs["setpoint_rbv"])
     
        self.range = self._make_pv(pvs["range"], pvs["range"])
        self.mode = self._make_pv(pvs["mode"], pvs["mode"])
        self.mode_rbv = self._make_pv(pvs["mode_rbv"])
     
        self.kp = self._make_pv(pvs["kp"], pvs["kp"])
        self.ki = self._make_pv(pvs["ki"], pvs["ki"])
        self.kd = self._make_pv(pvs["kd"], pvs["kd"])
     
        self.autotune = self._make_pv(pvs["autotune"], pvs["autotune"])
        self.autotune_rbv = self._make_pv(pvs["autotune_rbv"])
        self.autotune_term = self._make_pv(pvs["autotune_term"], pvs["autotune_term"])
     
        self.tunest_status = self._make_pv(pvs["tunest_status"])
        self.tunest_stage = self._make_pv(pvs["tunest_stage"])
        self.tunest_error = self._make_pv(pvs["tunest_error"])
    
    # _make_pv: {{{ 
    def _make_pv(self, read_name: str, write_name: str | None = None):
        if read_name and pv_exists(read_name):
            return PV(read=read_name, write=write_name)
        else:
            print(f"[PVConfig] PV missing: {read_name}")
            return NullPV(read_name)

    #}}}

#}}}
# LS336Controller: {{{ 
class LS336Controller:
    """
    Furnace controller + logger + plotter for LS336 via EPICS.

    - mode = 0 → beamline PVs
    - mode = 1 → local PVs
    """
    # __init__: {{{ 
    def __init__(
        self, mode: int = 0, 
        log_dest: Optional[str] = None
    ) -> None:
        self._mode = mode
        self._limits = FurnaceLimits()
        self._const = FurnaceConstants()
        self._log_dest = log_dest

        self.pvs = MTFPVConfig(self._mode)
        # give autotune access
        self.furnace_autotuner = FurnaceAutotuner(self) 
        self._pid_frozen = False

        # Keep track of if auto updating PID
        self._auto_updating_pid = False

        # Initialize the current_ramp_target
        self.current_ramp_target = None

        # PIDModel 
        #self.pid_model = PIDModel()
        self.pid_models = {
                'polynomial': PIDModel(),
                'blended':BlendedPIDModel(),
                'piecewise':PiecewisePIDModel(),
        }

        self._pid_thread = None
        self._pid_thread_stop = threading.Event()

        # Runtime objects
        self.logger: Optional[MTFLogger] = None
        self.plotter: Optional[MTFPlotter] = None
        

        # Time reference
        self._t0 = time.time()

        
        # Data arrays for plotting: {{{ 
        self.data = FurnaceData()
        #}}}
        # FurnaceStateDetector: 
        self.furnace_state = FurnaceStateDetector(self)
        # FurnaceRunState
        self.run_state = FurnaceRunState()
        self._sync_run_state_from_ls336()

        # Initial reads {{{
        self._temperature_c = self.pvs.chan_c_temp.get()
        self._temperature_d = self.pvs.chan_d_temp.get()
        self._kp = self.pvs.kp.get()
        self._ki = self.pvs.ki.get()
        self._kd = self.pvs.ki.get()
        self._ramp_rate = self.pvs.ramp_rate.get()
        self._setpoint = self.pvs.setpoint.get()
        self._pctv = self.pvs.heater_pct.get()
        if self._pctv <1:
            pctv = self._pctv
        else:
            pctv = self._pctv / 100
        self._voltage = pctv * self._const.psu_max_voltage
        #}}}

        # Units for TC D
        self.input_c_units = self._const.input_c_units
        self.input_d_units = "k" if self._mode == 0 else "c"

    # --- Properties: logging data accessors ---
    # --- PSU Properties: --- {{{  
    @property
    def pctv(self) -> float:
        return self.pvs.heater_pct.get()

    @property
    def voltage(self) -> float:
        pctv = self.pctv / 100 # This should be right
        self._voltage = pctv * self._const.psu_max_voltage
        return self._voltage
    @property
    def manual_out(self) -> float:
        return self.pvs.manual_pct_rbv.get()
    @manual_out.setter
    def manual_out(self, v:float = 0) -> None:
        if v <0 or v >100:
            raise ValueError("Your voltage must be between 0 and 100")
        self.pvs.manual_pct.put(v)  
        print(f'New Manual Output: {v}% of ON')
    #}}}
    #  --- Thermocouple properties ---: {{{ 
    @property
    def temperature_c(self) -> float:
        return self.pvs.chan_c_temp.get()

    @property
    def temperature_d(self) -> float:
        return self.pvs.chan_d_temp.get()

    @property
    def temperature_c_degc(self) -> float:
        #if self._mode == 0:
        #    return k_to_c(self.temperature_c)
        return self.temperature_c

    @property
    def temperature_d_degc(self) -> float:
        #if self._mode == 0:
        #    return k_to_c(self.temperature_d)
        return self.temperature_d
    #}}}
    # --- PID Properties ---: {{{ 
    @property
    def kp(self) -> float:
        return self.pvs.kp.get()

    @kp.setter
    def kp(self, v: float) -> None:
        if not isinstance(v, (float, int)):
            raise ValueError("Proportional gain must be a number")
        self.pvs.kp.put(v)  
        if not self._auto_updating_pid:
            print(f"The proportional gain has been set to: {self.kp}.")

    @property
    def ki(self) -> float:
        return self.pvs.ki.get()

    @ki.setter
    def ki(self, v: float) -> None:
        if not isinstance(v, (float, int)):
            raise ValueError("Integral gain must be a number")
        self.pvs.ki.put(v) 
        if not self._auto_updating_pid:
            print(f"The integral gain has been set to: {self.ki}.")

    @property
    def kd(self) -> float:
        return self.pvs.kd.get()

    @kd.setter
    def kd(self, v: float) -> None:
        if not isinstance(v, (float, int)):
            raise ValueError("Derivative gain must be a number")
        self.pvs.kd.put(v) 
        if not self._auto_updating_pid:
            print(f"The derivative gain has been set to: {self.kd}.")
    #}}} 
    # --- Output range, ramping ---: {{{ 
    @property
    def output3_mode(self) -> int:
        return self.pvs.mode_rbv.get()
    @output3_mode.setter
    def output3_mode(self, v:int = 1) -> None:
        if v not in (0,1, 3):
            raise ValueError(
                "Output Mode (CH3) MUST be 0, 1, or 3\n 0 = Manual, 1 = PID, 3 = Open Loop") 
        self.pvs.mode.put(v)
        # Sync run state: 
        txt = None
        if v == 0:
            txt = "OFF"
        elif v == 1:
            txt = "PID LOOP"
        elif v == 3:
            txt = "OPEN LOOP (Manual)"
        print(f"OUTPUT MODE 3 Set to: {v} ({txt})")
        time.sleep(0.5)
        self._sync_run_state_from_ls336()
    @property
    def output_range3(self) -> int:
        return self.pvs.range.get()

    @output_range3.setter
    def output_range3(self, v: int = 0) -> None:
        if v not in (0, 1):
            raise ValueError("Output Range (CH3) MUST BE 0 or 1!")
        self.pvs.range.put(v)
        print(f"The OUT3 Range has been set to: {self.output_range3}")

    @property
    def ramping_range3(self) -> int:
        return self.pvs.ramping.get()

    @ramping_range3.setter
    def ramping_range3(self, v: int = 0) -> None:
        if v not in (0, 1):
            raise ValueError("The RAMPING value can only be 0 or 1")
        self.pvs.ramping.put(v)
        print(f"The Ramping status is now: {self.ramping_range3}.")

    #}}}
    # LS336 autotune: {{{  
    @property
    def ls336_autotune(self) -> int:
        return self.pvs.autotune_rbv.get()

    @ls336_autotune.setter
    def ls336_autotune(self, v: int) -> None:
        if v not in (0, 1, 2):
            raise ValueError("Autotune only takes 0 or 1")
        self.pvs.autotune.put(v)
        if v == 0:
            mode = "P"
        elif v == 1:
            mode = "PI"
        else:
            mode = "PID"
        print(f"Autotuning MODE: {mode} ({v}).")

    @property
    def ls336_stop_autotune(self) -> None:
        self.pvs.autotune_term.put(1)
        print('Terminated LS336 Autotuning')

    @property
    def ls336_autotune_status(self) -> int:
        v = self.pvs.tunest_status.get()
        if v is None:
            print("[LS336] Autotune status PV unavailable on this IOC")
            return None
        if v == 0:
            sts = "IDLE"
        else:
            sts = "AUTOTUNING"
        print(f'[LS336]: Autotuning with STS: {v}: {sts}')
        return self.pvs.tunest_status.get()
    @property
    def ls336_autotune_stage(self) -> int:
        v = self.pvs.tunest_stage.get()
        if v is None:
            print("[LS336] Autotune status PV unavailable on this IOC")
            return None
        print(f'[LS336]: Autotune stage: {v}')
        return self.pvs.tunest_stage.get()
    @property
    def ls336_autotune_error(self) -> int:
        v = self.pvs.tunest_error.get()
        if v is None:
            print("[LS336] Autotune status PV unavailable on this IOC")
            return None
        if v == 0:
            error = 'NONE'
        else:
            error = 'TRUE'
        print(f'[LS336]: Autotuning error: {error}')
        return self.pvs.tunest_error.get()
    #}}}
    #  --- Ramp rate & setpoint ---: {{{ 
    @property
    def ramp_rate(self) -> float:
        return self.pvs.ramp_rate.get()
        
    @ramp_rate.setter
    def ramp_rate(self, v: float) -> None:
        if not isinstance(v, (float, int)):
            raise ValueError("Ramp rate must be a number")
        if v > self._limits.ramp_rate_limit:
            print(
                f"Your current limit is {self._limits.ramp_rate_limit} K/min. "
                "You can change this using FurnaceLimits, but be careful."
            )
            v = self._limits.ramp_rate_limit
        self.pvs.ramp_rate.put(v)
        new_val = self.ramp_rate
        print(f"The ramp rate has been set to: {new_val} K/min.")

    @property
    def setpoint(self) -> float:
        raw = self.pvs.setpoint_rbv.get()
        #return k_to_c(raw) if self._mode == 0 else raw
        return raw

    @setpoint.setter
    def setpoint(self, v: float) -> None:
        """
        Setpoint is specified in °C.
        Internally we convert to K if needed and send to controller.
        """
        #  basic check: {{{ 
        if not isinstance(v, (float, int)):
            raise ValueError("Setpoint must be a number")
        #}}}
        # Check if above limit: {{{ 
        if v > self._limits.setpoint_limit:
            print(
                f"Current limit on setpoint is: {self._limits.setpoint_limit} °C. "
                "This can be changed in FurnaceLimits, but be careful."
            )
            v = self._limits.setpoint_limit 
        #}}}
        #  If below room temp, force 0 output: {{{ 
        if v <= 25:
            if self.input_c_units.lower() == "c":
                v = 0.0
            elif self.input_c_units.lower() == "k":
                v = -273.15
        #}}}
        v_k = c_to_k(v)

        if self.input_c_units.lower() == "c":
            self.pvs.setpoint.put(v) 
        else:
            self.pvs.setpoint.put(v_k) 
        self._setpoint = self.pvs.setpoint_rbv.get() 
        print(f"Changed setpoint to: {v_k} K ({v} °C)")
    #}}} 
    #}}}
    # get_current_temp: {{{ 
    def get_current_temp(self, channel: str = "C") -> None:
        """ Fast way to get the current temp on either Channel C or D """
        channel = channel.lower()
        if channel == "c":
            tc = self.pvs.chan_c_temp
        elif channel == "d":
            tc = self.pvs.chan_d_temp
        else:
            raise ValueError("Channel must be 'C' or 'D'")
        current_temp = caget(tc)
        #current_temp_deg_c = k_to_c(current_temp) if self._mode == 0 else current_temp
        current_temp_deg_c = current_temp
        print(f"Current temperature: {current_temp_deg_c} °C")
    #}}}
    # print_pid: {{{ 
    def print_pid(self) -> None:
        time.sleep(0.1)
        print(f"Current PID: P: {self.kp:.1f}, I: {self.ki:.1f}, D: {self.kd:.1f}")
    #}}}
    # print_ls336_autotune_status: {{{ 
    def print_ls336_autotune_status(self):
        status = self.ls336_autotune_status
        stage = self.ls336_autotune_stage
        error = self.ls336_autotune_error
        print(f'[LS336]: Status: {status}, Stage: {stage}, Error: {error}')
    #}}}
    #  print_setpoint_and_ramp_rate: {{{ 
    def print_setpoint_and_ramp_rate(self) -> None:
        print(
            f"Current setpoint: {self.setpoint} °C, "
            f"Current ramp rate: {self.ramp_rate} K/min"
        )
    #}}}
    # ramp_furnace: {{{ 
    def ramp_furnace(
        self,
        setpoint: Optional[float] = None,
        ramp_rate: Optional[float] = None,
        kp: Optional[float] = None,
        ki: Optional[float] = None,
        kd: Optional[float] = None,
        start_adaptive_pid:bool = True,
        update_rate:float = 1.0,
        mark_as_ramp:bool = True,
        #use_external_pid: bool = False, 
        #external_pid_max_temp: float = 350.0,
    ) -> None:
        """ 
        If use_external_pid is True and setpoint <= 
        external_pid_max_temp, use Python-side PID in manual
        mode with internal ramping

        Otherwise, use LS336 PID as before
        """
        #self.external_pid.handoff_temp = external_pid_max_temp
        # Make sure that the LS336 is outputting power: {{{ 
        if self.output_range3 != 1:
            self.output_range3 = 1
            print('[CONTROLLER] Enabling Out3 Range')
        #}}}
        # PYTHON PID: {{{ 
        #if (use_external_pid 
        #    and setpoint is not None 
        #    and setpoint <= external_pid_max_temp
        #):
        #    # External PID path
        #    current_T = self.temperature_c_degc
        #    if ramp_rate is None or ramp_rate <= 0:
        #        # Just hold at setpoint
        #        self.external_pid.dt = update_rate
        #        self.external_pid.start_hold(setpoint)
        #    else:
        #        # Ramp from current_T → setpoint at ramp_rate
        #        self.external_pid.dt = update_rate
        #        self.external_pid.start_ramp(
        #            start_c=current_T,
        #            target_c=setpoint,
        #            ramp_rate_c_per_min=ramp_rate,
        #        )
        ##    # Do NOT start adaptive PID here; LS336 is in manual mode
        #    self.current_ramp_target = setpoint if mark_as_ramp else None
        #    print(
        #        f"[Controller] Using external PID: ramp {current_T:.2f} → {setpoint:.2f} "
        #        f"at {ramp_rate} °C/min (manual mode)."
        #    )
        #    return
        #}}}
        # Make sure that the mode is PID: {{{ 
        if self.output3_mode != 1:
            print('Changing output3 to PID control')
            self.output3_mode = 1
        #}}}
        # Store the target setpoint for ramp detection
        if mark_as_ramp:
            self.current_ramp_target = setpoint
        # Initial sets: {{{ 
        if ramp_rate is not None:
            self.ramp_rate = ramp_rate
        if setpoint is not None:
            self.setpoint = setpoint
        if kp is not None:
            self.kp = kp
        if ki is not None:
            self.ki = ki
        if kd is not None:
            self.kd = kd
        #}}}
        if start_adaptive_pid:
            self.start_adaptive_pid(update_rate=update_rate)
        self.print_setpoint_and_ramp_rate()
        self.print_pid()
    #}}} 
    # ramp_furnace_voltage: {{{ 
    def ramp_furnace_voltage(self, voltage: float = 0.0) -> None:
            """ 
            Makes sure that the furnace is in manual output mode
            and then sets the voltage.
            """
            if self.output3_mode != 3:
                print('Changing output3 to manual (Open Loop) mode')
                self.output3_mode = 3
            self.manual_out = voltage

    #}}}
    # start_adaptive_pid: {{{ 
    def start_adaptive_pid(self, update_rate: float = 1.0) -> None:
        """
        Start background PID updater unless frozen.
        """
        if self._pid_frozen:
            print("[Controller] PID updater is frozen; not starting adaptive PID.")
            return

        if self._pid_thread is None or not self._pid_thread.is_alive():
            self._pid_thread_stop.clear()
            self._pid_thread = threading.Thread(
                target=self._pid_update_loop,
                args=(update_rate,),
                daemon=True,
            )
            self._pid_thread.start()
            print("[Controller] Background PID updater started.")
            self._auto_updating_pid = True
    #}}}
    # stop_adaptive_pid: {{{ 
    def stop_adaptive_pid(self) -> None:
        """ Alias for stop_pid_updater() for clarity """
        self.stop_pid_updater()
        print("[Controller] Background PID updater stopped.")
        self._auto_updating_pid = False
    #}}}
    # analyze_last_ramp {{{
    def analyze_last_ramp(self, sp_threshold: float, settle_band: float):
        """
        Analyze the most recent ramp based on setpoint and TC C data.
        Returns a metrics dict or None if analysis is not possible.
        """
        times = self.data.time
        temps = self.data.temp_c
        sps = self.data.sp
    
        if len(times) < 20:
            print("[Autotune] Not enough data to analyze ramp.")
            return None
   
        # Find ramp start: 
        #   first point where setpoint changes 
        #                   by >= sp_threshold
        # Find ramp start: {{{ 
        ramp_start_idx = None
        for i in range(5, len(sps)):
            if abs(sps[i] - sps[i - 5]) >= sp_threshold:
                ramp_start_idx = i - 5
                break
    
        if ramp_start_idx is None:
            print("[Autotune] No ramp found in data.")
            return None
    
        final_sp = sps[-1]
        #}}}  
        # Peak temp after ramp start: {{{ 
        peak_temp = max(temps[ramp_start_idx:])
        overshoot = peak_temp - final_sp
    
        # Rise time: time to first cross final_sp
        rise_idx = None
        for i in range(ramp_start_idx, len(temps)):
            if temps[i] >= final_sp:
                rise_idx = i
                break
    
        if rise_idx is not None:
            rise_time = times[rise_idx] - times[ramp_start_idx]
        else:
            rise_time = None
        #}}}
    
        # Settling time: 
        #   last time when temp leaves band 
        #               [sp ± settle_band]
        # Settling time: {{{ 
        lower = final_sp - settle_band
        upper = final_sp + settle_band
        settle_idx = None
        for i in range(len(temps) - 1, ramp_start_idx - 1, -1):
            if lower <= temps[i] <= upper:
                settle_idx = i
            else:
                break
    
        if settle_idx is not None:
            settling_time = times[settle_idx] - times[ramp_start_idx]
        else:
            settling_time = None
    
        #}}} 
        # simple ramp slope: linear fit: {{{ 
        if rise_idx is not None and rise_idx > ramp_start_idx + 3:
            t0 = times[ramp_start_idx]
            t1 = times[rise_idx]
            y0 = temps[ramp_start_idx]
            y1 = temps[rise_idx]
            slope = (y1 - y0) / (t1 - t0) if (t1 - t0) > 0 else 0.0
        else:
            slope = 0.0
        #}}}
        # Compile Metrics: {{{ 
        metrics = {
            "ramp_start_idx": ramp_start_idx,
            "final_sp": final_sp,
            "peak_temp": peak_temp,
            "overshoot": overshoot,
            "rise_time": rise_time if rise_time is not None else 0.0,
            "settling_time": settling_time if settling_time is not None else 0.0,
            "slope": slope,
            "old_kp": self.kp,
            "old_ki": self.ki,
            "old_kd": self.kd,
        }
    
        #}}}
        return metrics
    #}}}
    # get_elapsed_time_min: {{{ 
    @staticmethod
    def get_elapsed_time_min(t0: float, t1: float) -> float:
        """  return the difference in time in minutes """
        return (t1 - t0) / 60.0
    #}}} 
    # _clear_log: {{{ 
    def _clear_log(self) -> None:
        self.data = FurnaceData()
    #}}}
    # get_effective_setpoint: {{{ 
    def get_effective_setpoint(self) -> float:
        """
        Returns the correct setpoint to log/plot:
        - Hybrid mode: virtual target temperature (run_state.target_temp)
        - PID mode: LS336 setpoint
        - Voltage mode: None (or LS336 setpoint if you prefer)
        """
        rs = self.run_state
    
        if rs.control_mode == "hybrid":
            # During hybrid, the virtual trajectory is the real target
            return rs.target_temp
    
        if rs.control_mode == "pid":
            # PID mode uses LS336 setpoint
            return self.setpoint
    
        if rs.control_mode == "voltage":
            # Voltage mode has no temperature target
            return self.setpoint
    
        # Fallback
        return self.setpoint

    #}}}
    # _sync_run_state_from_ls336: {{{ 
    def _sync_run_state_from_ls336(self):
        """Update run_state.control_mode based on LS336 OUTMODE3.""" 
        mode = self.output3_mode  # 0, 1, or 3
        rs = self.run_state
    
        if mode == 0:
            rs.control_mode = "off"
        elif mode == 1:
            rs.control_mode = "pid"
        elif mode == 3:
            # Manual mode: could be voltage or hybrid.
            # Default to 'voltage'; strategies will override.
            if rs.control_mode not in ("hybrid",): 
                rs.control_mode = "voltage"
        else:
            rs.control_mode = "unknown"

    #}}}
    # _append_data: {{{ 
    def _append_data(self) -> None:
        d = self.data
    
        # --- Live reads from LS336 (hardware truth) ---
        # LS336 EPICS PVS: {{{ 
        temp_c = self.temperature_c_degc
        temp_d = self.temperature_d_degc
        sp     = self.get_effective_setpoint()
        pctv   = self.pctv          # LS336 heater percent (authoritative)
        volt   = self.voltage
        kp     = self.kp
        ki     = self.ki
        kd     = self.kd
        #}}}
    
        # --- Update run_state from hardware each tick ---
        # run state: {{{ 
        rs = self.run_state
        rs.ls_setpoint   = sp
        rs.ls_ramp_rate  = self.ramp_rate
        rs.ls_mode       = self.output3_mode
        rs.ls_manual_pct = self.manual_out
        rs.elapsed_min   = self.get_elapsed_time_min(self._t0, time.time())
        #}}}
    
        # (control_mode, 
        # target_temp, 
        # manual_pct_cmd, etc. are owned by strategies)
    
        # Derived quantities
        delta_c_d  = temp_c - temp_d
        delta_c_sp = temp_c - sp
        delta_d_sp = temp_d - sp
    
        t = self.get_elapsed_time_min(self._t0, time.time())

        # Timestamp relevant for experiments
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
        d.append(
            t,
            temp_c, temp_d, sp,
            delta_c_d, delta_c_sp, delta_d_sp,
            pctv, volt, kp, ki, kd,
            ts,
        )
    
        if self.logger is not None:
            self.logger.log_current_point()
  
    #}}}
    #  log_thermometry: {{{ 
    def log_thermometry(
        self,
        title: Optional[str] = None,
        reset_clock: bool = True,
        base_filename: str = "experiment",
        plotting_interval_s:float = 1.0,
        logging_interval_s: float = 1.0,
        plotting: bool = True,
    ) -> None:
        """
        Start continuous logging + optional plotting of thermometry.

        - Creates a new timestamped logfile automatically.
        - Starts background logger thread (driving hardware sampling).
        - Optionally starts passive Matplotlib plot window.

        If you would like to change the interval of plotting or logging
        you can now independently change them. 
        """
        if reset_clock:
            self._t0 = time.time()

        self._clear_log()

        # Logger completely owns hardware acquisition timing & CSV flushing
        self.logger = MTFLogger(
            sample_fn=self._append_data,
            interval_s=logging_interval_s,
            base_filename=base_filename,
            dest=self._log_dest,
            data=self.data,
        ) 

        if plotting:
            # Create plotter (passive viewer)
            self.plotter = MTFPlotter(data=self.data, title=title)
            self.plotter.start_animation(interval_s=plotting_interval_s)

        print(f"Thermometry logging started. Logging to: {self.logger.filepath}")
    #}}}
    # update_data: {{{  
    def update_data(self, i: int) -> None:
        self._append_data()
        if self.plotter is not None:
            self.plotter.update()
    #}}}
    # stop_logging: {{{  
    def stop_logging(self) -> None:
        """
        Stop logging and close resources.
        Save the plot before exiting
        """
        # Save plot before closing
        if self.plotter is not None and self.logger is not None:
            # Use title or fallback
            title = self.plotter.fig._suptitle.get_text() if self.plotter.fig._suptitle else "plot"
            safe_title = title.replace(" ", "_").replace("/", "_")
    
            # Save next to the CSV
            plot_path = self.logger.filepath.with_suffix(".png").parent / f"{safe_title}.png"
            self.plotter.save(str(plot_path))
    
        # Close plotter
        if self.plotter is not None:
            self.plotter.close()
            self.plotter = None

        # Close logger
        if self.logger is not None:
            self.logger.close()
            print(f"Logging stopped and file closed: {self.logger.filepath}")
            self.logger = None
    
        self.stop_pid_updater()
    #}}}
    # set_pid: {{{ 
    def set_pid(
        self,
        kp: Optional[float] = None,
        ki: Optional[float] = None,
        kd: Optional[float] = None,
        silent:bool = False,
    ) -> None:
        if kp is not None:
            self.kp = kp
        if ki is not None:
            self.ki = ki
        if kd is not None:
            self.kd = kd
        if not silent:
            self.print_pid()
    #}}} 
    # auto_adjust_pid_from_metrics {{{
    def auto_adjust_pid_from_metrics(
        self,
        metrics,
        target_overshoot,
        target_settling,
        max_change_frac,
        apply=True,
    ):
        old_kp = self.kp
        old_ki = self.ki
        old_kd = self.kd
    
        overshoot = metrics["overshoot"]
        if target_overshoot <= 0:
            scale = 1.0
        else:
            scale = overshoot / target_overshoot
    
        # Clamp scale to avoid insane changes
        scale = max(0.0, min(scale, 3.0))
    
        # If overshoot too high → reduce P
        kp_factor = 1.0 - max_change_frac * (scale - 1.0)
        kp_new = old_kp * kp_factor
    
        ki_new = old_ki
        kd_new = old_kd
    
        result = {
            "kp": kp_new,
            "ki": ki_new,
            "kd": kd_new,
            "old_kp": old_kp,
            "old_ki": old_ki,
            "old_kd": old_kd,
        }
    
        if apply:
            self.set_pid(kp_new, ki_new, kd_new)
    
        return result
    #}}}
    # update_pid_prms: {{{ 
    def update_pid_prms(self, temperature: float, silent: bool = False) -> None:
        """
        Compute and apply PID values based on temperature.
        Works both with and without an ExperimentProtocol.
        """
    
        protocol = getattr(self, "current_protocol", None)
    
        # -------------------------
        # Determine PID mode/source
        # -------------------------
        if protocol is None:
            # Standalone controller mode
            pid_mode = "polynomial"
            pid_source = "normal"
        else:
            # Stage-aware mode
            stage = getattr(self, "current_stage_index", 0)
            pid_mode = protocol.get_pid_mode_for_stage(stage)
            pid_source = protocol.get_pid_source_for_stage(stage)
    
        # -------------------------
        # Select PID model
        # -------------------------
        pid_model = self.pid_models.get(pid_mode)
        if pid_model is None:
            print(f"[Controller] Unknown PID mode '{pid_mode}', using polynomial.")
            pid_model = self.pid_models["polynomial"]
    
        # -------------------------
        # Compute PID
        # All PID models must accept (temperature, protocol)
        # and internally handle protocol=None
        # -------------------------
        kp, ki, kd = pid_model.get_pid(temperature, self)
    
        # -------------------------
        # Apply PID
        # -------------------------
        self.set_pid(kp, ki, kd, silent=silent)

    #}}}
    # _pid_update_loop: {{{ 
    def _pid_update_loop(self, update_rate):
        while not self._pid_thread_stop.is_set():
            try:
                T = self.temperature_c_degc
                self.update_pid_prms(T)
            except Exception as e:
                print(f"[Controller] PID update error: {e}")
            time.sleep(update_rate)
    
    #}}}
    # stop_pid_updater: {{{ 
    def stop_pid_updater(self) -> None:
        """ Stop the background PID update thread """
        if self._pid_thread is not None:
            self._pid_thread_stop.set()
            self._pid_thread.join(timeout=1.0)
            self._pid_thread = None
            print('Background PID updater stopped')
    #}}}
    # freeze_pid: {{{     
    def freeze_pid(self):
        """
        Stop the background PID updater so 
        autotuning can run cleanly.
        """
        self.stop_pid_updater()
        self._pid_frozen = True
        print("[Controller] PID updater frozen for autotuning.")
    #}}}
    # unfreeze_pid: {{{ 
    def unfreeze_pid(self):
        self._pid_frozen = False
        print("[Controller] PID updater unfrozen. Adaptive PID remains OFF until user restarts it.")
    #}}}
    # start_autotune {{{
    def start_autotune(self):
        """
        High-level wrapper to safely start autotuning.
        Freezes adaptive PID, enables the autotuner, 
        and starts its thread.
        """
    
        # Enable autotuner state machine
        self.furnace_autotuner.enable(True)
    
        # Start autotuner thread
        self.furnace_autotuner.start()
    
        print("[Controller] Autotune started. Waiting for next ramp...")
    #}}}
    # stop_autotune {{{
    def stop_autotune(self):
        """
        High-level wrapper to safely stop autotuning.
        Disables autotuner, stops its thread, and unfreezes PID.
        Does NOT restart adaptive PID automatically.
        """
        # Disable autotuner state machine
        self.furnace_autotuner.enable(False)
    
        # Stop autotuner thread
        self.furnace_autotuner.stop()
    
        # Allow PID updater to be restarted manually
        self.unfreeze_pid()
    
        print("[Controller] Autotune stopped. Adaptive PID remains OFF until restarted.")
    #}}}
    # run_pid_diagnostics: {{{ 
    def run_pid_diagnostics(
        self,
        interval_s: float = 1.0,
        window_s: float = 10.0,
        max_iterations: int = None
    ):
        """
        Live diagnostic print loop for manual PID tuning.
        No plotting, no Utils — pure numerical introspection.
    
        Prints:
            - T, SP, error
            - dT/dt over window
            - d(ΔT)/dt
            - integral(error)
            - derivative(error)
            - estimated ramp slope
            - PID contributions (P, I, D terms)
    
        Args:
            interval_s: how often to print
            window_s: time window for derivative/integral calculations
            max_iterations: optional limit for loop count
        """
        print("\n[Diagnostics] Starting PID diagnostic loop...")
        print(f"  interval = {interval_s}s, window = {window_s}s\n")
    
        # Local buffers
        times = []
        temps = []
        deltas = []
        errors = []
    
        it = 0
        t_start = time.time()
    
        while True:
            now = time.time()
            t_min = (now - t_start) / 60.0
    
            T = self.temperature_c_degc
            Td = self.temperature_d_degc
            SP = self.setpoint
            err = SP - T
            dT = T - Td
    
            # Append to buffers
            times.append(now)
            temps.append(T)
            deltas.append(dT)
            errors.append(err)
    
            # Trim window
            while times and (now - times[0]) > window_s:
                times.pop(0)
                temps.pop(0)
                deltas.pop(0)
                errors.pop(0)
    
            # Compute metrics only if enough data
            if len(times) >= 2:
                dt_min = (times[-1] - times[0]) / 60.0
    
                dTdt = (temps[-1] - temps[0]) / dt_min if dt_min > 0 else 0.0
                dDdt = (deltas[-1] - deltas[0]) / dt_min if dt_min > 0 else 0.0
    
                # Integral of error (approx)
                err_int = sum(errors) * (dt_min / len(errors))
    
                # Derivative of error
                err_der = (errors[-1] - errors[0]) / dt_min if dt_min > 0 else 0.0
    
                # PID contributions
                P_term = self.kp * err
                I_term = self.ki * err_int
                D_term = self.kd * err_der
    
                # Estimated ramp slope (same as dT/dt but named)
                ramp_slope = dTdt
    
            else:
                dTdt = dDdt = err_int = err_der = P_term = I_term = D_term = ramp_slope = 0.0
    
            # Print block
            print(
                f"[t={t_min:6.2f} min]  "
                f"T={T:7.3f}°C  SP={SP:7.3f}°C  err={err:7.3f}  "
                f"dT/dt={dTdt:7.3f} °C/min  dΔT/dt={dDdt:7.3f} °C/min\n"
                f"    err_int={err_int:7.3f}  err_der={err_der:7.3f}\n"
                f"    PID terms:  P={P_term:7.3f}  I={I_term:7.3f}  D={D_term:7.3f}\n"
                f"    ramp_slope={ramp_slope:7.3f} °C/min  voltage={self.voltage:6.3f} V\n"
                f"    kp={self.kp:6.3f}  ki={self.ki:6.3f}  kd={self.kd:6.3f}\n"
            )
    
            it += 1
            if max_iterations and it >= max_iterations:
                print("[Diagnostics] Finished.")
                break
    
            time.sleep(interval_s)
    
    #}}}
    #  context_manager: {{{ 
    def __enter__(self) -> "LS336Controller":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop_logging()


    #}}}

#}}}
