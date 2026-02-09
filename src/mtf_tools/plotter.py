# Authorship: {{{ 
""" 
Written by: Dario C. Lewczyk
Date: 02/06/2026
"""
#}}}
# Imports: {{{ 
from __future__ import annotations

import matplotlib.pyplot as plt
import matplotlib.animation as animation
from typing import Sequence
#}}}
# MTFPlotter: {{{ 
class MTFPlotter:
    """
    Handles plotting of furnace data.

    Expects time-series arrays; does not know about EPICS or logging.
    """
    # __init__: {{{ 
    def __init__(self, title: str | None = None) -> None:
        self.fig, self.axes = plt.subplots(5, 1, figsize=(10, 10))
        self.ax_temp, self.ax_delta, self.ax_kp, self.ax_ki, self.ax_kd = self.axes

        if title:
            self.fig.suptitle(title, fontsize=14)

        plt.ion()
        plt.tight_layout()
        plt.subplots_adjust(left=0.2, right=0.85)
        plt.show(block=False)

        self._ani: animation.FuncAnimation | None = None
    #}}}
    # start_animation: {{{ 
    def start_animation(self, update_func) -> None:
        """
        Start a Matplotlib FuncAnimation.

        `update_func(i)` should handle fetching + updating data and calling `self.update(...)`.
        """
        self._ani = animation.FuncAnimation(
            self.fig,
            update_func,
            interval=1000,
            cache_frame_data=False,
        )
    #}}}
    #  update: {{{ 
    def update(
        self,
        time_data: Sequence[float],
        t1: Sequence[float],
        t2: Sequence[float],
        dt: Sequence[float],
        sp: Sequence[float],
        dt_set: Sequence[float],
        kp: Sequence[float],
        ki: Sequence[float],
        kd: Sequence[float],
    ) -> None:
        """Redraw all plots with the provided data arrays."""
        #  axis definitions: {{{ 
        self.ax_temp.cla()
        self.ax_delta.cla()
        self.ax_kp.cla()
        self.ax_ki.cla()
        self.ax_kd.cla()
        #}}} 
        # Temperature plots: {{{ 
        self.ax_temp.plot(time_data, t1, label="Thermocouple C")
        self.ax_temp.plot(time_data, t2, label="Thermocouple D")
        self.ax_temp.plot(time_data, sp, label="Setpoint", linestyle="--")
        self.ax_temp.set_ylabel("Temperature (°C)")
        self.ax_temp.set_xlabel("Time (min)")
        self.ax_temp.legend(loc="upper left")
        #}}} 
        # ∆T Plots: {{{ 
        self.ax_delta.plot(time_data, dt, label="ΔT (TC_C - TC_D)", color="tab:green")
        self.ax_delta.plot(
            time_data, dt_set, label="ΔT (TC_C - SP)", color="tab:orange"
        )
        self.ax_delta.set_ylabel("ΔT (°C)")
        self.ax_delta.set_xlabel("Time (min)")
        self.ax_delta.legend(loc="upper left")
        #}}} 
        # PID Plots: {{{ 

        self.ax_kp.plot(time_data, kp, label="kP", color="tab:red")
        self.ax_kp.set_ylabel("Proportional Gain")
        self.ax_kp.set_xlabel("Time (min)")
        self.ax_kp.legend(loc="upper left")

        self.ax_ki.plot(time_data, ki, label="kI", color="tab:blue")
        self.ax_ki.set_ylabel("Integral Gain")
        self.ax_ki.set_xlabel("Time (min)")
        self.ax_ki.legend(loc="upper left")

        self.ax_kd.plot(time_data, kd, label="kD", color="tab:green")
        self.ax_kd.set_ylabel("Derivative Gain")
        self.ax_kd.set_xlabel("Time (min)")
        self.ax_kd.legend(loc="upper left")
        #}}}
    #}}}
    # close: {{{ 
    def close(self) -> None:
        plt.close(self.fig)
    #}}}
#}}}
