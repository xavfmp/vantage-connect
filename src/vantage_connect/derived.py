# SPDX-License-Identifier: 0BSD
"""Derived metrics, computed at read time and never stored."""
import math


def dew_point_c(temp_c: float | None, hum: float | None) -> float | None:
    """Dew point (degC) by the Magnus formula; None if an input is missing."""
    if temp_c is None or hum is None or hum <= 0:
        return None
    b, c = 17.62, 243.12
    g = math.log(hum / 100.0) + b * temp_c / (c + temp_c)
    return c * g / (b - g)


def heat_index_c(temp_c: float | None, hum: float | None) -> float | None:
    """Rothfusz regression (NWS); only defined from about 27 C (80 F)."""
    if temp_c is None or hum is None or temp_c < 27:
        return None
    t = temp_c * 9 / 5 + 32
    r = hum
    hi = (
        -42.379
        + 2.04901523 * t
        + 10.14333127 * r
        - 0.22475541 * t * r
        - 6.83783e-3 * t * t
        - 5.481717e-2 * r * r
        + 1.22874e-3 * t * t * r
        + 8.5282e-4 * t * r * r
        - 1.99e-6 * t * t * r * r
    )
    return (hi - 32) * 5 / 9


def wind_chill_c(temp_c: float | None, wind_ms: float | None) -> float | None:
    """Environment Canada / NWS formula; defined for T <= 10 C and wind >= 1.3 m/s."""
    if temp_c is None or wind_ms is None or temp_c > 10 or wind_ms < 1.3:
        return None
    v = wind_ms * 3.6
    p = v**0.16
    return 13.12 + 0.6215 * temp_c - 11.37 * p + 0.3965 * temp_c * p


def apparent_temp_c(temp_c: float | None, hum: float | None,
                    wind_ms: float | None) -> float | None:
    """Apparent temperature (Australian Bureau of Meteorology formula)."""
    if temp_c is None or hum is None or not 0 <= hum <= 100 or wind_ms is None or wind_ms < 0:
        return None
    e = (hum / 100.0) * 6.105 * math.exp(17.27 * temp_c / (237.7 + temp_c))
    return temp_c + 0.33 * e - 0.7 * wind_ms - 4.0
