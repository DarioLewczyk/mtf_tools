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
"""
#}}}
# Imports: {{{ 
from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol, Tuple, Any
#}}}
# Motor: {{{
class Motor(Protocol):
    name: str
    def read(self) -> Any: ...
    def move(self, v: float) -> Any: ...
#}}}
# GenericMotor: {{{
@dataclass
class GenericMotor:
    name: str
    def read(self):
        return f"[LOCAL] {self.name} at position"
    def move(self, v):
        print(f"[LOCAL] {self.name} moved to {v}")
        return v
#}}}
# Scanner: {{{
class Scanner(Protocol):
    def run(self, idx: int, exposure_time: float, more_info=None) -> Tuple[int, str]: ...
#}}}
# LocalScanner: {{{
class LocalScanner:
    def run(self, idx: int, exposure_time: float, more_info=None):
        print(f"[LOCAL] Running sample {idx} for {exposure_time}s")
        return 0, f"local-uid-{idx}"
    def abort(self):
        print("[LOCAL] abort() called – No active scan to abort")
#}}}
# BeamlineScanner: {{{
class BeamlineScanner:
    def __init__(self, xrun_func):
        self._xrun = xrun_func
    def run(self, idx: int, exposure_time: float, more_info=None):
        return self._xrun(idx, exposure_time, more_info=more_info)
    def abort(self):
        """ 
        Abort the active xrun scan if supported by underlying xrun
        """
        try:
            if hasattr(self._xrun, "abort"):
                print("[BeamlineScanner] Aborting active xrun scan...")
                self._xrun.abort()
            else:
                print("[BeamlineScanner] Underlying xrun has no abort()")
        except Exception as e:
            print(f'[BeamlineScanner] abort() failed: {e}')
#}}}
# FurnaceEnv: {{{
@dataclass
class FurnaceEnv:
    xstage: Motor
    ystage: Motor
    det_x: Motor
    det_y: Motor
    det_z: Motor
    scanner: Scanner
    ring_current: Any | None = None
    shutter: Any | None = None  # e.g. fs at beamline
#}}}
# make_local_env: {{{
def make_local_env() -> FurnaceEnv:
    x = GenericMotor("xstage")
    y = GenericMotor("ystage")
    return FurnaceEnv(
        xstage=x,
        ystage=y,
        det_x=GenericMotor("Det_1_X"),
        det_y=GenericMotor("Det_1_Y"),
        det_z=GenericMotor("Det_1_Z"),
        scanner=LocalScanner(),
        ring_current=None,
        shutter=None,
    )
#}}}
