# Imports: {{{ 
from __future__ import annotations
from dataclasses import dataclass
from mtf_tools.dev.hardware import FurnaceEnv
#}}}
# ShutterController: {{{ 
@dataclass
class ShutterController:
    env: FurnaceEnv

    def open(self):
        if self.env.shutter is not None:
            try:
                self.env.shutter.set("Open")
                print('Smell the photons!')
            except Exception as exc:
                print(f"[WARN] Failed to open shutter: {exc}")

    def close(self):
        if self.env.shutter is not None:
            try:
                self.env.shutter.set("Close")
                print('No more photons')
            except Exception as exc:
                print(f"[WARN] Failed to close shutter: {exc}")

#}}}
