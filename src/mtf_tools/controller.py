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
from dataclasses import dataclass
from typing import Optional

from epics import caget, caput

from mtf_tools.pvs import BL_PVS, LOCAL_PVS
from mtf_tools.utils import k_to_c, c_to_k
from mtf_tools.config import FurnaceLimits, FurnaceConstants
from mtf_tools.logger import MTFLogger
from mtf_tools.plotter import MTFPlotter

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
        time.sleep(0.01)
        return self.get()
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
        self.heater_pct     = PV(read=pvs["heater_pct"])
        self.chan_c_temp    = PV(read=pvs["chan_c_temp"])
        self.chan_d_temp    = PV(read=pvs["chan_d_temp"])

        self.ramp_rate      = PV(read=pvs["ramp_rate"], write=pvs["ramp_rate"])
        self.ramping        = PV(read=pvs["ramping"], write=pvs["ramping"])

        self.setpoint       = PV(read=pvs["setpoint_rbv"], write=pvs["setpoint"])
        self.setpoint_rbv   = PV(read=pvs["setpoint_rbv"])

        self.range          = PV(read=pvs["range"], write=pvs["range"])
        self.autotune       = PV(read=pvs["autotune"], write=pvs["autotune"])

        self.kp             = PV(read=pvs["kp"], write=pvs["kp"])
        self.ki             = PV(read=pvs["ki"], write=pvs["ki"])
        self.kd             = PV(read=pvs["kd"], write=pvs["kd"])

