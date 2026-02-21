from dataclasses import dataclass
import threading
from mtf_tools.temp_controller.controller import LS336Controller
from mtf_tools.shutter.shutter_controller import ShutterController

@dataclass
class EndOfRun:
    ctrl:LS336Controller
    shutter:ShutterController

    def cleanup(self):
        print("[MTF] Running end-of-run cleanup...")
    
        try:
            print('[MTF] Stopping PID Updates')
            self.ctrl.stop_adaptive_pid()
        except Exception:
            pass
        #Only stop logging if on the main thread
        if threading.current_thread() is threading.main_thread():
            try:
                print('[MTF] Stopping Temperature Logging')
                self.ctrl.stop_logging()
            except Exception:
                pass
        else:
            print('[MTF] Logging will be stopped by main thread later.')

        try:
            print('[MTF] Closing fast shutter')
            self.shutter.close()
        except Exception:
            pass

        try:
            print('[MTF] Ramping furnace to 0')
            self.ctrl.ramp_furnace(
                setpoint = 0, 
                ramp_rate = 1000, 
                start_adaptive_pid=False,
                mark_as_ramp = False,
            )
        except Exception:
            pass

        try:
            print('[MTF] Setting Out to 0.00%')
            self.ctrl.manual_out = 0
        except Exception:
            pass

        print("[MTF] Cleanup complete.")

