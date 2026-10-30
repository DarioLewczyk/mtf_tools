#= Authorship: {{{
"""
Written by: Dario C. Lewczyk
Date: 02/06/2026
"""
#}}}
# Imports: {{{
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.widgets import CheckButtons, TextBox
from typing import Sequence
import math

from mtf_tools.temp_logging.furnace_data import FurnaceData
#}}}
# MTFPlotter: {{{
class MTFPlotter:
    """
    Handles plotting of furnace data.

    Expects time-series arrays; does not know about EPICS or logging.
    """

    # Helpers: {{{
    # _raise_widget_axes {{{
    def _raise_widget_axes(self):
        for ax in self._widget_axes:
            ax.set_zorder(50)
    #}}}

    # _add_checkbox {{{
    def _add_checkbox(self, pos, label, initial, callback):
        ax = self.fig.add_axes(pos)
        ax.set_zorder(20)
        ax.set_navigate(False)
        ax.set_facecolor("none")

        cb = CheckButtons(ax, [label], [initial])

        def _wrapped(_lbl, cb = callback): 
            cb()

        cb.on_clicked(_wrapped)

        self._widget_axes.append(ax)
        return cb
    #}}}

    # _add_textbox {{{
    def _add_textbox(self, pos, label, callback):
        ax = self.fig.add_axes(pos)
        ax.set_zorder(20)
        ax.set_navigate(False)
        ax.set_facecolor("none")

        tb = TextBox(ax, label, initial="")
        tb.on_submit(callback)

        self._widget_axes.append(ax)
        return tb
    #}}}

    # _setup_pid_axes {{{
    def _setup_pid_axes(self):
        self.ax_pid_i = self.ax_pid.twinx()
        self.ax_pid_d = self.ax_pid.twinx()

        self.ax_pid_d.spines['right'].set_position(('axes', 1.18))

        self.ax_pid.tick_params(axis='y', colors='tab:red')
        self.ax_pid_i.tick_params(axis='y', colors='tab:blue')
        self.ax_pid_d.tick_params(axis='y', colors='tab:green')

        self.ax_pid_i.spines['right'].set_color('tab:blue')
        self.ax_pid_d.spines['right'].set_color('tab:green')

        self.ax_pid.patch.set_visible(False)
        self.ax_pid_i.patch.set_visible(False)
        self.ax_pid_d.patch.set_visible(False)

        self.ax_pid.set_clip_on(False)
        self.ax_pid_i.set_clip_on(False)
        self.ax_pid_d.set_clip_on(False)


        self.ax_pid.set_zorder(5)
        self.ax_pid_i.set_zorder(4)
        self.ax_pid_d.set_zorder(3)
    #}}}

    #= Axis limit helpers: {{{
    # _safe_set_ylim {{{
    def _safe_set_ylim(self, ax, ymin=None, ymax=None):
        try:
            lo, hi = ax.get_ylim()
            if ymin is not None:
                lo = float(ymin)
            if ymax is not None:
                hi = float(ymax)
            ax.set_ylim(lo, hi)
            self.fig.canvas.draw_idle()
        except:
            pass
    #}}}

    # _safe_set_xlim {{{
    def _safe_set_xlim(self, ax, xmin=None, xmax=None):
        try:
            lo, hi = ax.get_xlim()
            if xmin is not None:
                lo = float(xmin)
            if xmax is not None:
                hi = float(xmax)
            ax.set_xlim(lo, hi)
            self.fig.canvas.draw_idle()
        except:
            pass
    #}}}

    # _freeze_x: {{{ 
    def _freeze_x_axis(self, ax):
        xmin, xmax = ax.get_xlim()
        ax.set_xlim(xmin, xmax)
    #}}}
    #}}}

    # _toggle_pause {{{
    def _toggle_pause(self, key):
        self.pause_flags[key] = not self.pause_flags[key]
    #}}}

    # _update_readback: {{{ 
    def _update_readback(
        self,
        elapsed_min,
        timestamp,
        tc, td,
        dt_c_sp, dt_d_sp,
        p, i, d,
        pct_out, voltage,
        slope_c, slope_d,
    ):
        

        total_seconds = int(elapsed_min * 60)
        h = total_seconds // 3600
        m = (total_seconds % 3600) // 60
        s = total_seconds % 60
        elapsed_str = f"{h:02d}:{m:02d}:{s:02d}"

        text = (
            "────────────────────────────\n"
            f"Start: {self.start_datetime_str}\n"
            f"Current Time:\n"
            f"    {timestamp}\n"
            f"Elapsed:\n"
            f"    {elapsed_str} (h:m:s)\n" 
            "────────────────────────────\n"
            f"TC:        {tc:7.3f} °C\n"
            f"TD:        {td:7.3f} °C\n"
            f"dT/dt (C): {slope_c:7.3f} °C/min\n"
            f"dT/dt (D): {slope_d:7.3f} °C/min\n"

            f"ΔT(C-SP):  {dt_c_sp:7.3f} °C\n"
            f"ΔT(D-SP):  {dt_d_sp:7.3f} °C\n"
            "\n"
            f"P:         {p:7.1f}\n"
            f"I:         {i:7.1f}\n"
            f"D:         {d:7.1f}\n"
            "\n"
            f"% Out:     {pct_out:7.2f} %\n"
            f"Voltage:   {voltage:7.2f} V\n"
        )
        self.readback_text.set_text(text)
    #}}}

    #  _compute_slope: {{{ 
    def _compute_slope(self, t, y, window_s=30):
        """
        Compute dT/dt over the last `window_s` seconds.
        Returns slope in °C/min.
        """
        import numpy as np
    
        # Convert to numpy arrays (fixes the TypeError)
        t = np.asarray(t, dtype=float)
        y = np.asarray(y, dtype=float)
    
        if len(t) < 2:
            return 0.0
    
        # Convert window to minutes because your time axis is in minutes
        window_min = window_s / 60.0
        t_end = t[-1]
        t_start = t_end - window_min
    
        # Find indices inside the window
        mask = np.where(t >= t_start)[0]
        if len(mask) < 2:
            return 0.0
    
        t_win = t[mask]
        y_win = y[mask]
    
        # Linear regression slope (°C/min)
        slope, _ = np.polyfit(t_win, y_win, 1)
    
        return slope

    #}}}

    #}}}
    # __init__ {{{
    def __init__(self, data:FurnaceData = None, title: str | None = None) -> None:
        self.data = data
        # Store the start of the run using the exact day, H, M, S so it is clear when it was started
        self.start_datetime_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        # Figure {{{
        self.fig, self.axes = plt.subplots(
            4, 1, figsize=(10, 10), sharex=True
        )
        #}}}
        # Axes {{{
        self.ax_temp = self.axes[0]
        self.ax_delta = self.axes[1]
        self.ax_voltage = self.axes[2]
        self.ax_pid = self.axes[3]
        self._setup_pid_axes()
        #}}} 
        
        self._widget_axes = []
        self.freeze_x = False
       
        # Line handles {{{
        self.temp_line_c = None
        self.temp_line_d = None
        self.temp_line_sp = None

        self.dt_line_cd = None
        self.dt_line_csp = None

        self.voltage_line = None
        #}}}
        # Title {{{
        if title:
            self.fig.suptitle(title, fontsize=12)
        #}}}
        # Layout {{{
        plt.subplots_adjust(
            left=0.22,
            right=0.78,
            top=0.93,
            bottom=0.06,
            hspace=0.35
        )
        #}}}
        # Interactive mode {{{
        plt.ion()
        plt.show(block=False)
        #}}}
        # Animation handle {{{
        self._ani = None
        #}}}
        # Pause flags {{{
        self.pause_flags = {
            "temp": False,
            "delta": False,
            "voltage": False,
            "pid": False,
        }
        #}}}
        # Pause checkboxes {{{
        ax_pause = self.fig.add_axes([0.02, 0.35, 0.12, 0.20])
        self.pause_buttons = CheckButtons(
            ax_pause,
            ["Pause T", "Pause ΔT", "Pause V", "Pause PID"],
            [False, False, False, False]
        )
     
        def _toggle_pause(label):
            mapping = {
                "Pause T": "temp",
                "Pause ΔT": "delta",
                "Pause V": "voltage",
                "Pause PID": "pid",
            }
            key = mapping[label]
            self.pause_flags[key] = not self.pause_flags[key]
     
        self.pause_buttons.on_clicked(_toggle_pause)
        self._widget_axes.append(ax_pause)

        #}}}
        # UNPAUSE ALL: {{{ 
        # Unpause All checkbox
        ax_unpause = self.fig.add_axes([0.02, 0.22, 0.12, 0.05])
        self.unpause_all = CheckButtons(
            ax_unpause, ["Unpause All"], [False]
        )
        self._widget_axes.append(ax_unpause)
     
        def _unpause_all(_label):
            # Reset all pause flags
            for k in self.pause_flags:
                self.pause_flags[k] = False
     
            # Reset x-freeze
            self.freeze_x = False
     
            # Reset the pause checkbox visuals
            for i in range(len(self.pause_buttons.labels)):
                # Only toggle if currently active
                if self.pause_buttons.get_status()[i]:
                    self.pause_buttons.set_active(i)
     
            # Reset the unpause checkbox itself
            if self.unpause_all.get_status()[0]:
                self.unpause_all.set_active(0)
     
        self.unpause_all.on_clicked(_unpause_all)

        #}}}
        # Visibility toggles {{{
        self.show_temp_c = True
        self.show_temp_d = True

        self.show_dt_cd = True
        self.show_dt_csp = True
        self.show_dt_dsp = True

        #  Normal Temp Plot Visibility Toggles: {{{ 
        ax_temp_vis = self.fig.add_axes([0.82, 0.88, 0.12, 0.10])
        self.temp_vis = CheckButtons(
            ax_temp_vis,
            ["Show C", "Show D"],
            [True, True]
        )
     
        def _toggle_temp(label):
            if label == "Show C":
                self.show_temp_c = not self.show_temp_c
            elif label == "Show D":
                self.show_temp_d = not self.show_temp_d
     
        self.temp_vis.on_clicked(_toggle_temp)
        self._widget_axes.append(ax_temp_vis)
        #}}}
        # ∆T Plot Visibility Toggles: {{{ 
        ax_dt_vis = self.fig.add_axes([0.82, 0.64, 0.12, 0.10])
        self.dt_vis = CheckButtons(
            ax_dt_vis,
            ["ΔT(C-D)", "ΔT(C-SP)", "ΔT(D-SP)"],
            [True, True, True],
        )
        def _toggle_dt(label):
            if label == "ΔT(C-D)":
                self.show_dt_cd = not self.show_dt_cd
            elif label == "ΔT(C-SP)":
                self.show_dt_csp = not self.show_dt_csp
            elif label == "ΔT(D-SP)":
                self.show_dt_dsp = not self.show_dt_dsp
 
     
        self.dt_vis.on_clicked(_toggle_dt)
        self._widget_axes.append(ax_dt_vis)
        #}}}



        #}}}
        # Text boxes {{{
        tbw, tbh = 0.08, 0.03
        x0 = 0.07

        # x Axis: {{{ 

        self.temp_xmin_box = self._add_textbox(
            [x0, 0.18, tbw, tbh], "xmin",
            #lambda txt: self._safe_set_xlim(self.ax_temp, xmin=txt)
            lambda txt: (
                self._safe_set_xlim(
                    self.ax_temp, xmin=txt), 
                setattr(self, "freeze_x", True)
            )

        )
        self.temp_xmax_box = self._add_textbox(
            [x0, 0.13, tbw, tbh], "xmax",
            #lambda txt: self._safe_set_xlim(self.ax_temp, xmax=txt)
            lambda txt: (
                self._safe_set_xlim(
                    self.ax_temp, xmax=txt), 
                setattr(self, "freeze_x", True)
            )

        )
        #}}}

        # Temperature {{{
        self.temp_ymin_box = self._add_textbox(
            [x0, 0.78, tbw, tbh], "T ymin",
            lambda txt: self._safe_set_ylim(self.ax_temp, ymin=txt)
        )
        self.temp_ymax_box = self._add_textbox(
            [x0, 0.83, tbw, tbh], "T ymax",
            lambda txt: self._safe_set_ylim(self.ax_temp, ymax=txt)
        )

        #}}}

        # ΔT {{{
        self.dt_ymin_box = self._add_textbox(
            [x0, 0.58, tbw, tbh], "ΔT ymin",
            lambda txt: self._safe_set_ylim(self.ax_delta, ymin=txt)
        )
        self.dt_ymax_box = self._add_textbox(
            [x0, 0.63, tbw, tbh], "ΔT ymax",
            lambda txt: self._safe_set_ylim(self.ax_delta, ymax=txt)
        )
        #}}}
        #}}}
        # Readback Panel (right side): {{{ 
        self.ax_readback = self.fig.add_axes([0.79, 0.20, 0.18, 0.40])
        self.ax_readback.set_xticks([])
        self.ax_readback.set_yticks([])
        self.ax_readback.set_frame_on(False)

        self.readback_text = self.ax_readback.text(
            0.0, 1.0, "", va="top", ha="left",
            fontsize=10, family="monospace"
        )
        self._widget_axes.append(self.ax_readback)
        #}}}
    #}}}
    # start_animation {{{
    def start_animation(
        self,  
        interval_s:float = 1
    ) -> None:

        interval_ms = interval_s * 1000
        self._ani = animation.FuncAnimation(
            self.fig,
            func=lambda frame: self.update(), # This renders existing data 
            interval=interval_ms,
            cache_frame_data=False,
        )
    #}}}
    # update {{{
    def update(self) -> None: 
        d = self.data
        last = d.last()
        
        n = len(d.timestamp)
        if not (len(d.time) == len(d.temp_c) == len(d.temp_d) == len(d.sp) == n):
            return  # skip this frame until arrays catch up

    
        # If no data yet, skip readback and plotting
        if last is None:
            return
        
        # Updating to use timestamp instead of time from start
        times = [datetime.strptime(ts, "%Y-%m-%d %H:%M:%S") for ts in d.timestamp]
        t_min = d.time
        temp_c = d.temp_c
        temp_d = d.temp_d

        # Compute dT/dt for last 30 seconds
        slope_c = self._compute_slope(t_min, temp_c, window_s=30)
        slope_d = self._compute_slope(t_min, temp_d, window_s=30)
        


        sp = d.sp
    
        delta_c_d  = d.delta_c_d
        delta_c_sp = d.delta_c_sp
        delta_d_sp = d.delta_d_sp
    
        voltage = d.voltage
        kp = d.kp
        ki = d.ki
        kd = d.kd

        # Temperature {{{
        # ACTIVE CASE {{{
        if not self.pause_flags["temp"]:
            self.ax_temp.cla()
            if self.freeze_x:
                self._freeze_x_axis(self.ax_temp)

            if self.show_temp_c:
                self.temp_line_c, = self.ax_temp.plot(
                    t_min, temp_c, label="TC C"
                )
            else:
                self.temp_line_c = None

            if self.show_temp_d:
                self.temp_line_d, = self.ax_temp.plot(
                    t_min, temp_d, label="TC D"
                )
            else:
                self.temp_line_d = None

            self.temp_line_sp, = self.ax_temp.plot(
                t_min, sp, label="Setpoint", linestyle="--"
            )

            self.ax_temp.set_ylabel("Temperature (°C)")
            self.ax_temp.legend(loc="upper left")
        #}}}

        # PAUSE CASE {{{
        else:
            if self.show_temp_c and self.temp_line_c:
                self.temp_line_c.set_data(t_min,temp_c)
            if self.show_temp_d and self.temp_line_d:
                self.temp_line_d.set_data(t_min,temp_d)
            self.temp_line_sp.set_data(t_min, sp)
        #}}}
        #}}}
        # ΔT {{{
        # ACTIVE CASE {{{
        if not self.pause_flags["delta"]:
            self.ax_delta.cla()
            if self.freeze_x:
                self._freeze_x_axis(self.ax_delta)
            self.ax_delta.axhline(0.0, color="black", linestyle=":", linewidth=1)
            # ∆T (C to D): {{{ 
            if self.show_dt_cd:
                self.dt_line_cd, = self.ax_delta.plot(
                    t_min, delta_c_d, label="ΔT (C-D)"
                )
            else:
                self.dt_line_cd = None
            #}}}
            # ∆T (C to SP): {{{ 
            if self.show_dt_csp:
                self.dt_line_csp, = self.ax_delta.plot(
                    t_min, delta_c_sp, label="ΔT (C-SP)"
                )
            else:
                self.dt_line_csp = None
            #}}}
            # ∆T (D to SP): {{{ 
            if self.show_dt_dsp:
                self.dt_line_dsp, = self.ax_delta.plot(
                    t_min, delta_d_sp, label="ΔT (D-SP)"
                )
            else:
                self.dt_line_dsp = None

            #}}}
            self.ax_delta.set_ylabel("ΔT (°C)")
            self.ax_delta.legend(loc="upper left")
        #}}}

        # PAUSE CASE {{{
        else:
            if self.show_dt_cd and self.dt_line_cd:
                self.dt_line_cd.set_data(t_min, delta_c_d)
            if self.show_dt_csp and self.dt_line_csp:
                self.dt_line_csp.set_data(t_min, delta_c_sp)
            if self.show_dt_dsp and self.dt_line_dsp:
                self.dt_line_dsp.set_data(t_min, delta_d_sp)

        #}}}
        #}}}
        # Voltage {{{
        # ACTIVE CASE {{{
        if not self.pause_flags["voltage"]:
            self.ax_voltage.cla()
            if self.freeze_x:
                self._freeze_x_axis(self.ax_voltage)

            self.voltage_line, = self.ax_voltage.plot(
                t_min, voltage, label="Voltage", color="tab:purple"
            )

            self.ax_voltage.set_ylabel("Voltage (V)")
            self.ax_voltage.legend(loc="upper left")
        #}}}

        # PAUSE CASE {{{
        else:
            self.voltage_line.set_data(t_min, voltage)
        #}}}
        #}}}
        # PID {{{
        # ACTIVE CASE {{{
        if not self.pause_flags["pid"]:
            self.ax_pid.cla()
            if self.freeze_x:
                self._freeze_x_axis(self.ax_pid)

            self.pid_line_p, = self.ax_pid.plot(
                t_min, kp, color="tab:red"
            )
            self.pid_line_i, = self.ax_pid_i.plot(
                t_min, ki, color="tab:blue"
            )
            self.pid_line_d, = self.ax_pid_d.plot(
                t_min, kd, color="tab:green"
            )

            self.ax_pid.set_ylabel("kP", color="tab:red")
            self.ax_pid_i.set_ylabel("kI", color="tab:blue")
            self.ax_pid_d.set_ylabel("kD", color="tab:green")
            self.ax_pid.set_xlabel("Time (min)")
            #self.ax_pid.set_xlabel("Time (hh:mm:ss)")

            self.ax_pid.tick_params(axis='y', colors='tab:red')
            self.ax_pid_i.tick_params(axis='y', colors='tab:blue')
            self.ax_pid_d.tick_params(axis='y', colors='tab:green')

            self.ax_pid_i.spines['right'].set_color('tab:blue')
            self.ax_pid_d.spines['right'].set_color('tab:green')

            self.ax_pid.patch.set_visible(False)
            self.ax_pid_i.patch.set_visible(False)
            self.ax_pid_d.patch.set_visible(False)

            self.ax_pid_d.spines['right'].set_position(('axes', 1.22))

            self.ax_pid.set_zorder(10)
            self.ax_pid_i.set_zorder(9)
            self.ax_pid_d.set_zorder(8)
        #}}}

        # PAUSE CASE {{{
        else:
            self.pid_line_p.set_data(t_min, kp)
            self.pid_line_i.set_data(t_min, ki)
            self.pid_line_d.set_data(t_min, kd)
        #}}}
        #}}}
        # Update Readback Panel: {{{  
        if last is not None: 
            self._update_readback(
                last["time"],
                last["timestamp"],
                last["temp_c"],
                last["temp_d"],
                last["delta_c_sp"],
                last["delta_d_sp"],
                last["kp"],
                last["ki"],
                last["kd"],
                last["pct_v"],
                last["voltage"],
                slope_c,
                slope_d,
            )
            

        #}}}
        # Raise widgets {{{
        self._raise_widget_axes()
        #}}}

        self.fig.canvas.draw_idle()
    #}}}
    # close {{{
    def close(self) -> None:
        plt.close(self.fig)
    #}}}
    # save: {{{ 
    def save(self, filepath: str) -> None:
        try:
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
            # Insert timestamp before extension
            path = Path(filepath)
            new_name = f"{path.stem}_{timestamp}{path.suffix}"
            final_path = path.with_name(new_name)
    
            self.fig.savefig(final_path, dpi=150, bbox_inches="tight")
            print(f"Saved plot to: {final_path}")
        except Exception as e:
            print(f"[Plotter] Failed to save plot: {e}")
    #}}}
#}}}

