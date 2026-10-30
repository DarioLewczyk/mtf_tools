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
import threading
import queue

from mtf_tools.temp_controller.controller import LS336Controller
from mtf_tools.dev.hardware import FurnaceEnv, BeamlineScanner, make_local_env  
from mtf_tools.darks.darkcollector import DarkCollector
from mtf_tools.shutter.shutter_controller import ShutterController
from mtf_tools.runtime.experiment_protocol import ExperimentProtocol
from mtf_tools.runtime.multi_sample import MultiSampleCollector
from mtf_tools.runtime.end_of_run import EndOfRun
from mtf_tools.temp_logging.plotter import MTFPlotter
#}}}
# Environment_Maker: {{{ 
def make_beamline_env():
    """ 
    At the beamline, all of these motors should be correct
    This will allow us to effectively 
    initialize the MTFExperimentController
    right at the beamline without having to worry about 
    defining the environment
    """
    return FurnaceEnv(
        xstage=OT_stage_2_X,
        ystage=OT_stage_2_Y,
        det_x=Det_1_X,
        det_y=Det_1_Y,
        det_z=Det_1_Z,
        scanner=BeamlineScanner(xrun),
        ring_current=ring_current,
        shutter=fs,
    )
#}}}
# MTFExperimentController: {{{ 
class MTFExperimentController:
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
        self.ctrl = LS336Controller(mode=mode, log_dest=log_dest)    
        # skip ramp failsafe
        self.skip_ramp = False
        
        # Environment (motors, scanner, ring current, shutter){{{
        if env is not None:
            self.env = env
        else:
            if mode == 0:
                print(f'Entering mode {mode}: BEAMLINE Environment Loading...')
                self.env = make_beamline_env()
                print('BEAMLINE Environment Ready')
            else:
                print(f'Entering mode {mode}: SIM Environment Loading...')
                self.env = make_local_env() 
                print('SIM Environment Ready')
        #}}} 
        # Useful DataClasses: {{{ 
        # Enable shutter control (Fast Shutter)
        self.shutter = ShutterController(self.env)
        # Enable Dark Collection
        self.dark = DarkCollector(self.env) # Initialize darks

        # Enable multi sample collection: 
        self.multi = MultiSampleCollector(self.env, self.singlesamplecollect)

        # For stopping the furnace collection
        self._stop_furnace_event = threading.Event()

        # Get things to end the run: 
        self.end = EndOfRun(
            ctrl = self.ctrl,
            shutter = self.shutter,
        )

        #}}}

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
        sample_index:int,
        exposure_time: float,
        sample_xycoords: tuple[float, float] | None = None,
    ) -> None:
        idx = int(sample_index)
        
        logfile = os.path.join(self._base_logfile, f"experimentlog_samples_{idx}.csv")

        if sample_xycoords is not None:
            xpos, ypos = sample_xycoords
            self._move_xy_motor(xpos, ypos)
        print("Collecting data now...")
        dark_uid = self.dark.get_dark_uid(exposure_time)
        uid_sample = self.env.scanner.run(
            idx, exposure_time, more_info={
                **self.useful_info(),
                "dark_uid":dark_uid,
            }
        )
        uid = uid_sample[-1] if isinstance(uid_sample, (tuple, list)) else uid_sample

        self.write_out_logs(logfile, t0, uid)
    #}}}


    # --- Furnace program -------
    # run_furnace_async: {{{ 
    def run_furnace_async(self, protocol: ExperimentProtocol):
        """
        Run furnace_collection in a background thread so the REPL stays usable.
        """
        self._stop_furnace_event.clear()
        # Start logging thermometry: {{{ 
        self.ctrl.log_thermometry(
                title=protocol.experiment_name,
                base_filename= protocol.experiment_name,
                plotting_interval_s= protocol.log_plt_interval,
                logging_interval_s= protocol.log_data_interval,
                plotting= protocol.log_plotting,
        ) 
        #}}}
        # Start the Experiment: {{{ 
        t = threading.Thread(
            target=self._furnace_collection_wrapper,
            args=(protocol,), 
            daemon=True
        )
        #}}}
        self._furnace_thread = t
        t.start()
        print("[MTF] Furnace program started in background thread.") 
    #}}}
    # stop_furnace_program: {{{ 
    def stop_furnace_program(self):
        print("[MTF] Stop requested.")
        self._stop_furnace_event.set()
    
        try:
            print("[MTF] Aborting Scan (if stuck)")
            self.env.scanner.abort()
        except Exception:
            pass
    
        if self._furnace_thread and self._furnace_thread.is_alive():
            self._furnace_thread.join(timeout=2.0)
     
        print("[MTF] Furnace program stopped.")
      
    #}}}
    # _furnace_collection_wrapper: {{{ 
    def _furnace_collection_wrapper(self, 
        protocol:ExperimentProtocol
    ):
        try:
            self.furnace_collection(protocol = protocol)
        except Exception as e:
            print(f"[MTF] Furnace program error: {e}")
        finally:
            print("[MTF] Furnace program finished.")

    #}}}
    # furnace_collection: {{{ 
    def furnace_collection(
        self,
        protocol:ExperimentProtocol, 
    ) -> None:
        """
        Main furnace program + data collection.

        - Uses controller.log_thermometry for live plots/logs.
        - Uses explicit start_adaptive_pid/stop_adaptive_pid.
        """ 
        # Validate the protocol: {{{ 
        protocol.validate()
        self.ctrl.current_protocol = protocol
        sample_index = protocol.sample_idx
        sample_xy_coords = protocol.sample_xy_coords
        setpoints = protocol.setpoints
        ramp_rates = protocol.ramp_rates
        hold_times = protocol.hold_times
        self.dark.dark_window = protocol.dark_window 
        #}}} 
        xpos, ypos = sample_xy_coords
        self._move_xy_motor(xpos, ypos) # Move to the position of the sample once. 
        #  SAFETY SET FURNACE TO JUST ABOVE 25 C for start {{{ 
        self.ctrl.output3_mode = 1 # PID Mode ensured
        self.ctrl.ramp_furnace(
                setpoint=self.ctrl.temperature_c_degc, 
                ramp_rate=1000, 
                start_adaptive_pid=False,
                mark_as_ramp=False,
        )
        self.ctrl.output_range3 = 1
        #}}}
        # Start GUI if not using multithreading: {{{ 
        if threading.current_thread() is threading.main_thread():
            self.ctrl.log_thermometry(
                title=protocol.experiment_name,
                base_filename= protocol.experiment_name,
                plotting_interval_s= protocol.log_plt_interval,
                logging_interval_s= protocol.log_data_interval,
                plotting=protocol.log_plotting, 
            ) 
        #}}}
        # Estimate Times and Preview Experiment: {{{ 
        print("Your starting PIDs")
        self.ctrl.update_pid_prms(temperature=self.temperature_c)

        print(f"Collecting on sample index: {sample_index}\n")
        print(f"Sample XY coords: {sample_xy_coords}")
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
        #}}}
        #  Initial Darks if requested: {{{ 
        if protocol.initial_dark:
            dark_uid = self.dark.get_dark_uid(protocol.exposure_time)
        t0 = time.time()   
        #}}}
        # Experiment Loop: {{{ 
        counter = 0
        for i, sp in enumerate(setpoints):
            self.ctrl.current_stage_index = i  # track this for state changes!
            strategy = protocol.make_strategy_for_stage(i)  # control strat

            # Stage parameters: {{{ 
            st = self.temperature_c if i == 0 else setpoints[i - 1]
            rr = ramp_rates[i]
            ht = hold_times[i]

            ramp_time_min = abs(sp - st) / rr
            min_ramp_time = ramp_time_min * 0.8  # 80% of expected time
            print(
                f"Stage #{i+1}\n\tSetpoint: {sp} °C\n\tramp_rate: {rr} °C/min\n\t"
                f"hold_time: {ht} min\n\tExpected total time: {ramp_time_min + ht} min"
            )
            #}}}

            # --- RAMP PHASE --- {{{
            # Execute control strategy (PID / voltage / hybrid)
            strategy.start(self.ctrl, sp, rr)

            # Issue ramp to controller (no implicit PID thread)
            #self.ctrl.ramp_furnace(
            #    setpoint=sp, 
            #    ramp_rate=rr, 
            #    start_adaptive_pid=False
            #) 
            
            # LOG start of ramp
            ramp_start = time.time()
            self.ctrl.furnace_state.start_ramp(
                target_sp=sp,
                min_ramp_time=min_ramp_time * 60  # min → s
            )
           
            ramp_counter = 0
            while not self._stop_furnace_event.is_set():
                # Let the strategy run its logic (Manual V or PID Handoff)
                handoff = strategy.update(self.ctrl)
                if handoff is not None:
                    # This means that the hybrid mode finished what it was doing
                    # Ready to go back to PID Mode
                    # Hybrid mode freezes its MOut
                    # Hybrid mode also sets the setpoint at current temp
                    # With an instant ramp rate
                    # Update the furnace ramp to be the correct one
                    time.sleep(2)
                    self.ctrl.ramp_furnace(
                        setpoint=sp,
                        ramp_rate=rr, 
                        start_adaptive_pid=False,
                        mark_as_ramp=True,
                    )

                elapsed = self.ctrl.get_elapsed_time_min(ramp_start, time.time())

                # Auto / time‑based ramp completion guardrails: {{{ 
                if not protocol.use_auto_ramp_detection:
                    if elapsed >= ramp_time_min:
                        print(f'[MTF] Ramp complete (waited expected time {ramp_time_min:.2f} min)')
                        break
                else:
                    if elapsed < min_ramp_time:
                        still_ramping = True
                    else:
                        still_ramping = self.ctrl.furnace_state.is_ramping(
                                protocol, stage_idx = i
                        )

                    if not still_ramping:
                        print(f'[MTF] Ramp complete (passed guardrail {min_ramp_time:.2f} min)')
                        break
                    if self.skip_ramp:
                        print('[MTF] USER INTERRUPTED RAMP.')
                        self.skip_ramp = False
                        break

                    if (
                        elapsed > ramp_time_min * 1.05 
                        and still_ramping  
                    ):
                        print('[MTF] Auto ramp detection failed -> switching to time based')
                        protocol.use_auto_ramp_detection = False
                #}}}

                # Darks during ramp: {{{ 
                if protocol.darks_during_ramp:
                    dark_uid = self.dark.get_dark_uid(protocol.exposure_time)
                #}}}

                # Collect sample: {{{ 
                self.singlesamplecollect(
                    t0,
                    sample_index,
                    protocol.exposure_time,
                    sample_xy_coords,
                ) 
                #}}}

                ramp_counter += 1
                counter += 1
                remaining = ramp_time_min - self.ctrl.get_elapsed_time_min(ramp_start, time.time())
                print(f'Collected {ramp_counter} patterns during ramp')
                print(f"\nThere are {np.around(remaining, 2)} min")
                print(" left in the ramp.\n")
                time.sleep(protocol.delay_between_measurements)

                # Stall detection: {{{ 
                if self.ctrl.furnace_state.is_stalled(protocol):
                    print(f'[WARNING] Furnace appears stalled before {sp} C')
                    break
                #}}}
            #}}}

            # --- SETTLING PHASE --- {{{
            settle_counter = 0
            settle_start = time.time()
            settle_start_temp = self.temperature_c

            if not self.ctrl.furnace_state.is_stalled(protocol):
                while (
                    not self._stop_furnace_event.is_set() 
                    and protocol.use_auto_settle_detection
                ):
                    elapsed = self.ctrl.get_elapsed_time_min(settle_start, time.time())
                    if elapsed >= 10:
                        print('[MTF] Waited limit (10 min) to settle, going to hold')
                        break

                    if protocol.use_auto_settle_detection:
                        if self.ctrl.furnace_state.is_settled(protocol):
                            settle = protocol.settle_band
                            print(f'[MTF] Furnace has successfully settled within ± {settle} C')
                            break     

                    # Darks during settle: {{{ 
                    if (
                        protocol.darks_during_hold 
                        and settle_counter % protocol.interval_for_darks == 0
                    ):
                        dark_uid = self.dark.get_dark_uid(protocol.exposure_time)
                    #}}}

                    # Collect sample: {{{ 
                    self.singlesamplecollect(
                        t0,
                        sample_index,
                        protocol.exposure_time,
                        sample_xy_coords,
                    )
                    #}}}

                    # Status + PID drift guard: {{{ 
                    settle_counter += 1
                    counter += 1
                    remaining = 10 - self.ctrl.get_elapsed_time_min(settle_start, time.time())
                    print(
                        f"Finished collecting {settle_counter} samples during Settle\n"
                        f"There are {np.around(remaining, 2)} mins left to settle."
                    ) 

                    if abs(self.temperature_c - settle_start_temp) >= protocol.overshoot_limit:
                        print('OVERSHOOT > LIMIT: {overshoot_limit} C')
                        self.ctrl.update_pid_prms(self.temperature_c)
                    #}}}

                    time.sleep(protocol.delay_between_measurements)
            else:
                print('[WARNING] Skipping settling due to a stall')
            #}}}

            # --- HOLD PHASE --- {{{
            hold_counter = 0
            hold_start = time.time()
            hold_start_temp = self.temperature_c

            while (
                not self._stop_furnace_event.is_set()
                and self.ctrl.get_elapsed_time_min(hold_start, time.time()) < ht
            ):
                # Darks during hold: {{{ 
                if protocol.darks_during_hold and hold_counter % protocol.interval_for_darks == 0:
                    dark_uid = self.dark.get_dark_uid(protocol.exposure_time)
                #}}}

                # Collect sample: {{{ 
                self.singlesamplecollect(
                    t0,
                    sample_index,
                    protocol.exposure_time,
                    sample_xy_coords,
                )
                #}}}

                # Status + PID drift guard: {{{ 
                hold_counter += 1
                counter += 1
                remaining = ht - self.ctrl.get_elapsed_time_min(hold_start, time.time())
                print(
                    f"Finished collecting {hold_counter} samples during hold\n"
                    f"There are {np.around(remaining, 2)} mins left in this hold."
                ) 

                if abs(self.temperature_c - hold_start_temp) >= protocol.overshoot_limit:
                    print('OVERSHOOT > LIMIT: {overshoot_limit} C')
                    self.ctrl.update_pid_prms(self.temperature_c)
                #}}}

                time.sleep(protocol.delay_between_measurements)

            print(f"Finished Stage #{i+1} of the temperature program")
            #}}}
        #}}}

        # Wrap‑up: {{{ 
        total_time_measured = self.ctrl.get_elapsed_time_min(t0, time.time())
        print(
            f"All stages have been successfully completed!\n"
            f"Total time: {total_time_measured} min "
            f"{counter} Patterns Collected"
            f"({np.around(total_time_measured/60, 2)} h)\n"
        )

        self.end.cleanup()
        #}}}
    #}}}

