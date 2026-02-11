# Authorship: {{{
'''
Written by: Dario C. Lewczyk
Date: 07-25-2025
'''
#}}}
# Imports: {{{
import os
import time
import numpy as np

from __future__ import annotations
from typing import Optional

from mtf_tools.controller import MTFV5PID

class GenericMotor:
    def __init__(self, name:str):
        self.name = name
    def read(self):
        return f'FAKE: {self.name} at position'
    def move(self, v):
        return f'FAKE: {self.name} moved to {v}'


try:
    bsui # This will work at the beamline
    xstage = OT_stage_2_X
    ystage = OT_stage_2_Y
except:
    # Allow local development without BL Hardware
    def xrun(idx, et, more_info = None):
        print(f'Running sample {idx} for {et}') 
        return 0, 'uuid'
    glbl = {}
    OT_stage_2_X = GenericMotor('OT_stage_2_X')
    xstage = GenericMotor('xstage')
    ystage = GenericMotor('ystage')
    Det_1_X = GenericMotor('Det_1_X')
    Det_1_Y = GenericMotor('Det_1_Y')
    Det_1_Z = GenericMotor('Det_1_Z')
    ring_current = None
    fs = None
    
#}}}
# MTFDataCollect: {{{
class MTFDataCollect(MTFV5PID):
    # __init__{{{
    def __init__(
            self, 
            mode:int = 0,
            log_dest: Optional[str] = None,
    ) -> None:
        """ 
        mode: 
            0 == BL PVs
            1 == Local PVs
        log_dest:
            if using BL computer: folder inside of /userAnalysis to save data
            if using local computer: path to where you want to save data
        """
        if mode == 0:
            base_dir = '/nsls2/data2/pdf/legacy/processed/xpdacq_data/user_data/userAnalysis/'
            if log_dest:
                log_dest = os.path.join(base_dir, log_dest)
        elif mode == 1:
            if not log_dest:
                log_dest = os.path.join(os.getcwd(), 'MTF_Logs')
    
        MTFV5PID.__init__(self, mode=mode, log_dest=log_dest)
        
        self._base_logfile = '/nsls2/data2/pdf/legacy/processed/xpdacq_data/user_data/userAnalysis/'
    #}}}
    # useful_info: {{{
    def useful_info():
        useful_info_dict = {}

        useful_info_dict['OT_stage_2_X'] = OT_stage_2_X.read() # Read the optical table motor x position
        useful_info_dict['xstage'] = xstage.read() # Position of the stage x motor
        useful_info_dict['ystage'] = ystage.read() # Position of the stage y motor
        useful_info_dict['Det_1_X'] = Det_1_X.read() # Read the X position of the detector
        useful_info_dict['Det_1_Y'] = Det_1_Y.read()  #Read the Y position of the detector
        useful_info_dict['Det_1_Z'] = Det_1_Z.read() # Read the Z position of the detector
        useful_info_dict['Voltage_percent'] = self.pctv # This is from the MTFV3PID class. 
        useful_info_dict['thermocouple_c'] = self.temperature_c # This is the C slot thermocouple
        useful_info_dict['thermocouple_d'] = self.temperature_d # This is the D slot thermocouple
        useful_info_dict['setpoint'] = self.setpoint # setpoint for temperature controller
        useful_info_dict['ramp_rate'] = self.ramp_rate # ramp rate for the temperature controller
        useful_info_dict['kp'] = self.kp # kP term
        useful_info_dict['ki'] = self.ki # kI term
        useful_info_dict['kd'] = self.kd # kD term
        useful_info_dict['ring_current'] = ring_current.read() # This reads the current ring current.
        
        return useful_info_dict
    #}}}
    # write_out_logs: {{{
    def write_out_logs(self, fname, t0, uid):
        '''
        This function adds information to the output logs
        '''
        outf = open(fname, 'a+')
        outf.write(f'{time.time() - t0}, {time.time()}, {uid}, {self.temperature_c}, {self.temperature_d}, {self.pctv}, {self.kp}, {self.ki}, {self.kd}, {self.setpoint}, {self.ramp_rate}\n')
        outf.close()
    #}}}
    # singlesamplecollect: {{{
    def singlesamplecollect(self, t0, sample_indices, exposure_time, sample_xycoords):
        # Get the log path
        logfile = os.path.join(self._base_logfile, f'experimentlog_samples_{sample_indices[0]}.csv') 
        xpos = sample_xycoords[0][0]
        ypos = sample_xycoords[0][1]
        self._move_xy_motor(xpos,ypos)
        print('Collecting data now...')
        # collects data and gives a unique uid for the sample collection
        uid_sample = xrun(int(sample_indices[0]), exposure_time, more_info = self.useful_info()) 
        self.write_out_logs(logfile, t0, uid_sample[-1]) # Update the logfile
    #}}}
    # multisamplecollect: {{{
    def multisamplecollect(
            self, 
            t0, 
            numsamples, 
            exposure_time, 
            sample_indices, 
            sample_xycoords
    ):
        for i, j in zip(range(0, numsamples), sample_indices):
            # Get the log path
            logfile = os.path.join(self._base_logfile, f'experimentlog_samples_{sample_indices[i]}.csv') 
            print(f'Moving to sample: {i+1}')
            i = int(i)
            xpos = sample_xycoords[i][0]
            ypos = sample_xycoords[i][1]
            self._move_xy_motor(xpos,ypos)
            print('Collecting data now')
            uid_sample = xrun(int(j), exposure_time, more_info = self.useful_info())
            self.write_out_logs(logfile, t0, uid_sample[-1])
    #}}} 
    # _move_xy_motor: {{{
    def _move_xy_motor(self, xpos,ypos):
        print(f'Moving x motor to: {xpos}')
        xstage.move(xpos)
        print(f'Finished moving x motor, moving y motor to {ypos}')
        ystage.move(ypos)
        print('Finished moving y motor')
    #}}}
    # furnace_collection: {{{
    def furnace_collection(self,
            sample_index= None, 
            sample_xy_coords = None, 
            setpoints:list = [0], 
            ramp_rates:list = [200], 
            hold_times:list = [], 
            filename:str = 'Experiment', 
            exposure_time:str = 6, 
            dark_window = 0.1, 
            delay_after_dark = 1,
            darks_during_collection:bool = True,
            interval_for_darks:int = 5,
            darks_during_ramp:bool = False,
            delay_between_measurements = 0.5,
            thermometry_interval = 5,
            ease_up_to_temperature = [False],
            easing_offset = [100],
            easing_rate = [100],
            pid_update_rate:float = 1.0
    ):
        '''
        This is the main code for running data collections using the MTF

        sample_index: The index of the sample in your bt.list()
         
        setpoints: list of setpoints for each segment of the temperature profile
        ramp_rates: list of the ramp rates (K/min) for each segment of the ramps
        hold_times: list of hold times (in minutes for each segment).

        ** use bt.list() to determine what the exposure times are.  
        exposure_time = 2 means a 1s exposure (based on bt.list())
        
        default dark collection: 0.1
        delay_after_dark = 1s by default

        delay_between_measurements = 1s by default to cut down on some of the excess data.
        
        Code updates PIDs automatically.
        pid_update_rate: time in s over which PIDs will update automatically


        REMEMBER TEMPERATURE MUST BE IN DEGREES CELSIUS FOR THE CALCULATIONS
        '''
        print('Your starting PIDs')
        # Update the PID values for the current temperature
        self.update_pid_prms(temperature=self.temperature_c_degc) 
        
        print(f'Collecting on sample index: {sample_index}\nSample XY coords: {sample_xy_coords}')
        est_times = []
        for i, sp in enumerate(setpoints):
            if i == 0:
                st = self.temperature_c_degc
            else:
                st = setpoints[i-1] # Get the previous setpoint
            rr = ramp_rates[i]
            ht = hold_times[i]
            
            ramp_time = st/rr # Gives time in minutes to ramp
            est_time = ramp_time + ht
            est_times.append(est_time)
            print(f'Stage #{i+1}\n\tSetpoint: {sp} C\n\tramp_rate: {rr} C/min\n\t')
            print(f'hold_time: {ht} min\n\tExpected_time: {est_time} min')

        print(f'The whole program should take: {np.around(sum(est_times)/60, 2)} h to run')
        runprogram = 'y'
        print('\n\nIf you are not happy with this, cancel me now using Crtl + C...')
        for i in range(10):
            print(f'{10-i} s')
            time.sleep(1)
        if runprogram == 'y' or runprogram == '':
            print('Dark Dance Initializing...')
            glbl['dk_window'] = dark_window
            time.sleep(delay_after_dark)
            xrun(0, exposure_time) # collects the dark and saves the pattern into the dump directory
            time.sleep(1)
            glbl['dk_window'] = 1000000
            time.sleep(1)
            print('Dark Dance Complete... Now Science!')
            print('\nCollecting data at room temperature now.')
            t0 = 0
            self.singlesamplecollect(t0, [sample_index], exposure_time, sample_xy_coords)
            print('Starting heating program')
            t0 = time.time() # Get the actual starting time. 
            # TEMPERATURE PROGRAM
            # Start off by logging the thermometry and opening a GUI window 
            #to monitor the thermometry of the furnace. 
            self.log_thermometry(title = filename, base_filename= filename) 
            # LOOP THROUGH THE SETPOINTS
            for i, sp in enumerate(setpoints):
                if i == 0:
                    st = self.temperature_c_degc
                else:
                    st = setpoints[i-1] # Get the previous setpoint
                rr = ramp_rates[i]
                ht = hold_times[i]
                ramp_time = np.around(st/rr, 2) # Gives time in minutes to ramp
                est_time = np.around((ramp_time + ht), 2) # Hours for the segment. 
                print(f'Stage #{i+1}\n\tSetpoint: {sp} C\n\tramp_rate: {rr} C/min\n\t')
                print('hold_time: {ht} min\n\t')
                print('Expected total time: {est_time} min ({np.around(est_time/60, 2)} h)')
                # Ramp the furnace. 
                self.ramp_furnace(setpoint=sp, ramp_rate=rr, update_rate=pid_update_rate) 
                t1 = time.time()
                elapsed = self.get_elapsed_time_min(t0=t0, t1=t1)
                while elapsed < ramp_time:
                    # if darks during ramp: {{{ 
                    if darks_during_ramp:
                        print('One hot dark coming up...')
                        glbl['dk_window'] = dark_window
                        time.sleep(delay_after_dark)
                        xrun(0, exposure_time) # collects the dark and saves the pattern into the dump directory
                        time.sleep(1)
                        glbl['dk_window'] = 1000000
                        time.sleep(1)
                    #}}}
                    # Collect a sample
                    self.singlesamplecollect(t0, sample_indices, exposure_time, sample_xy_coords) 
                    print(f'\n\nThere are {ramp_time - elapsed} min left in the ramp.\n')
                    #self.update_pid_prms(self.temperature_c_degc) # Update the PID parameters. 
                    time.sleep(0.5) # Wait half a second between collections. 
                    elapsed = self.get_elapsed_time_min(t0=t0, t1=time.time())
                    #  if your segment calls for easing to a setpoint: {{{ 
                    try:
                        if ease_up_to_temperature[i] and not ease_initiated:
                            ease_initiated = self.ease_to_temp(setpoint = sp, easing_offset=easing_offset[i], easing_rate= easing_rate[i])
                    except:
                        pass
                    #}}}
                # NOW, we should be at the hold stage. 
                counter += 1
                # Record the temperature at the start of hold. 
                hold_start_temp = self.temperature_c_degc 
                hold_start = time.time() # Start of the hold (s)
                while ht > self.get_elapsed_time_min(hold_start, time.time()):
                    self.singlesamplecollect(t0, sample_indices, exposure_time, sample_xy_coords) # Collect a sample
                    counter += 1
                    remaining_time = np.around(ht - self.get_elapsed_time_min(hold_start, time.time()), 2) # Get elapsed time since start of hold
                    print(f'Finished collecting {counter} samples during hold\nThere are {remaining_time} mins left in this hold.')
                    if np.abs(self.temperature_c_degc - hold_start_temp) >= 50:
                        # If the temperature has shifted by more than  50 degrees, update the PIDs
                        self.update_pid_prms(self.temperature_c_degc) # Get new PIDs for the current temperature. 
                print(f'Finished Stage #{i+1} of the temperature program')
            total_time_measured = self.get_elapsed_time_min(t0, time.time())
            print(f'All stages have been successfully completed!\nTotal time: {total_time_measured} min ({np.around(total_time_measured/60, 2)} h)\n')
            self.end_stuff(filename = filename)
    #}}}
    # end_stuff {{{
    def end_stuff(self, filename:str = None):
        self.ramp_furnace(0,1000) # Ramp furnace down to RT as fast as possible
        fs.set('Close') # Close the fast shutter
        if filename:
            self.stop_logging(base_filename=filename, dest=os.path.join(self._base_logfile, 'mtf_thermometry_logs'))
    
    #}}}
    # print_furnace_run_info#
#}}}

