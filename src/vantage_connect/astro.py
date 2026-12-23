# SPDX-License-Identifier: 0BSD
"""Sun position, theoretical clear-sky radiation and sunrise/sunset (no external dependency)."""
import math

SOLAR_CONSTANT = 1367.0  # W/m2
SUN_HORIZON_DEG = -0.833  # upper limb on the horizon, standard refraction


def _geometric(ts: float, lat: float, lon: float) -> tuple[float, float]:
    """Geometric solar elevation (deg) and Earth-Sun distance (AU); NOAA low-precision formulas."""
    n = ts / 86400.0 + 2440587.5 - 2451545.0
    mean_lon = (280.460 + 0.9856474 * n) % 360
    g = math.radians((357.528 + 0.9856003 * n) % 360)
    lam = math.radians(mean_lon + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    eps = math.radians(23.439 - 0.0000004 * n)
    dist = 1.00014 - 0.01671 * math.cos(g) - 0.00014 * math.cos(2 * g)
    ra = math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))
    dec = math.asin(math.sin(eps) * math.sin(lam))
    gmst = (280.46061837 + 360.98564736629 * n) % 360
    hour_angle = math.radians((gmst + lon) % 360) - ra
    phi = math.radians(lat)
    sin_el = (math.sin(phi) * math.sin(dec)
              + math.cos(phi) * math.cos(dec) * math.cos(hour_angle))
    return math.degrees(math.asin(max(-1.0, min(1.0, sin_el)))), dist


def sun_position(ts: float, lat: float, lon: float) -> tuple[float, float]:
    """Apparent solar elevation in degrees (with atmospheric refraction) and distance in AU."""
    el, dist = _geometric(ts, lat, lon)
    if el > -1.0:
        refraction = 1.02 / math.tan(math.radians(el + 10.3 / (el + 5.11))) / 60.0
        el += refraction
    return el, dist


def max_solar_rad(ts: float, lat: float, lon: float, altitude_m: float,
                  atc: float = 0.8) -> float | None:
    """Ryan-Stolzenbach clear-sky radiation (W/m2), same model as WeeWX `solar_rad_RS`."""
    if atc < 0.7 or atc > 0.91:
        atc = 0.8
    el, dist = sun_position(ts, lat, lon)
    sin_el = math.sin(math.radians(el))
    if sin_el < 0:
        return 0.0
    try:
        rm = (math.pow((288.0 - 0.0065 * altitude_m) / 288.0, 5.256)
              / (sin_el + 0.15 * math.pow(el + 3.885, -1.253)))
        return SOLAR_CONSTANT * sin_el / (dist * dist) * math.pow(atc, rm)
    except (ValueError, OverflowError):
        return None


def sun_times(day_start_ts: int, lat: float, lon: float) -> tuple[float | None, float | None]:
    """First sunrise and first sunset (epoch) within the 24 h from `day_start_ts`, else None."""
    def f(t: float) -> float:
        return _geometric(t, lat, lon)[0] - SUN_HORIZON_DEG

    def bisect(a: float, b: float) -> float:
        fa = f(a)
        for _ in range(40):
            m = (a + b) / 2
            if (f(m) > 0) == (fa > 0):
                a = m
            else:
                b = m
        return (a + b) / 2

    rise = sset = None
    t = float(day_start_ts)
    prev = f(t)
    while t < day_start_ts + 86400:
        nxt = f(t + 60)
        if prev <= 0 < nxt and rise is None:
            rise = bisect(t, t + 60)
        elif prev > 0 >= nxt and sset is None:
            sset = bisect(t, t + 60)
        prev, t = nxt, t + 60
    if rise is None or sset is None:
        return None, None
    return rise, sset
