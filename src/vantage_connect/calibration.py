# SPDX-License-Identifier: 0BSD
"""User corrections of sensor readings, e.g. `CALIBRATION=wind*0.80, temp_out_c-0.3`.

Each entry is a measurement name followed by a factor (`*f`), an offset (`+o` / `-o`) or both.
Offsets are in the storage units (degC, m/s, hPa, %, W/m2). Readings are corrected once, as they
leave the station, so the database and every output show the same values.
"""
import re

WIND = ("wind_speed_ms", "wind_gust_ms", "wind_avg_10min_ms")
# name -> (lowest, highest) value a corrected reading may take
_BOUNDS = {
    **{k: (0.0, None) for k in WIND},
    "temp_out_c": (None, None), "temp_in_c": (None, None), "pressure_hpa": (0.0, None),
    "hum_out": (0.0, 100.0), "hum_in": (0.0, 100.0),
    "uv_index": (0.0, None), "solar_wm2": (0.0, None),
}
# values computed by the console from the raw readings: unusable once an input is corrected
_CONSOLE = {
    "console_dew_point_c": {"temp_out_c", "hum_out"},
    "console_heat_index_c": {"temp_out_c", "hum_out"},
    "console_wind_chill_c": {"temp_out_c", *WIND},
}
_NUMBER = r"(\d+(?:\.\d+)?)"
_ENTRY = re.compile(rf"([a-z0-9_]+)\s*(?:\*\s*{_NUMBER})?\s*(?:([+-])\s*{_NUMBER})?")


class Calibration:
    def __init__(self, rules: dict[str, tuple[float, float]]):
        self.rules = rules  # name -> (factor, offset)

    @classmethod
    def parse(cls, spec: str) -> "Calibration":
        """Parse the setting; raises ValueError on an unknown name or a malformed entry."""
        rules: dict[str, tuple[float, float]] = {}
        for entry in filter(None, (e.strip() for e in spec.split(","))):
            m = _ENTRY.fullmatch(entry)
            if m is None or (m[2] is None and m[3] is None):
                raise ValueError(f"CALIBRATION: cannot read '{entry}' "
                                 "(expected e.g. wind*0.8 or temp_out_c-0.3)")
            name, factor, sign, offset = m.groups()
            if name != "wind" and name not in _BOUNDS:
                raise ValueError(f"CALIBRATION: unknown measurement '{name}' "
                                 f"(known: wind, {', '.join(_BOUNDS)})")
            rule = (float(factor or 1), float(f"{sign or '+'}{offset or 0}"))
            for key in WIND if name == "wind" else (name,):
                rules[key] = rule
        return cls(rules)

    def apply(self, values: dict) -> dict:
        """Return a corrected copy of a live observation or an archive row."""
        if not self.rules:
            return values
        out = dict(values)
        for key, (factor, offset) in self.rules.items():
            if out.get(key) is None:
                continue
            low, high = _BOUNDS[key]
            value = out[key] * factor + offset
            if low is not None:
                value = max(low, value)
            if high is not None:
                value = min(high, value)
            out[key] = value
        for key, inputs in _CONSOLE.items():
            if key in out and inputs & self.rules.keys():
                out[key] = None
        return out
