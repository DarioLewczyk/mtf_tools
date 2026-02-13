# Usage example: {{{ 
""" 
At the beamline, we could set the variable names
to the motors at the beamline
env = FurnaceEnv(
    xstage=OT_stage_2_X,
    ystage=OT_stage_2_Y,
    det_x=Det_1_X,
    det_y=Det_1_Y,
    det_z=Det_1_Z,
    scanner=BeamlineScanner(xrun),
    ring_current=ring_current,
    shutter=fs,
)
dc = MTFDataCollect(mode=0, log_dest="my_experiment", env=env)
dc.furnace_collection(
    sample_index=bt.list()[0],  # whatever your bt interface is
    sample_xy_coords=(x_pos, y_pos),
    setpoints=[...],
    ramp_rates=[...],
    hold_times=[...],
    filename="beamline_run",
)
"""
#}}}
# Imports: {{{ 
from __future__ import annotations


import os
import time
import numpy as np
from typing import Optional, Sequence
import matplotlib.pyplot as plt

from mtf_tools.controller import MTFV5PID
from mtf_tools.dev.hardware import FurnaceEnv, make_local_env  
#}}}
# MTFDataCollect: {{{ 
class MTFDataCollect:
    """
    High-level runtime wrapper around MTFV5PID for beamline 
    operations.

    - Handles sample motion, scans, logging, and furnace programs.
    - Works both at beamline and locally via FurnaceEnv.
    """

    def __init__(
        self,
        mode: int = 0,
        log_dest: Optional[str] = None,
        env: Optional[FurnaceEnv] = None,
    ) -> None:
        # Controller
        self.ctrl = MTFV5PID(mode=mode, log_dest=log_dest)

        # Environment (motors, scanner, ring current, shutter)
        self.env = env or make_local_env()

        # Base log dir (beamline path vs local)
        if mode == 0:
            base_dir = "/nsls2/data2/pdf/legacy/processed/xpdacq_data/user_data/userAnalysis/"
            self._base_logfile = base_dir
        else:
            self._base_logfile = log_dest or os.path.join(os.getcwd(), "MTF_Logs")

    # --- Convenience accessors --------
    # Temperatures: {{{ 
    @property
    def temperature_c(self) -> float:
        return self.ctrl.temperature_c_degc

    @property
    def temperature_d(self) -> float:
        return self.ctrl.temperature_d_degc

    #}}}
    # Voltage: {{{ 
    @property
    def pctv(self) -> float:
        return self.ctrl.pctv
    #}}}
    # Temperature Controller Params: {{{ 
    @property
    def kp(self) -> float:
        return self.ctrl.kp

    @property
    def ki(self) -> float:
        return self.ctrl.ki

    @property
    def kd(self) -> float:
        return self.ctrl.kd

    @property
    def setpoint(self) -> float:
        return self.ctrl.setpoint

    @property
    def ramp_rate(self) -> float:
        return self.ctrl.ramp_rate
    #}}}
    # stop_pid_updater: {{{ 
    def stop_pid_updater(self):
        self.ctrl.stop_pid_updater()
    #}}}
    # --- Metadata / logging helpers ---
    # useful_info: {{{ 
    def useful_info(self) -> dict:
        info = {
            "xstage": self.env.xstage.read(),
            "ystage": self.env.ystage.read(),
            "Det_1_X": self.env.det_x.read(),
            "Det_1_Y": self.env.det_y.read(),
            "Det_1_Z": self.env.det_z.read(),
            "Voltage_percent": self.pctv,
            "thermocouple_c": self.temperature_c,
            "thermocouple_d": self.temperature_d,
            "setpoint": self.setpoint,
            "ramp_rate": self.ramp_rate,
            "kp": self.kp,
            "ki": self.ki,
            "kd": self.kd,
        }
        if self.env.ring_current is not None:
            try:
                info["ring_current"] = self.env.ring_current.read()
            except Exception:
                info["ring_current"] = "N/A"
        return info
    #}}}
    # write_out_logs: {{{ 
    def write_out_logs(
        self, 
        fname: str, 
        t0: float, 
        uid: str
    ) -> None:
        with open(fname, "a+") as outf:
            outf.write(
                f"{time.time() - t0}, {time.time()}, {uid}, "
                f"{self.temperature_c}, {self.temperature_d}, {self.pctv}, "
                f"{self.kp}, {self.ki}, {self.kd}, "
                f"{self.setpoint}, {self.ramp_rate}\n"
            )
    #}}}
    # start_logging: {{{ 
    def start_logging(self, filename:str = "Experiment") -> None:
        self.ctrl.log_thermometry(title=filename, base_filename=filename)
    #}}}
    # stop_logging: {{{ 
    def stop_logging(self):
        self.ctrl.stop_logging()
    #}}}

    # --- Motion + scan ---------
    # _move_xy_motor: {{{ 
    def _move_xy_motor(self, xpos: float, ypos: float) -> None:
        print(f"Moving x motor to: {xpos}")
        self.env.xstage.move(xpos)
        print(f"Finished moving x motor, moving y motor to {ypos}")
        self.env.ystage.move(ypos)
        print("Finished moving y motor")
    #}}}
    # singlesamplecollect: {{{ 
    def singlesamplecollect(
        self,
        t0: float,
        sample_indices: Sequence[int],
        exposure_time: float,
        sample_xycoords: tuple[float, float],
    ) -> None:
        idx = int(sample_indices[0])
        xpos, ypos = sample_xycoords
        logfile = os.path.join(self._base_logfile, f"experimentlog_samples_{idx}.csv")

        self._move_xy_motor(xpos, ypos)
        print("Collecting data now...")

        uid_sample = self.env.scanner.run(idx, exposure_time, more_info=self.useful_info())
        uid = uid_sample[-1] if isinstance(uid_sample, (tuple, list)) else uid_sample

        self.write_out_logs(logfile, t0, uid)
    #}}}

    # --- Furnace program -------
    # furnace_collection: {{{ 
    def furnace_collection(
        self,
        sample_index: int,
        sample_xy_coords: tuple[float, float],
        setpoints: list[float],
        ramp_rates: list[float],
        hold_times: list[float],
        filename: str = "Experiment",
        exposure_time: int = 6,
        delay_between_measurements: float = 0.5,
        pid_update_rate: float = 1.0,
        overshoot_limit:float = 50, 
    ) -> None:
        """
        Main furnace program + data collection.

        - Uses controller.log_thermometry for live plots/logs.
        - Uses explicit start_adaptive_pid/stop_adaptive_pid.
        """

        print("Your starting PIDs")
        self.ctrl.update_pid_prms(temperature=self.temperature_c)

        print(f"Collecting on sample index: {sample_index}\nSample XY coords: {sample_xy_coords}")

        # Estimate times
        est_times = []
        for i, sp in enumerate(setpoints):
            st = self.temperature_c if i == 0 else setpoints[i - 1]
            rr = ramp_rates[i]
            ht = hold_times[i]
            ramp_time = abs(sp - st) / rr  # minutes
            est_times.append(ramp_time + ht)
            print(
                f"Stage #{i+1}\n\tSetpoint: {sp} °C\n\tramp_rate: {rr} °C/min\n\t"
                f"hold_time: {ht} min\n\tExpected_time: {ramp_time + ht} min"
            )

        print(f"The whole program should take: {np.around(sum(est_times)/60, 2)} h to run")
        print("\n\nIf you are not happy with this, cancel me now using Ctrl + C...")
        for i in range(10):
            print(f"{10 - i} s")
            time.sleep(1)

        # Initial dark + RT collection could be added here if you want

        t0 = time.time()

        # Start thermometry logging + plotting
        self.start_logging(filename=filename)
        

        # Start adaptive PID explicitly
        self.ctrl.start_adaptive_pid(update_rate=pid_update_rate)

        counter = 0

        for i, sp in enumerate(setpoints):
            st = self.temperature_c if i == 0 else setpoints[i - 1]
            rr = ramp_rates[i]
            ht = hold_times[i]

            ramp_time_min = abs(sp - st) / rr
            print(
                f"Stage #{i+1}\n\tSetpoint: {sp} °C\n\tramp_rate: {rr} °C/min\n\t"
                f"hold_time: {ht} min\n\tExpected total time: {ramp_time_min + ht} min"
            )

            # Issue ramp to controller (no implicit PID thread)
            self.ctrl.ramp_furnace(
                setpoint=sp, 
                ramp_rate=rr, 
                start_adaptive_pid=False
            )

            # Ramp loop
            ramp_start = time.time()
            while self.ctrl.get_elapsed_time_min(ramp_start, time.time()) < ramp_time_min:
                self.singlesamplecollect(
                    t0,
                    [sample_index],
                    exposure_time,
                    sample_xy_coords,
                )
                plt.pause(0.001)   # <-- give GUI time to breathe
                counter += 1
                elapsed = self.ctrl.get_elapsed_time_min(ramp_start, time.time())
                print(f"\nThere are {np.around(ramp_time_min - elapsed, 2)} min left in the ramp.\n")
                time.sleep(delay_between_measurements)

            # Hold loop
            hold_start = time.time()
            hold_start_temp = self.temperature_c
            while self.ctrl.get_elapsed_time_min(hold_start, time.time()) < ht:
                self.singlesamplecollect(
                    t0,
                    [sample_index],
                    exposure_time,
                    sample_xy_coords,
                )
                plt.pause(0.001)   # <-- give GUI time to breathe
                counter += 1
                remaining = ht - self.ctrl.get_elapsed_time_min(hold_start, time.time())
                print(
                    f"Finished collecting {counter} samples during hold\n"
                    f"There are {np.around(remaining, 2)} mins left in this hold."
                )
                # Optional: only update PID if temp drifted a lot
                if abs(self.temperature_c - hold_start_temp) >= overshoot_limit:
                    print('OVERSHOOT > LIMIT: {overshoot_limit} C')
                    self.ctrl.update_pid_prms(self.temperature_c)
                time.sleep(delay_between_measurements)

            print(f"Finished Stage #{i+1} of the temperature program")

        total_time_measured = self.ctrl.get_elapsed_time_min(t0, time.time())
        print(
            f"All stages have been successfully completed!\n"
            f"Total time: {total_time_measured} min "
            f"({np.around(total_time_measured/60, 2)} h)\n"
        )

        # Stop adaptive PID + logging
        self.ctrl.stop_adaptive_pid()
        self.ctrl.stop_logging()

    #}}}

#}}}