#}}}
# MTFV5PID: {{{ 
class MTFV5PID:
    """
    Furnace controller + logger + plotter for LS336 via EPICS.

    - mode = 0 → beamline PVs
    - mode = 1 → local PVs
    """

    def __init__(self, mode: int = 0, log_dest: Optional[str] = None) -> None:
        self._mode = mode
        self._limits = FurnaceLimits()
        self._const = FurnaceConstants()
        self._log_dest = log_dest

        self.pvs = MTFPVConfig(self._mode)


        self._pid_thread = None
        self._pid_thread_stop = threading.Event()

        # Runtime objects
        self.logger: Optional[MTFLogger] = None
        self.plotter: Optional[MTFPlotter] = None

        # Time reference
        self._t0 = time.time()

        # Data arrays for plotting
        self._time_data: list[float] = []
        self._temp1_data: list[float] = []
        self._temp2_data: list[float] = []
        self._delta_t_data: list[float] = []
        self._setpoint_data: list[float] = []
        self._delta_t_set_data: list[float] = []
        self._kp_data: list[float] = []
        self._ki_data: list[float] = []
        self._kd_data: list[float] = []

        # Initial reads
        self._temperature_c = self.pvs.chan_c_temp.get()
        self._temperature_d = self.pvs.chan_d_temp.get()
        self._kp = self.pvs.kp.get()
        self._ki = self.pvs.ki.get()
        self._kd = self.pvs.ki.get()
        self._ramp_rate = self.pvs.ramp_rate.get()
        self._setpoint = self.pvs.setpoint.get()
        self._pctv = self.pvs.heater_pct.get()
        self._voltage = self._pctv * self._const.psu_max_voltage

        # Units for TC D
        self.input_c_units = self._const.input_c_units
        self.input_d_units = "k" if self._mode == 0 else "c"

    # --- Properties: logging data accessors ---
    # Logging Properties: {{{ 
    @property
    def time_data(self) -> list[float]:
        return self._time_data

    @property
    def thermocouple_c_data(self) -> list[float]:
        return self._temp1_data

    @property
    def thermocouple_d_data(self) -> list[float]:
        return self._temp2_data

    @property
    def setpoint_data(self) -> list[float]:
        return self._setpoint_data

    @property
    def kp_data(self) -> list[float]:
        return self._kp_data

    @property
    def ki_data(self) -> list[float]:
        return self._ki_data

    @property
    def kd_data(self) -> list[float]:
        return self._kd_data

    @property
    def delta_t_data(self) -> list[float]:
        return self._delta_t_data

    @property
    def delta_t_set_data(self) -> list[float]:
        return self._delta_t_set_data
    #}}}
    
    # --- PSU Properties: --- {{{  
    @property
    def pctv(self) -> float:
        return self.pvs.heater_pct.get()

    @property
    def voltage(self) -> float:
        self._voltage = self.pctv * self._const.psu_max_voltage
        return self._voltage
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
        if self._mode == 0:
            return k_to_c(self.temperature_c)
        return self.temperature_c

    @property
    def temperature_d_degc(self) -> float:
        if self._mode == 0:
            return k_to_c(self.temperature_d)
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
        new_val = self.pvs.kp.put(v) 
        print(f"The proportional gain has been set to: {new_val}.")

    @property
    def ki(self) -> float:
        return self.pvs.ki.get()

    @ki.setter
    def ki(self, v: float) -> None:
        if not isinstance(v, (float, int)):
            raise ValueError("Integral gain must be a number")
        new_val = self.pvs.ki.put(v)
        print(f"The integral gain has been set to: {new_val}.")

    @property
    def kd(self) -> float:
        return self.pvs.kd.get()

    @kd.setter
    def kd(self, v: float) -> None:
        if not isinstance(v, (float, int)):
            raise ValueError("Derivative gain must be a number")
        new_val = self.pvs.kd.put(v)
        print(f"The derivative gain has been set to: {new_val}.")
    #}}} 
    # --- Output range, ramping, autotune ---: {{{ 
    @property
    def output_range3(self) -> int:
        return self.pvs.range.get()

    @output_range3.setter
    def output_range3(self, v: int = 0) -> None:
        if v not in (0, 1):
            raise ValueError("Output Range (CH3) MUST BE 0 or 1!")
        new_val = self.pvs.range.put(v)
        print(f"The OUT3 Range has been set to: {new_val}")

    @property
    def ramping_range3(self) -> int:
        return self.pvs.ramping.get()

    @ramping_range3.setter
    def ramping_range3(self, v: int = 0) -> None:
        if v not in (0, 1):
            raise ValueError("The RAMPING value can only be 0 or 1")
        new_val = self.pvs.ramping.put(v)
        print(f"The Ramping status is now: {new_val}.")

    @property
    def autotune(self) -> int:
        return self.pvs.autotune

    @autotune.setter
    def autotune(self, v: int) -> None:
        if v not in (0, 1):
            raise ValueError("Autotune only takes 0 or 1")
        new_val = self.pvs.autotune.put(v)
        print(f"Autotuning status: {new_val}.")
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
        new_val = self.pvs.ramp_rate.put(v)
        print(f"The ramp rate has been set to: {self.ramp_rate} K/min.")

    @property
    def setpoint(self) -> float:
        raw = self.pvs.setpoint_rbv.get()
        return k_to_c(raw) if self._mode == 0 else raw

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
        current_temp_deg_c = k_to_c(current_temp) if self._mode == 0 else current_temp
        print(f"Current temperature: {current_temp} K ... {current_temp_deg_c} °C")
    #}}}
    # print_pid: {{{ 
    def print_pid(self) -> None:
        print(f"Current PID: P: {self.kp}, I: {self.ki}, D: {self.kd}.")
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
        update_rate:float = 1.0,
    ) -> None:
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
        #  Start the background PID updater: {{{ 
        if self._pid_thread is None or not self._pid_thread.is_alive():
            self._pid_thread_stop.clear()
            self._pid_thread = threading.Thread(
                target = self._pid_update_loop,
                args = (update_rate,), # Update interval in s
                daemon = True,
            )
            self._pid_thread.start()
            print('Background PID updater started')
        #}}}
        self.print_setpoint_and_ramp_rate()
        self.print_pid()
    #}}}
    # get_elapsed_time_min: {{{ 
    @staticmethod
    def get_elapsed_time_min(t0: float, t1: float) -> float:
        """  return the difference in time in minutes """
        return (t1 - t0) / 60.0
    #}}} 
    # _fetch_data: {{{ 
    def _fetch_data(self):
        """
        Collect all live furnace data and compute derived quantities.

        Returns:
            current_time (min)
            temp1 (°C)  - TC C
            temp2 (°C)  - TC D
            delta_t (°C) - TC_C − TC_D
            setpoint (°C)
            delta_t_set (°C) - TC_C − Setpoint
            kp, ki, kd
        """
        # collecting data: {{{ 
        current_time = self.get_elapsed_time_min(self._t0, time.time())

        temp1 = self.temperature_c_degc
        temp2 = self.temperature_d_degc
        setpoint = self.setpoint

        delta_t = temp1 - temp2
        delta_t_set = temp1 - setpoint

        kp = self.kp
        ki = self.ki
        kd = self.kd
        #}}}
        #  return statement: {{{ 
        return (
            current_time,
            temp1,
            temp2,
            delta_t,
            setpoint,
            delta_t_set,
            kp,
            ki,
            kd,
        )
        #}}}
    #}}}
    # _clear_log: {{{ 
    def _clear_log(self) -> None:
        self._time_data.clear()
        self._temp1_data.clear()
        self._temp2_data.clear()
        self._delta_t_data.clear()
        self._setpoint_data.clear()
        self._delta_t_set_data.clear()
        self._kp_data.clear()
        self._ki_data.clear()
        self._kd_data.clear()
    #}}}
    # _append_data: {{{ 

    #}}}
    def _append_data(
        self,
        current_time: float,
        temp1: float,
        temp2: float,
        delta_t: float,
        setpoint: float,
        delta_t_set: float,
        kp: float,
        ki: float,
        kd: float,
    ) -> None:
        # append data: {{{ 
        self._time_data.append(current_time)
        self._temp1_data.append(temp1)
        self._temp2_data.append(temp2)
        self._delta_t_data.append(delta_t)
        self._setpoint_data.append(setpoint)
        self._delta_t_set_data.append(delta_t_set)
        self._kp_data.append(kp)
        self._ki_data.append(ki)
        self._kd_data.append(kd)
        #}}}
        # If the log is running, add to the log: {{{ 
        if self.logger is not None:
            self.logger.log(
                [
                    current_time,
                    temp1,
                    temp2,
                    delta_t,
                    setpoint,
                    delta_t_set,
                    kp,
                    ki,
                    kd,
                ]
            )
        #}}} 
    #  log_thermometry: {{{ 
    def log_thermometry(
        self,
        title: Optional[str] = None,
        reset_clock: bool = True,
        base_filename: str = "experiment",
    ) -> None:
        """
        Start continuous logging + plotting of thermometry.

        - Creates a new timestamped logfile automatically.
        - Starts background logger.
        - Starts Matplotlib animation.
        """
        if reset_clock:
            self._t0 = time.time()

        self._clear_log()

        # Create logger with unique timestamped filename
        self.logger = MTFLogger(base_filename=base_filename, dest=self._log_dest)

        # Create plotter
        self.plotter = MTFPlotter(title=title)

        # Start animation
        self.plotter.start_animation(self.update_data)

        print(f"Thermometry logging started. Logging to: {self.logger.filepath}")
    #}}}
    # update_data: {{{  
    def update_data(self, i: int) -> None:
        data = self._fetch_data()
        self._append_data(*data)
        # if there is a plotter, update the data: {{{ 
        if self.plotter is not None:
            self.plotter.update(
                self._time_data,
                self._temp1_data,
                self._temp2_data,
                self._delta_t_data,
                self._setpoint_data,
                self._delta_t_set_data,
                self._kp_data,
                self._ki_data,
                self._kd_data,
            )
        #}}}
    #}}}
    # stop_logging: {{{  
    def stop_logging(self) -> None:
        """
        Stop logging and close resources.
        """
        if self.plotter is not None:
            self.plotter.close()
            self.plotter = None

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
    ) -> None:
        if kp is not None:
            self.kp = kp
        if ki is not None:
            self.ki = ki
        if kd is not None:
            self.kd = kd
        self.print_pid()
    #}}}
    # update_pid_prms: {{{ 
    def update_pid_prms(self, temperature: float) -> None:
        """
        Set PID values based on a calibration vs temperature (°C).
        """
        if temperature >= 450:
            kp = -0.0109 * temperature + 21.835
            ki = 4e-5 * temperature**2 + 0.0192 * temperature + 26.755
            kd = 100.0
        else:
            kp = -0.0318 * temperature + 36.25
            ki = 0.019 * temperature + 2.2
            kd = 0.254 * temperature - 1.6

        self.set_pid(kp, ki, kd)
    #}}}
    # _pid_update_loop: {{{ 
    def _pid_update_loop(self, interval:float = 1) -> None:
        """ 
        Background loop that updates PID parameters based on 
        the current setpoint RBV 
        Runs until the stop event is set
        """
        while not self._pid_thread_stop.is_set():
            try:
                current_sp = self.setpoint
                self.update_pid_prms(current_sp)
            except Exception as e:
                print(f'[PID updater] Error: {e}')
            time.sleep(interval)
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
    #  context_manager: {{{ 

    def __enter__(self) -> "MTFV5PID":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop_logging()


    #}}}
   

#}}}
