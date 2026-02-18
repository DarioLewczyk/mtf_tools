# Imports: {{{ 
import threading
import time

#}}}
# ExternalPIDController: {{{ 
class ExternalPIDController:
    def __init__(
        self,
        ctrl: LS336Controller,
        dt: float = 1.0,
        kp: float = 1.0,
        ki: float = 0.0,
        kd: float = 0.0,
        vmin_pct: float = 0.0,
        vmax_pct: float = 30.0,
        use_pid_model: bool = True,
        handoff_temp:float | None = None # temp at which automatically turns off  updates
    ) -> None:
        """
        ctrl        = LS336Controller instance
        dt          = update period in seconds
        kp,ki,kd    = base PID gains (used if use_pid_model=False)
        vmin_pct    = min manual_out (%)
        vmax_pct    = max manual_out (%) to avoid overshoot
        use_pid_model = if True, pull gains from ctrl.pid_model vs T
        handoff_temp = This is the temperature at which LS336 auto takes over
        """
        self.ctrl = ctrl
        self.dt = dt
        self.base_kp = kp
        self.base_ki = ki
        self.base_kd = kd
        self.vmin_pct = vmin_pct
        self.vmax_pct = vmax_pct
        self.use_pid_model = use_pid_model

        # Internal setpoint (°C)
        self.sp = None

        # Ramp state
        self.handoff_temp = handoff_temp
        self._ramp_active = False
        self._sp_start = None
        self._sp_target = None
        self._ramp_rate_c_per_min = None
        self._ramp_t0 = None

        # PID state
        self.integral = 0.0
        self.last_meas = None

        # Threading
        self._thread = None
        self._stop = threading.Event()

    # --- Public API -------------------------------------------------
    # start_hold: {{{ 
    def start_hold(self, setpoint_c: float) -> None:
        """
        Start external PID at a fixed setpoint (no ramp).
        """
        self.sp = setpoint_c
        self._ramp_active = False
        self.integral = 0.0
        self.last_meas = None
        self._start_thread()
    #}}}
    # start_ramp: {{{ 
    def start_ramp(
        self,
        start_c: float,
        target_c: float,
        ramp_rate_c_per_min: float,
    ) -> None:
        """
        Start external PID with an internal ramp from start_c → target_c
        at ramp_rate_c_per_min.
        """
        self._sp_start = start_c
        self._sp_target = target_c
        self._ramp_rate_c_per_min = abs(ramp_rate_c_per_min)
        self._ramp_t0 = time.time()
        self._ramp_active = True

        # Initialize setpoint at start
        self.sp = start_c
        self.integral = 0.0
        self.last_meas = None
        self._start_thread()
    #}}}
    # stop_and_handoff: {{{ 
    def stop_and_handoff(self) -> None:
        """
        Stop external PID and hand control back to LS336 PID.
        """
        print("[ExternalPID] Stopping external PID...")
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

        # Freeze output (manual_out stays where it is)
        current_pct = self.ctrl.manual_out
        print(f"[ExternalPID] Final manual_out: {current_pct:.2f} %")

        # Handoff:
        # 1) Switch to PID mode
        self.ctrl.output3_mode = 1
        # 2) Set LS336 setpoint to current temperature (bumpless)
        T_now = self.ctrl.temperature_c_degc
        self.ctrl.setpoint = T_now
        print(f"[ExternalPID] Handoff at T = {T_now:.2f} °C")
    #}}}

    # --- Internal helpers -------------------------------------------
    # start_thread: {{{ 
    def _start_thread(self) -> None:
        self._stop.clear()
        # Put LS336 into manual mode
        self.ctrl.output3_mode = 3
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        print(
            "[ExternalPID] External PID loop started (manual mode)."
        )
    #}}}
    # _update_internal_setpoint: {{{ 
    def _update_internal_setpoint(self) -> None:
        """
        If ramping, update self.sp based on elapsed time and ramp rate.
        """
        if not self._ramp_active:
            return

        elapsed_min = (time.time() - self._ramp_t0) / 60.0
        direction = 1.0 if self._sp_target >= self._sp_start else -1.0
        delta = direction * self._ramp_rate_c_per_min * elapsed_min
        new_sp = self._sp_start + delta

        # Clamp to target and stop ramp when reached
        if direction > 0:
            if new_sp >= self._sp_target:
                new_sp = self._sp_target
                self._ramp_active = False
        else:
            if new_sp <= self._sp_target:
                new_sp = self._sp_target
                self._ramp_active = False

        self.sp = new_sp
    #}}}
    # _get_pid_gains: {{{ 
    def _get_pid_gains(self, T: float):
        """
        Either use PIDModel vs temperature or fixed gains.
        """
        if self.use_pid_model and hasattr(self.ctrl, "pid_model"):
            kp, ki, kd = self.ctrl.pid_model.get_pid(T)
        else:
            kp, ki, kd = self.base_kp, self.base_ki, self.base_kd
        return kp, ki, kd
    #}}}
    # _auto_handoff: {{{ 
    def _auto_handoff(self):
        print(f"[ExternalPID] Auto-handoff triggered at {self.ctrl.temperature_c_degc:.2f} °C")
    
        # 1. Stop external PID loop
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)
    
        # 2. Freeze output
        current_pct = self.ctrl.manual_out
        print(f"[ExternalPID] Freezing manual_out at {current_pct:.2f}%")
    
        # 3. Switch LS336 to PID mode
        self.ctrl.output3_mode = 1
    
        # 4. Set LS336 setpoint to current temperature (bumpless)
        T_now = self.ctrl.temperature_c_degc
        self.ctrl.setpoint = T_now
    
        # 5. Set a fast ramp rate so LS336 "locks on" immediately
        self.ctrl.ramp_rate = 1000
    
        # 6. Now issue the real ramp to the final target
        self.ctrl.ramp_furnace(
            setpoint=self.sp,
            ramp_rate=self._ramp_rate_c_per_min,
            start_adaptive_pid=True,
            mark_as_ramp=True,
        )
    
        print(
        "[ExternalPID] Handoff complete. LS336 PID now in control."
        )

    #}}}
    # _loop: {{{ 
    def _loop(self) -> None:
        while not self._stop.is_set():
            # Update internal setpoint if ramping
            self._update_internal_setpoint()

            T = self.ctrl.temperature_c_degc
            # Automatic handoff condition: 
            if (self.handoff_temp is not None 
                and T >= self.handoff_temp
            ):
                self._auto_handoff()
                return

            if self.sp is None:
                # If no setpoint yet, just idle
                time.sleep(self.dt)
                continue

            error = self.sp - T

            # Gain scheduling
            kp, ki, kd = self._get_pid_gains(T)

            # Derivative on measurement
            if self.last_meas is None:
                dT = 0.0
            else:
                dT = (T - self.last_meas) / self.dt
            self.last_meas = T

            # PID
            P = kp * error
            self.integral += error * self.dt
            I = ki * self.integral
            D = -kd * dT

            u_pct = P + I + D

            # Clamp manual_out percentage
            u_pct = max(self.vmin_pct, min(self.vmax_pct, u_pct))

            # Write to LS336 manual output (%)
            self.ctrl.manual_out = u_pct

            time.sleep(self.dt)
    #}}}

#}}}
