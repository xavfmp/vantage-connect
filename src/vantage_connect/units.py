# SPDX-License-Identifier: 0BSD
"""Conversions from Davis/US units to the project's units (°C, hPa, m/s, mm)."""


def f_to_c(f: float) -> float:
    """Degrees Fahrenheit to Celsius."""
    return (f - 32.0) * 5.0 / 9.0


def inhg_to_hpa(inhg: float) -> float:
    """Inches of mercury to hectopascals."""
    return inhg * 33.8638866667


def mph_to_ms(mph: float) -> float:
    """Miles per hour to metres per second."""
    return mph * 0.44704


def in_to_mm(inches: float) -> float:
    """Inches to millimetres."""
    return inches * 25.4


def clicks_to_mm(clicks: int, click_mm: float) -> float:
    """Rain collector tips to millimetres for the given tip size."""
    return clicks * click_mm
