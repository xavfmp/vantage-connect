# SPDX-License-Identifier: 0BSD
"""Runtime configuration, read from environment variables or a `.env` file.
"""
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .calibration import Calibration


class Settings(BaseSettings):
    """Settings; each field is read from the environment variable of the same name (upper case)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore",
                                      hide_input_in_errors=True)

    station_host: str
    station_port: int = 22222
    station_tz: str
    elevation_m: float
    db_path: str = "/data/vantage.db"
    rain_click_mm: float = 0.2
    loop_interval_s: float = 2.0
    calibration: str = ""
    clock_sync: bool = True
    clock_check_interval: int = 14400
    clock_max_drift: int = 5
    cors_origins: list[str] = []
    station_latitude: float | None = None
    station_longitude: float | None = None
    station_name: str = ""
    web_language: Literal["en", "fr"] = "en"
    web_units: Literal["metric", "imperial"] = "metric"
    realtime_txt_enabled: bool = False
    realtime_txt_path: str = ""
    realtime_txt_none: str = "NULL"
    realtime_txt_version: str = "5.2.0"
    pwsweather_enabled: bool = False
    pwsweather_station_id: str = ""
    pwsweather_password: SecretStr = SecretStr("")
    wunderground_enabled: bool = False
    wunderground_station_id: str = ""
    wunderground_key: SecretStr = SecretStr("")
    windy_enabled: bool = False
    windy_station_id: str = ""
    windy_password: SecretStr = SecretStr("")
    static_enabled: bool = False
    static_station_id: str = ""
    static_path: str = ""
    static_interval_s: int = 300
    static_ftp_server: str = "ftp.infoclimat.fr"
    static_ftp_user: str = ""
    static_ftp_password: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def _uploads_need_credentials(self) -> "Settings":
        for name, enabled, values in (
                ("PWSWEATHER", self.pwsweather_enabled,
                 (self.pwsweather_station_id, self.pwsweather_password.get_secret_value())),
                ("WUNDERGROUND", self.wunderground_enabled,
                 (self.wunderground_station_id, self.wunderground_key.get_secret_value())),
                ("WINDY", self.windy_enabled,
                 (self.windy_station_id, self.windy_password.get_secret_value()))):
            if enabled and not all(values):
                raise ValueError(f"{name}_STATION_ID and its password or key are required "
                                 f"when {name}_ENABLED=true")
        return self

    @model_validator(mode="after")
    def _calibration_is_readable(self) -> "Settings":
        Calibration.parse(self.calibration)
        return self

    @model_validator(mode="after")
    def _static_needs_id_and_path(self) -> "Settings":
        if self.static_enabled and not (self.static_station_id and self.static_path):
            raise ValueError("STATIC_STATION_ID and STATIC_PATH are required "
                             "when STATIC_ENABLED=true")
        return self

    @model_validator(mode="after")
    def _realtime_needs_position_and_path(self) -> "Settings":
        if self.realtime_txt_enabled:
            if not self.realtime_txt_path:
                raise ValueError("REALTIME_TXT_PATH is required when REALTIME_TXT_ENABLED=true")
            if self.station_latitude is None or self.station_longitude is None:
                raise ValueError("STATION_LATITUDE and STATION_LONGITUDE are required "
                                 "when REALTIME_TXT_ENABLED=true")
        return self


@lru_cache
def _cached() -> Settings:
    return Settings()


def get_settings() -> Settings:
    """Fresh settings from the environment (tests); use `_cached` in the app."""
    return Settings()
