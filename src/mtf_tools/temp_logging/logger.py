# Authorship: {{{ 
""" 
Written by: Dario C. Lewczyk
Date: 02/06/2026
"""
#}}}
#  Imports: {{{ 
from __future__ import annotations

import csv
import time
from datetime import datetime
from pathlib import Path
from queue import Queue, Empty
from threading import Thread, Event
from typing import Callable, List, Any, Optional

from mtf_tools.temp_logging.furnace_data import FurnaceData
#}}}
# MTFLogger: {{{ 
class MTFLogger:
    """
    Background, crash-safe CSV logger with integrated sampling loop.

    - Creates a unique, timestamped file on construction.
    - Runs a background thread to sample data independently of GUI/Plotter.
    - Flushes in a background thread.
    - Guaranteed close via `close()` or context manager.
    """
    # __init__: {{{ 
    def __init__(
        self,
        sample_fn: Callable[[], None],
        interval_s: float = 1.0,
        base_filename: str = "experiment",
        dest: str | Path | None = None,
        flush_interval: float = 2.0,
        data: Optional[FurnaceData] = None, 
    ) -> None:
        self.dest = Path(dest) if dest is not None else Path.cwd()
        self.dest.mkdir(parents=True, exist_ok=True)
        self.data = data
        self.sample_fn = sample_fn
        self.interval_s = interval_s

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        fname = f"{base_filename}_{timestamp}.csv"
        self.filepath = self.dest / fname

        self.flush_interval = flush_interval 
        # Queue for rows: {{{ 
        self._queue: "Queue[List[Any]]" = Queue()
        self._stop_event = Event()
        #}}} 

        # Sampling thread state: {{{ 
        self._sample_thread: Thread | None = None
        self._sample_stop_event = Event()  
        #}}}

        # Open file + write header: {{{ 
        self._file = self.filepath.open("w", newline="")
        self._writer = csv.writer(self._file)
        self._writer.writerow([
            "Time_min",
            "TC_C_degC",
            "TC_D_degC",
            "Delta_C_D_degC",
            "Voltage_V",
            "Setpoint_degC",
            "Delta_C_SP_degC",
            "Delta_D_SP_degC",   
            "kP",
            "kI",
            "kD",
            "Timestamp",
        ])

        self._file.flush()
        #}}} 
        # Background threads: {{{ 
        self._thread = Thread(target=self._flusher, daemon=True)
        self._thread.start()

        self.start_sampling()
        #}}}

    #}}}
    # start_sampling: {{{ 
    def start_sampling(self) -> None:
        """Starts continuous background sampling loop."""
        self._sample_stop_event.clear()
        self._sample_thread = Thread(
            target=self._sampling_loop,
            daemon=True,
        )
        self._sample_thread.start()
    #}}} 
    # _sampling_loop: {{{ 
    def _sampling_loop(self) -> None:
        while not self._sample_stop_event.is_set():
            t0 = time.time()
            try:
                self.sample_fn()  # Calls _append_data(), appending to FurnaceData & queueing row
            except Exception as e:
                print(f"[MTFLogger] Sampling error: {e}")
            
            elapsed = time.time() - t0
            time.sleep(max(0.0, self.interval_s - elapsed))
    #}}}
    # stop_sampling: {{{  
    def stop_sampling(self) -> None:
        """Stops the sampling loop."""
        if self._sample_thread and self._sample_thread.is_alive():
            self._sample_stop_event.set()
            self._sample_thread.join(timeout=3.0)
            self._sample_thread = None
    #}}}

    # log_current_point:  {{{ 
    def log_current_point(self):
        if self.data is None:
            return
        last = self.data.last()
        if last is None:
            return
    
        row = [
            last["time"],
            last["temp_c"],
            last["temp_d"],
            last["delta_c_d"],
            last["voltage"],
            last["sp"],
            last["delta_c_sp"],
            last["delta_d_sp"],
            last["kp"],
            last["ki"],
            last["kd"],
            last["timestamp"],
        ]

        self._queue.put(row)

    #}}}
    # _flusher: {{{ 
    def _flusher(self) -> None:
        """Background thread: periodically flush queued rows to disk."""
        while not self._stop_event.is_set():
            try:
                time.sleep(self.flush_interval)
                self._flush_all()
            except Exception:
                pass
        self._flush_all()
    #}}}
    #  _flush_all: {{{ 
    def _flush_all(self) -> None:
        """Write all queued rows to disk."""
        wrote_any = False
        while True:
            try:
                row = self._queue.get_nowait()
            except Empty:
                break
            self._writer.writerow(row)
            wrote_any = True
        if wrote_any:
            self._file.flush()
    #}}}
    # flush: {{{ 
    def flush(self) -> None:
        """Public flush method if you want to force a flush."""
        self._flush_all()
    #}}}
    # close: {{{ 
    def close(self) -> None:
        """Stop thread, flush remaining rows, and close file."""
        self.stop_sampling()
        if self._stop_event.is_set():
            return
        self._stop_event.set()
        self._thread.join(timeout=5.0)
        self._flush_all()
        self._file.close()
    #}}}
    # __enter__: {{{ 
    def __enter__(self) -> "MTFLogger":
        return self
    #}}}
    #  __exit__: {{{ 
    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
    #}}}
    # __del__: {{{ 
    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass
    #}}}

#}}}
