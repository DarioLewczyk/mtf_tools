# Imports: {{{ 
from __future__ import annotations
from dataclasses import dataclass
from typing import Sequence, Optional, Callable, Tuple

from mtf_tools.dev.hardware import FurnaceEnv
#}}}
# MultiSampleCollector: {{{ 
@dataclass
class MultiSampleCollector:
    """
    Handles multi-sample collection in a clean, modular way.

    - Moves XY motors for each sample
    - Calls the controller's singlesamplecollect() for each sample
    - Supports optional per-sample XY coords and exposure times
    - Supports optional dark collection per sample
    """

    env: FurnaceEnv
    single_sample_fn: Callable  # reference to controller.singlesamplecollect

    def collect_samples(
        self,
        t0: float,
        sample_indices: Sequence[int],
        exposure_time: float,
        sample_xycoords: Sequence[Tuple[float, float]],
        *,
        dark_fn: Optional[Callable] = None,
        dark_interval: int = 0,
    ):
        """
        Collect scans for multiple samples.

        Parameters
        ----------
        t0 : float
            Experiment start time.
        sample_indices : list[int]
            List of sample indices to collect.
        exposure_time : float
            Exposure time for each scan.
        sample_xycoords : list[(x, y)]
            XY coordinates for each sample.
        dark_fn : callable, optional
            Function to call to collect a dark frame.
        dark_interval : int
            Collect a dark every N samples (0 = never).
        """

        if len(sample_indices) != len(sample_xycoords):
            raise ValueError("sample_indices and sample_xycoords must have same length")

        for i, (idx, coords) in enumerate(zip(sample_indices, sample_xycoords)):
            # Optional periodic darks
            if dark_fn is not None and dark_interval > 0:
                if i % dark_interval == 0:
                    dark_fn(exposure_time)

            # Collect the sample
            self.single_sample_fn(
                t0=t0,
                sample_index=idx,
                exposure_time=exposure_time,
                sample_xycoords=coords,
            )

#}}}
