# Imports: {{{ 
from dataclasses import dataclass, field
from typing import List
#}}}
# FurnaceData: {{{ 
@dataclass
class FurnaceData:
    """ Basic dataclass to handle the logging data """
    time: List[float] = field(default_factory=list)

    temp_c: List[float] = field(default_factory=list)
    temp_d: List[float] = field(default_factory=list)
    sp: List[float] = field(default_factory=list)

    delta_c_d: List[float] = field(default_factory=list)
    delta_c_sp: List[float] = field(default_factory=list)
    delta_d_sp: List[float] = field(default_factory=list)

    pct_v: List[float] = field(default_factory=list)
    voltage: List[float] = field(default_factory=list)

    kp: List[float] = field(default_factory=list)
    ki: List[float] = field(default_factory=list)
    kd: List[float] = field(default_factory=list)

    timestamp: List[str] = field(default_factory=list)
    # _r: Rounding Helper: {{{ 
    @staticmethod
    def _r(x, n):
        return round(x, n) if x is not None else None
    #}}}
    # append: {{{ 
    def append(
        self,
        time, temp_c, temp_d, sp,
        delta_c_d, delta_c_sp, delta_d_sp,
        pct_v, voltage, kp, ki, kd, timestamp
    ):
        """Append a fully rounded row of data."""

        self.time.append(self._r(time, 3))

        self.temp_c.append(self._r(temp_c, 3))
        self.temp_d.append(self._r(temp_d, 3))
        self.sp.append(self._r(sp, 3))

        self.delta_c_d.append(self._r(delta_c_d, 3))
        self.delta_c_sp.append(self._r(delta_c_sp, 3))
        self.delta_d_sp.append(self._r(delta_d_sp, 3))

        self.pct_v.append(self._r(pct_v,2))
        self.voltage.append(self._r(voltage, 2))

        self.kp.append(self._r(kp, 1))
        self.ki.append(self._r(ki, 1))
        self.kd.append(self._r(kd, 1))

        self.timestamp.append(timestamp)
    #}}}
    # last: {{{ 
    def last(self):
        """ 
        Returns the most recent values as a simple namespace-like dict
        """
        if not self.time:
            return None

        i = len(self.time) - 1

        return {
            "time":        self.time[i],
            "temp_c":      self.temp_c[i],
            "temp_d":      self.temp_d[i],
            "sp":          self.sp[i],
            "delta_c_d":   self.delta_c_d[i],
            "delta_c_sp":  self.delta_c_sp[i],
            "delta_d_sp":  self.delta_d_sp[i],
            "pct_v":       self.pct_v[i],
            "voltage":     self.voltage[i],
            "kp":          self.kp[i],
            "ki":          self.ki[i],
            "kd":          self.kd[i],
            "timestamp":   self.timestamp[i]
        }
    #}}}
#}}}
