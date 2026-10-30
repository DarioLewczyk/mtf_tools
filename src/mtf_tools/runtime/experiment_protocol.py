# Imports: {{{ 
import yaml
from dataclasses import dataclass, field, asdict
from typing import List, Tuple
import numpy as np
from pathlib import Path

from mtf_tools.control_modes.pid import PIDControlStrategy
from mtf_tools.control_modes.voltage import VoltageControlStrategy
from mtf_tools.control_modes.hybrid import HybridRampStrategy

#}}}
# NOTES ON USAGE: {{{ 
""" 
Dark Management: 
    Case 1: Only darks every x seconds during an experiment: 

        protocol.dark_window = 120
        protocol.darks_during_hold = True
        
    Case 2: One dark for whole experiment:
        protocol.initial_dark = True
        protocol.darks_during_ramp = False
        protocol.darks_during_hold = False
        protocol.dark_window = float("inf")

    Case 3:  Darks but not so often
        protocol.darks_during_ramp = True
        protocol.dark_window = 300  # refresh every 5 minutes

    Case 4: Darks only at stage boundaries
        self.dark.collect_dark(protocol.exposure_time)



"""
#}}}
# ExperimentProtocol: {{{
@dataclass
class ExperimentProtocol:

    # ============================
    # BASIC REQUIRED PARAMETERS {{{
    # ============================
    setpoints: List[float]
    ramp_rates: List[float]
    hold_times: List[float]
    sample_idx: int
    sample_xy_coords: Tuple[float, float]
    # }}}

    # ============================
    # GLOBAL PID CONFIG {{{
    # ============================
    # PID MODE:
    #   "polynomial"  → Use polynomial PID model (default)
    #   "blended"     → Use blended low/high‑regime PID model
    #   "piecewise"   → Use piecewise PID model (early/late fits)
    #   "manual"      → Do NOT auto‑update PID; user controls gains manually
    pid_mode: str = 'polynomial'
    pid_modes: List[str] | None = None

    # PID SOURCE:
    #   "normal"      → Standard PID CSV (full‑range tuning)
    #   "aggressive"  → More aggressive ramp‑optimized PID CSV
    pid_source: str = 'normal' 
    pid_sources: List[str] | None = None

    manual_pid_pct: float | None = 0.0
    manual_pid_pcts: List[float] | None = None
    # }}}

    # ============================
    # CONTROL MODE CONFIG {{{
    # ============================ 
    # CONTROL MODE:
    #   "pid"         → LS336 PID mode (closed‑loop)
    #   "voltage"     → Manual open‑loop voltage control
    #   "hybrid"      → Manual feedforward until handoff_temp, then PID
    control_mode: str = 'pid'
    control_modes: List[str] | None = None
    # }}}

    # ============================
    # HYBRID MODE CONFIG {{{
    # ============================
    # HYBRID PARAMETERS:
    #   virtual_ramp_rate: float or None
    #       Feedforward ramp rate (°C/min) used to select voltage profile
    #
    #   handoff_temp: float
    #       Temperature at which hybrid switches from manual voltage → PID
    #
    # Per‑stage overrides:
    #   virtual_ramp_rates: List[float] | None
    #   handoff_temps: List[float] | None

    virtual_ramp_rate: float | None = None
    handoff_temp: float = 350.0

    virtual_ramp_rates: List[float] | None = None
    handoff_temps: List[float] | None = None
    # }}}

    # ============================
    # VOLTAGE MODE CONFIG {{{
    # ============================
    manual_voltage_pct: float | None = None
    manual_voltage_pcts: List[float] | None = None
    # }}}

    # ============================
    # EXPERIMENT METADATA {{{
    # ============================
    experiment_name: str = "Experiment"
    exposure_time: int = 2
    delay_between_measurements: float = 0.5
    pid_update_rate: float = 1.0
    overshoot_limit: float = 50
    log_plt_interval: float = 3
    log_data_interval: float = 1
    log_plotting: bool = True
    # }}}

    # ============================
    # AUTO DETECTION CONFIG {{{
    # ============================
    use_auto_ramp_detection: bool = True
    use_auto_settle_detection: bool = True

    stall_min_progress: float = 0.2
    stall_far_band: float = 10.0
    stall_time: float = 300

    ramp_end_threshold: float = 0.1
    ramp_slope_window: int = 10
    ramp_slope_min: float = 0.03
    ramp_sp_threshold: float = 0.2

    settle_band: float = 1.0
    settle_time: float = 30.0
    settle_slope_window: int = 10
    settle_slope_max: float = 0.02
    # }}}

    # ============================
    # DARK MANAGEMENT {{{
    # ============================
    initial_dark: bool = True
    darks_during_ramp: bool = False
    darks_during_hold: bool = False
    interval_for_darks: int = 5
    dark_window: float = 300
    # }}}

    # ============================
    # VALIDATION {{{
    # ============================
    def validate(self):
        if not (len(self.setpoints) == len(self.ramp_rates) == len(self.hold_times)):
            raise ValueError("setpoints, ramp_rates, and hold_times must have equal length")
        if self.sample_idx is None or self.sample_xy_coords is None:
            raise ValueError("Must give a sample index and xy coords for your sample!")
    # }}}

    # ============================
    # I/O HELPERS {{{
    # ============================
    def save(self, path: str):
        if '.yaml' not in path:
            path = f'{path}.yaml'
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            yaml.safe_dump(asdict(self), f)

    @classmethod
    def load(cls, path: str):
        with open(path, "r") as f:
            data = yaml.safe_load(f)
        return cls(**data)
    # }}}

    # ============================
    # CONSTRUCTION HELPERS {{{
    # ============================
    @classmethod
    def segmented_ramp(
        cls,
        sample_idx: int,
        sample_xy_coords: Tuple[float, float],
        start: float,
        end: float,
        ramp_rate: float,
        hold_time: float,
        segment_size: float = 100,
        name: str = "Experiment",
        **kwargs
    ):
        """
        Build a segmented ramp from start → end with fixed segment size.
        """
        direction = 1 if end > start else -1
        setpoints = []
        current = start

        while True:
            if not setpoints:
                setpoints.append(current)
            else:
                next_sp = current + direction * segment_size
                if (direction == 1 and next_sp >= end) or (direction == -1 and next_sp <= end):
                    break
                setpoints.append(next_sp)
                current = next_sp

        setpoints.append(end)

        ramp_rates = [ramp_rate] * (len(setpoints) - 1)
        hold_times = [hold_time] * (len(setpoints) - 1)

        return cls(
            sample_idx=sample_idx,
            sample_xy_coords=sample_xy_coords,
            setpoints=setpoints,
            ramp_rates=ramp_rates,
            hold_times=hold_times,
            experiment_name=name,
            **kwargs
        )

    @classmethod
    def from_steps(
        cls,
        sample_idx: int,
        sample_xy_coords: Tuple[float, float],
        steps,
        name="Experiment",
        **kwargs
    ):
        """
        Build a protocol from a list of (SP, RR, HT) tuples.
        """
        setpoints = [s[0] for s in steps]
        ramp_rates = [s[1] for s in steps]
        hold_times = [s[2] for s in steps]

        return cls(
            sample_idx=sample_idx,
            sample_xy_coords=sample_xy_coords,
            setpoints=setpoints,
            ramp_rates=ramp_rates,
            hold_times=hold_times,
            experiment_name=name,
            **kwargs
        )

    @classmethod
    def from_segments(
        cls,
        sample_idx: int,
        sample_xy_coords: Tuple[float, float],
        segments: List[dict],
        name="Experiment"
    ):
        """
        Build a protocol from a list of dicts:
        [{"sp":..., "rr":..., "ht":...}, ...]
        """
        return cls(
            sample_idx=sample_idx,
            sample_xy_coords=sample_xy_coords,
            setpoints=[s["sp"] for s in segments],
            ramp_rates=[s["rr"] for s in segments],
            hold_times=[s["ht"] for s in segments],
            experiment_name=name,
        )
    # }}}

    # ============================
    # STRATEGY HELPERS {{{
    # ============================
    def make_strategy_for_stage(self, i):
        mode = (
            self.control_modes[i]
            if self.control_modes is not None
            else self.control_mode
        )
        print(f"[PROTO] Stage {i}: control_mode={mode}")

        if mode == "pid":
            pct = (
                self.manual_pid_pcts[i]
                if self.manual_pid_pcts is not None
                else self.manual_pid_pct
            )
            print(f"[PROTO]   manual_pid_pct={pct}")
            return PIDControlStrategy(manual_pct=pct)

        if mode == "voltage":
            pct = (
                self.manual_voltage_pcts[i]
                if self.manual_voltage_pcts is not None
                else self.manual_voltage_pct
            )
            print(f"[PROTO]   manual_voltage_pct={pct}")
            return VoltageControlStrategy(pct)

        if mode == "hybrid":
            rate = (
                self.virtual_ramp_rates[i]
                if self.virtual_ramp_rates is not None
                else self.virtual_ramp_rate
            )
            # If still None, fall back to actual furnace ramp ratei
            if rate is None:
                rate = self.ramp_rates[i]
                print(
                f"[PROTO] Hybrid stage {i}: virtual_ramp_rate is None → "
                f"falling back to ramp_rates[{i}] = {rate}"
                )

            handoff = (
                self.handoff_temps[i]
                if self.handoff_temps is not None
                else self.handoff_temp
            )

            return HybridRampStrategy(rate, handoff)

        raise ValueError(f"Unknown control mode: {mode}")

    def get_pid_mode_for_stage(self, i):
        return self.pid_modes[i] if self.pid_modes else self.pid_mode

    def get_pid_source_for_stage(self, i):
        return self.pid_sources[i] if self.pid_sources else self.pid_source
    # }}}

    # ============================
    # PRINTING HELPERS {{{
    # ============================ 
    def print_protocol(self):
        print("\n================= EXPERIMENT PROTOCOL =================")
        print(f" Total Stages: {len(self.setpoints)}")
        print("--------------------------------------------------------")
        self._print_global_defaults()
        self._print_stage_table()
        self._print_metadata()
        print("========================================================\n")

    def print_all_variables(self):
        print("\n================= PROTOCOL VARIABLE DUMP =================")
        for key, value in asdict(self).items():
            print(f"{key:25s} : {value}")
        print("==========================================================\n")


    # _print_global_defaults: {{{ 
    def _print_global_defaults(self):
        print(" Global Defaults:")
        print(f"   PID Mode:        {self.pid_mode}")
        print(f"   PID Source:      {self.pid_source}")
        print(f"   Control Mode:    {self.control_mode}")
        print(f"   Hybrid Rate:     {self.virtual_ramp_rate}")
        print(f"   Handoff Temp:    {self.handoff_temp}")
        print(f"   Manual Voltage:  {self.manual_voltage_pct}")
        print()

    #}}}

    #  _resolve_stage: {{{ 
    def _resolve_stage(self, i):
        return {
            "sp": self.setpoints[i],
            "rr": self.ramp_rates[i],
            "hold": self.hold_times[i],
            "control": self.control_modes[i] if self.control_modes else self.control_mode,
            "pid_mode": self.pid_modes[i] if self.pid_modes else self.pid_mode,
            "manual_pid_pct": self.manual_pid_pcts[i] if self.manual_pid_pcts else self.manual_pid_pct,
            "pid_source": self.pid_sources[i] if self.pid_sources else self.pid_source,
            "hybrid_rate": self.virtual_ramp_rates[i] if self.virtual_ramp_rates else self.virtual_ramp_rate,
            "handoff": self.handoff_temps[i] if self.handoff_temps else self.handoff_temp,
            "voltage": self.manual_voltage_pcts[i] if self.manual_voltage_pcts else self.manual_voltage_pct,
        }
    #}}}

    # _print_stage_table: {{{ 
    def _print_stage_table(self):
        n = len(self.setpoints)
        print(" Per-Stage Configuration:")
        print("   Stage |  SP (°C) | Rate | Hold | Control | PID Mode | PID Manual | PID Src | Hybrid | Handoff | Voltage")
        print("------------------------------------------------------------------------------------------------")
        for i in range(n):
            s = self._resolve_stage(i)
            print(
                f"   {i:5d} |"
                f" {s['sp']:8.1f} |"
                f" {s['rr']:4.1f} |"
                f" {s['hold']:4.1f} |"
                f" {s['control']:7s} |"
                f" {s['pid_mode']:8s} |"
                f" {s['manual_pid_pct']:.2f} |"
                f" {s['pid_source']:7s} |"
                f" {str(s['hybrid_rate']):6s} |"
                f" {str(s['handoff']):7s} |"
                f" {str(s['voltage']):7s}"
            )
            print()
    #}}}
        
    # _print_metadata: {{{ 
    def _print_metadata(self):
        print(" Metadata:")
        print(f"   Sample Index:     {self.sample_idx}")
        print(f"   Sample XY Coords: {self.sample_xy_coords}")
        print()
    #}}}
    # }}}
# }}}

