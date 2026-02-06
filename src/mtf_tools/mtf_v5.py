# AUTHORSHIP: {{{ 
""" 
Written by: Dario C. Lewczyk
Date: 02/06/2026
"""
#}}}
# IMPORTS: {{{ 
import os
import time
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation

from epics import caget, caput 
# This is a module that stores our PVS 
from .pvs import BL_PVS, LOCAL_PVS 
#}}}
# MTFV5PID: {{{
class MTFV5PID:
    '''
    When initialized, use the mode tag to change the 
    EPICS PVs from LOCAL to BNL PVs
    '''
    # __init__: {{{
    def __init__(self, mode = 0):
        self._mode = mode
        if self._mode == 0:
            PVs = BL_PVS
        elif self._mode == 1:
            PVs = LOCAL_PVS
        # Beamline strings for grabbing information: {{{
        self._bl_comp_pctv = PVs['heater_pct'] #'XF:28ID1-ES{LS336:1-Out:3}Out:Man-RB' 
        #self._bl_comp_I = PVs[''] #'XF:28ID1-ES{LS336:1-Out:3}Out-I' # This is the current, I think. 
        
        self._bl_comp_chan_c_tc = PVs['chan_c_temp'] #'XF:28ID1-ES{LS336:1-Chan:C}T-I'
        self._bl_comp_chan_d_tc = PVs['chan_d_temp'] #'XF:28ID1-ES{LS336:1-Chan:D}T-I'
        
        self._bl_comp_ramp_rate = PVs['ramp_rate'] #'XF:28ID1-ES{LS336:1-Out:3}Val:Ramp-SP'
        self._bl_comp_ramping = PVs['ramping'] # This is the PV for turning on or off the ramp
        
        self._bl_comp_setpoint = PVs['setpoint'] #'XF:28ID1-ES{LS336:1-Out:3}T-SP'
        self._bl_comp_setpoint_rbv = PVs['setpoint_rbv'] # INSTANT SETPOINT
        
        self._bl_comp_range3 = PVs['range'] #'XF:28ID1-ES{LS336:1-Out:3}Val:Range-Sts'

        self._bl_comp_autotune = PVs['autotune']
        
        self._bl_comp_kp_sp = PVs['kp'] #'XF:28ID1-ES{LS336:1-Out:3}Gain:P-SP' # proportional gain string
        self._bl_comp_ki_sp = PVs['ki'] #'XF:28ID1-ES{LS336:1-Out:3}Gain:I-SP'# integral gain string
        self._bl_comp_kd_sp = PVs['kd'] #'XF:28ID1-ES{LS336:1-Out:3}Gain:D-SP'# derivative gain string
        #}}}
        # Constants: {{{
        self.input_c_units = 'c'
        if self._mode == 0:
            self.input_d_units = 'k'
        elif self._mode == 1:
            self.input_d_units = 'c'
        self._psu_maxv = 33

        self._ramp_rate_limit = 1000 # K/min
        self._setpoint_limit = 1250 # degc
        #}}} 
        # Information from temperature controller: {{{
        self._temperature_c = caget(self._bl_comp_chan_c_tc) # primary TC temp (K)
        self._temperature_d = caget(self._bl_comp_chan_d_tc) # secondary TC temp (K)
        self._kp = caget(self._bl_comp_kp_sp) # Proportional gain
        self._ki = caget(self._bl_comp_ki_sp) # Integral gain
        self._kd = caget(self._bl_comp_kd_sp) #Derivative gain
        self._ramp_rate = caget(self._bl_comp_ramp_rate) # read initial ramp rate
        self._setpoint = caget(self._bl_comp_setpoint_rbv) # read initial setpoint
        #self._temp_controller_range = caget()
        self._pctv = caget(self._bl_comp_pctv) # voltage percent (of 33)
        #self._current = caget(self._bl_comp_I) # Current in A ? 
        self._voltage = self._pctv * self._psu_maxv # Gives voltage in V
        #}}}
        # Logging stuff: {{{
        # Initialize logging stuff. 
        self._t0 = time.time()
        self._logfile = 0 # counter for the logfile
        self._time_data = []
        self._temp1_data = []
        self._temp2_data = []
        self._delta_t_data = []
        self._set_point_data = []
        self._voltage_data = []
        #self._current_data = []
        self._kp_data = []
        self._ki_data = []
        self._kd_data = []
        #}}} 
    #}}}
    # Logging properties: {{{
    #LOGGING
    @property
    def time_data(self):
        return self._time_data
    @property
    def thermocouple_c_data(self):
        return self._temp1_data
    @property
    def thermocouple_d_data(self):
        return self._temp2_data
    @property
    def setpoint_data(self):
        return self._set_point_data
    @property
    def voltage_data(self):
        return self._voltage_data
    #@property
    #def current_data(self):
    #    return self._current_data
    @property
    def kp_data(self):
        return self._kp_data
    @property
    def ki_data(self):
        return self._ki_data
    @property
    def kd_data(self):
        return self._kd_data
    @property
    def delta_t_data(self):
        return self._delta_t_data
    #}}}  
    # PSU Properties: {{{
    # PSU
    @property 
    def pctv(self):
        self._pctv = caget(self._bl_comp_pctv)
        return self._pctv
    #@property
    #def current(self):
    #    self._current = caget(self._bl_comp_I) # Current in A ? 
    #    return self._current
    @property
    def voltage(self):
        self._voltage = caget(self._bl_comp_pctv) * self._psu_maxv
        return self._voltage
    #}}}
    # Thermocouple Properties: {{{
    # Thermocouples
    @property
    def temperature_c(self):
        self._temperature_c = caget(self._bl_comp_chan_c_tc)
        return self._temperature_c
    @property
    def temperature_d(self):
        self._temperature_d = caget(self._bl_comp_chan_d_tc)
        return self._temperature_d

    @property
    def temperature_c_degc(self):
        if self._mode == 0:
            # at beamline, need to convert
            return self.conv_k_to_c(self.temperature_c)
        elif self._mode == 1:
            # at home lab, no need to convert
            return self.temperature_c
    @property
    def temperature_d_degc(self):
        if self._mode == 0:
            # at the beamline, need to convert
            return self.conv_k_to_c(self.temperature_d)
        elif self._mode == 1:
            # At the home lab, no need to convert
            return self.temperature_d
    #}}}
    # PID Properties: {{{
    # PROPORTIONAL
    @property
    def kp(self):
        self._kp = caget(self._bl_comp_kp_sp)
        return self._kp
    @kp.setter
    def kp(self, v:float = None):
        if type(v) != float and type(v)!= int:
            raise ValueError('proportional gain must be a number')
        caput(self._bl_comp_kp_sp, v)
        time.sleep(0.01)
        self._kp = caget(self._bl_comp_kp_sp)
        print(f'The proportional gain has been set to: {self.kp}.')
    # INTEGRAL    
    @property
    def ki(self):
        self._ki = caget(self._bl_comp_ki_sp)
        return self._ki
    @ki.setter
    def ki(self, v:float = None):
        if type(v) != float and type(v)!= int:
            raise ValueError('proportional gain must be a number')
        caput(self._bl_comp_ki_sp, v)
        time.sleep(0.01)
        self._ki = caget(self._bl_comp_ki_sp)
        print(f'The integral gain has been set to: {self.ki}.')
    #DERIVATIVE    
    @property
    def kd(self):
        self._kd = caget(self._bl_comp_kd_sp)
        return self._kd
    @kd.setter
    def kd(self, v:float = None):
        if type(v) != float and type(v)!= int:
            raise ValueError('proportional gain must be a number')
        caput(self._bl_comp_kd_sp, v)
        time.sleep(0.01)
        self._kd = caget(self._bl_comp_kd_sp)
        print(f'The derivative gain has been set to: {self.kd}.')
    #}}}
    # OUTPUT RANGE 3: {{{
    @property
    def output_range3(self):
        self._output_range3 = caget(self._bl_comp_range3)
        return self._output_range3
    @output_range3.setter
    def output_range3(self, v:int = 0):
        if v != 0  and v != 1:
            raise ValueError("Output Range (CH3) MUST BE 0 or 1!")
        caput(self._bl_comp_range3, v)
        time.sleep(0.01)
        self._output_range3 = caget(self._bl_comp_range3)
        print(f'The OUT3 Range has been set to: {self.output_range3}')
    #}}}
    # RAMPING: {{{
    @property
    def ramping_range3(self):
        self._ramping = caget(self._bl_comp_ramping)
        return self._ramping
    @ramping_range3.setter
    def ramping_range3(self, v:int = 0):
        if v != 0 and v!= 1:
            raise ValueError("The RAMPING value can only be 0 or 1")
        caput(self._bl_comp_ramping, v)
        time.sleep(0.01)
        self._ramping = caget(self._bl_comp_ramping)
        print(f'The Ramping status is now: {self._ramping}.')
    #}}}
    # Autotune: {{{
    @property
    def autotune(self):
        self._autotune = caget(self._bl_comp_autotune)
        return self._autotune
    @autotune.setter
    def autotune(self, v):
        if v != 0 and v != 1:
            raise ValueError("Autotune only takes 0 or 1")
        caput(self._bl_comp_autotune, v)
        time.sleep(0.01)
        self._autotune = caget(self._bl_comp_autotune)
        print(f'Autotuning status: {self._autotune}.')
    #}}}
    # Ramp Rate: {{{
    # Ramp RATE
    @property
    def ramp_rate(self):
        return self._ramp_rate
    @ramp_rate.setter
    def ramp_rate(self,v:float = None):
        if type(v) != float and type(v) != int:
            raise ValueError('Ramp rate must be a number')
        if v > self._ramp_rate_limit:
            print(f'Your current limit is {self._ramp_rate_limit} K/min. You can change this using self._ramp_rate_limit.')
            v = self._ramp_rate_limit
        caput(self._bl_comp_ramp_rate, v)
        time.sleep(0.01)
        self._ramp_rate = caget(self._bl_comp_ramp_rate)
        print(f'The ramp rate has been set to: {self.ramp_rate} K/min.')
    
    #}}}
    # Setpoint: {{{
    # SETPOINT
    @property
    def setpoint(self):
        self._setpoint = caget(self._bl_comp_setpoint_rbv)
        return self._setpoint
    @setpoint.setter
    def setpoint(self, v:float = None):
        '''
        The value you send to this should be in degrees celsius. 
        It will read out in both. 
        '''
        if type(v) != float and type(v) != int:
            raise ValueError('Setpoint must be a number')
        if v > self._setpoint_limit:
            print(f'Current limit on setpoint is: {self._setpoint_limit}. This can be changed with self._setpoint_limit. BUT DONT DO IT.')
            v = self._setpoint_limit
        if v <= 25:
            if self.input_c_units.lower() == 'c':
                v = 0
            elif self.input_c_units.lower() == 'k':
                v = -273.15 # Default to 0K so no output. 
        v_k = self.conv_c_to_k(v)
        if self.input_c_units.lower() == 'c':
            caput(self._bl_comp_setpoint, v) # send the setpoint in Celsius to the temp controller
        elif self.input_c_units.lower() == 'k':
            caput(self._bl_comp_setpoint, v_k) # send the setpoint in kelvin to the temp controller
        time.sleep(0.01)
        self._setpoint = caget(self._bl_comp_setpoint_rbv) # get the current setpoint from the temp controller
        print(f'Changed setpoint to: {v_k} K ({v} C)')

    #}}}
    # get_current_temp: {{{
    def get_current_temp(self, channel:str = 'C'):
        channel = channel.lower()
        if channel == 'c': 
            tc = self._bl_comp_chan_c_tc
        elif channel == 'd':
            tc = self._bl_comp_chan_d_tc
        current_temp = caget(tc)
        current_temp_deg_c = self.conv_k_to_c(current_temp)
        
        print(f'Current temperature: {current_temp} K ... {current_temp_deg_c} C')
    #}}}
    # conv_k_to_c: {{{
    def conv_k_to_c(self, t, decimals = 2):
        return np.around(t-273.15, decimals)
    #}}} 
    # conv_c_to_k:{{{
    def conv_c_to_k(self,t, decimals = 2):
        return np.around(t+273.15,decimals)
    #}}}
    # print_pid: {{{
    def print_pid(self):
        print(f'Current PID: P: {self.kp}, I: {self.ki}, D: {self.kd}.')
    #}}} 
    # print_setpoint_and_ramp_rate: {{{
    def print_setpoint_and_ramp_rate(self):
        t = self.conv_k_to_c(self.setpoint)
        print(f'Current setpoint: {self.setpoint} K ({t} C), Current ramp rate: {self.ramp_rate} K/min')
    #}}}
    # ramp_furnace: {{{
    def ramp_furnace(self, setpoint = None, ramp_rate = None, kp = None, ki = None, kd = None):
        if setpoint != None:
            self.setpoint = setpoint
        if ramp_rate != None:
            self.ramp_rate = ramp_rate
        if kp != None:
            self.kp = kp
        if ki != None:
            self.ki = ki
        if kd != None:
            self.kd = kd
        self.print_setpoint_and_ramp_rate()
        self.print_pid()

    #}}} 
    # get_elapsed_time_min: {{{
    def get_elapsed_time_min(self, t0, t1):
        return (t1-t0)/60
    #}}}  
    # _fetch_data: {{{
    def _fetch_data(self):
        current_time = self.get_elapsed_time_min(self._t0, time.time())
        temp1 = self.temperature_c_degc
        temp2 = self.temperature_d_degc
        delta_t = temp1 - temp2 # Get difference between the lead thermocouple and secondary
        setpoint = self.setpoint
        voltage = self.voltage
        #current = self.current
        kp = self.kp
        ki = self.ki
        kd = self.kd
        return current_time, temp1, temp2, delta_t, setpoint, voltage, kp, ki, kd
    #}}} 
    # _clear_log: {{{
    def _clear_log(self):
        self._time_data.clear()
        self._temp1_data.clear()
        self._temp2_data.clear()
        self._delta_t_data.clear()
        self._voltage_data.clear()
        self._set_point_data.clear()
        #self._current_data.clear()
        self._kp_data.clear()
        self._ki_data.clear()
        self._kd_data.clear()
    #}}}
    # log_thermometry: {{{
    def log_thermometry(self, reset_clock:bool = True):
        '''
        Use this function to continually log the thermometry of the PSU
        '''
        if reset_clock:
            self._t0 = time.time() # get the time you started the animation.
        # Clear the lists. 
        self._clear_log()
        
        # Create an animation object
        self._fig, (self._ax1, self._ax2, self._ax3, self._ax4, self._ax5) = plt.subplots(5,1, figsize = (10,10))
        
        self._ani = animation.FuncAnimation(self._fig, self.update_data, interval=1000, cache_frame_data=False)
        #if __name__ == '__main__':
        self.show_plot()
    #}}} 
    # show_plot: {{{
    def show_plot(self):
        # Display the plot
        plt.ion()
        plt.tight_layout()
        plt.subplots_adjust(left = 0.2, right = 0.85)
        plt.show(block = False)
    #}}}
    # print_logging_data: {{{
    def print_logging_data(self):
        print(f'times = {self.time_data}')
        print(f'thermocouple_c = {self.thermocouple_c_data}')
        print(f'thermocouple_d = {self.thermocouple_d_data}')
        print(f'delta_t = {self.delta_t_data}')
        print(f'setpoint = {self.setpoint_data}')
        print(f'kp = {self.kp_data}')
        print(f'ki = {self.ki_data}')
        print(f'kd = {self.kd_data}')

    #}}}
    # update_data: {{{
    def update_data(self,i):
        current_time, temp1, temp2,delta_t, setpoint, voltage, kp, ki, kd = self._fetch_data() 
        # add data to lists: {{{
        self._time_data.append(current_time)
        self._temp1_data.append(temp1)
        self._temp2_data.append(temp2)
        self._delta_t_data.append(delta_t)
        self._set_point_data.append(setpoint)
        self._voltage_data.append(voltage)
        #self._current_data.append(current)
        self._kp_data.append(kp)
        self._ki_data.append(ki)
        self._kd_data.append(kd)
        #}}}
        # clear previous data from plots: {{{
        self._ax1.cla()
        self._ax2.cla()
        self._ax3.cla()
        self._ax4.cla()
        self._ax5.cla()
        #}}}
        # Plot temperature on first axis: {{{
        self._ax1.plot(self._time_data, self._temp1_data, label='Thermocouple C')
        self._ax1.plot(self._time_data, self._temp2_data, label='Thermocouple D')
        self._ax1.plot(self._time_data, self._set_point_data, label='Set Point', linestyle='--')
        self._ax1.set_ylabel('Temperature (°C)')
        self._ax1.set_xlabel('Time (min)')
        self._ax1.legend(loc='upper left')
        #}}} 
        # Plot ∆T on second axis{{{
        self._ax2.plot(self._time_data, self._delta_t_data, label='∆T', color='tab:green')
        self._ax2.set_ylabel('Temperature (°C)')
        self._ax2.set_xlabel('Time (min)')
        self._ax2.legend(loc='upper left')
        #}}} 
        # Plot the kP on the 3rd axis {{{
        self._ax3.plot(self._time_data, self._kp_data, label = 'kP', color = 'tab:red')
        self._ax3.set_ylabel('Proportional Gain')
        self._ax3.set_xlabel('Time (min)')
        self._ax3.legend(loc='upper left')
        #}}}
        # Plot the kI on the 4th axis{{{
        self._ax4.plot(self._time_data, self._ki_data, label = 'kI', color = 'tab:blue')
        self._ax4.set_ylabel('Integral Gain')
        self._ax4.set_xlabel('Time (min)')
        self._ax4.legend(loc='upper left')
        #}}}
        # Plot the kD on the 5th axis{{{
        self._ax5.plot(self._time_data, self._kd_data, label = 'kD', color = 'tab:green')
        self._ax5.set_ylabel('Derivative Gain')
        self._ax5.set_xlabel('Time (min)')
        self._ax5.legend(loc='upper left')
        #}}}
        # # Close the plot after 10 updates
        # if len(self._time_data) >= 10:
        #     plt.close(self._fig)
    #}}}
    # stop_logging: {{{
    def stop_logging(self, base_filename:str = 'experiment', dest:str = None):
        '''
        This will close the plotting window and stop the logging of thermometry

        When this happens, all of the logs will be written to a file. 
        '''
        home = os.getcwd()
        if dest:
            if os.path.exists(dest):
                os.chdir(dest)
            else:
                os.mkdir(dest)
                os.chdir(dest)
        dest = os.getcwd()
        plt.close(self._fig) # Close the figure that is causing lists to be written to.
        filename = f'{base_filename}_{self._logfile}.csv'
        with open(filename, 'w') as f:
            for i, t in enumerate(self.time_data):
                if i == 0:
                    f.write('Time, TC_C, TC_D, Delta_T, Setpoint, kP, kI, kD\n')
                f.write(f'{t}, {self.thermocouple_c_data[i]}, {self.thermocouple_d_data[i]}, {self.delta_t_data[i]}, {self.setpoint_data[i]}, {self.kp_data[i]}, {self.ki_data[i]}, {self.kd_data[i]}\n')
            f.close()
        print(f'Log of thermometry saved to: {os.path.join(dest, filename)}\n')
        os.chdir(home)
        self._logfile += 1 # increase the counter
    #}}} 
    #set_pid: {{{
    def set_pid(self, kp:float = None, ki:float = None, kd:float = None):
        if kp != None:
            self.kp = kp
        if ki != None:
            self.ki = ki
        if kd != None:
            self.kd = kd
        self.print_pid()
    #}}}    
    # update_pid_prms: {{{
    def update_pid_prms(self, temperature:float = None):
        '''
        This function takes a temperature and will return PID values for 
        that temperature based on calibrations that have been done previously. 
        TEMPERATURE MUST BE IN DEG C
        '''
        if temperature >= 450:
            kp = -0.0109*temperature + 21.835
            ki = 4*10**(-5)*temperature**2 + 0.0192*temperature + 26.755
            kd = 100 # Derivative is always high. 
        else:
            kp = -0.0318*temperature + 36.25 # This is a 2 point calib based on 200C PIDs
            ki = 0.019*temperature + 2.2
            kd = 0.254*temperature - 1.6


        self.set_pid(kp, ki, kd) # Set the values
    #}}}

#}}}
