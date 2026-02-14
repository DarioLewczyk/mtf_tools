# Imports: {{{ 
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional
import time

from mtf_tools.dev.hardware import FurnaceEnv
from mtf_tools.shutter.shutter_controller import ShutterController
#}}}
# DarkCollector: {{{ 
@dataclass
class DarkCollector:
    env: FurnaceEnv
    dark_window: float = 300  # seconds

    def __post_init__(self):
        self.shutter = ShutterController(self.env)
        self.last_dark_uid: Optional[str] = None
        self.last_dark_time: Optional[float] = None
    # collect_dark: {{{ 
    def collect_dark(self, exposure_time: float, idx: int = 0):
        self.shutter.close()
        uid = self.env.scanner.run(idx, exposure_time, more_info={"dark": True})
        uid = uid[-1] if isinstance(uid, (tuple, list)) else uid
        self.shutter.open()

        self.last_dark_uid = uid
        self.last_dark_time = time.time()
        return uid
    #}}}
    # get_dark_uid: {{{ 
    def get_dark_uid(self, exposure_time: float):
        if (
            self.last_dark_uid is None
            or self.last_dark_time is None
            or (time.time() - self.last_dark_time) > self.dark_window
        ):
            return self.collect_dark(exposure_time)
        return self.last_dark_uid
    #}}}



#}}}
