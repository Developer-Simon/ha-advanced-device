"""Device profiles: starting values per device type. Must not import Home Assistant.

All numbers are starting values (Spec 7.6, 13). Assumptions are noted per value;
real measurements belong to the "Profilwerte melden" issue template.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from .model import PowerConfig, Status


@dataclass(frozen=True)
class Profile:
    key: str
    power: PowerConfig
    min_cycle_s: float
    icons: Mapping[Status, str]
    protection: bool
    auto_off_s: float


def _icons(on: str, running: str, off: str) -> dict[Status, str]:
    return {
        Status.OFF: off,
        Status.STARTING: "mdi:timer-sand",
        Status.ON: on,
        Status.STANDBY: "mdi:power-standby",
        Status.IDLE: "mdi:sleep",
        Status.RUNNING: running,
        Status.SHUTTING_DOWN: "mdi:timer-sand",
        Status.UNAVAILABLE: "mdi:alert-circle-outline",
    }


PROFILES: dict[str, Profile] = {
    "generic": Profile(
        key="generic",
        power=PowerConfig(
            standby_w=1.0,  # Annahme: kleiner Standby-Verbrauch
            standby_s=60,  # Annahme: 1 min unter Schwelle gilt als Standby
            idle_s=120,  # Annahme: kurze Pausen bleiben im Leerlauf
            running_w=10.0,  # Untergrenze für "läuft" (Plan: 10-15 W)
            running_s=30,  # Annahme: 30 s über Schwelle gilt als laufend
            smoothing_s=10,  # Annahme: kurze Schwankungen glätten
        ),
        min_cycle_s=60,  # Annahme: Zyklen unter 1 min sind Fehlauslösungen
        icons=_icons("mdi:power-plug", "mdi:play-circle", "mdi:power-plug-off"),
        protection=False,
        auto_off_s=0,  # 0 = kein Auto-Off
    ),
    "washing_machine": Profile(
        key="washing_machine",
        power=PowerConfig(
            standby_w=2.5,  # Plan: Standby ca. 2-3 W
            standby_s=300,  # Annahme: Programmschritte mit Pausen unter 5 min
            idle_s=600,  # Annahme: Wasserwechsel/Pausen bis 10 min, kein Zyklusende
            running_w=15.0,  # Plan: Waschen mit Laufwerk ab ca. 10-15 W
            running_s=60,  # Annahme: Trommel läuft mind. 1 min
            smoothing_s=30,  # Annahme: Heizphasen schwanken stark
        ),
        min_cycle_s=600,  # Annahme: kürzester Waschgang ca. 10 min
        icons=_icons("mdi:washing-machine", "mdi:washing-machine", "mdi:washing-machine-off"),
        protection=True,
        auto_off_s=0,  # verzögerter Start möglich: kein Auto-Off
    ),
    "dryer": Profile(
        key="dryer",
        power=PowerConfig(
            standby_w=1.5,  # Annahme: Elektronik im Standby
            standby_s=300,  # Annahme: Pausen zwischen Trocknungsphasen unter 5 min
            idle_s=300,  # Annahme: Abkühl-/Knitterschutzphasen bis 5 min
            running_w=100.0,  # Annahme: Trockner typ. 100-300 W Heizlast
            running_s=60,  # Annahme: Trommel läuft mind. 1 min
            smoothing_s=30,  # Annahme: Heizer taktet, Glättung nötig
        ),
        min_cycle_s=600,  # Annahme: kürzester Trockenlauf ca. 10 min
        icons=_icons("mdi:tumble-dryer", "mdi:tumble-dryer", "mdi:power-plug-off"),
        protection=True,
        auto_off_s=0,  # verzögerter Start möglich: kein Auto-Off
    ),
    "dishwasher": Profile(
        key="dishwasher",
        power=PowerConfig(
            standby_w=1.0,  # Annahme: Elektronik im Standby
            standby_s=300,  # Annahme: Pausen unter 5 min
            idle_s=300,  # Annahme: Einweich-/Trockenpausen bis 5 min
            running_w=30.0,  # Annahme: Umwälzpumpe ca. 30 W, Heizung taktet
            running_s=60,  # Annahme: Programm läuft mind. 1 min
            smoothing_s=30,  # Annahme: Heizspitzen (bis 2 kW) glätten
        ),
        min_cycle_s=900,  # Annahme: kürzestes Programm ca. 15 min
        icons=_icons("mdi:dishwasher", "mdi:dishwasher", "mdi:power-plug-off"),
        protection=True,
        auto_off_s=0,  # verzögerter Start möglich: kein Auto-Off
    ),
    "pc": Profile(
        key="pc",
        power=PowerConfig(
            standby_w=5.0,  # Annahme: PC im Standby/Wake-on-LAN bis ca. 5 W
            standby_s=60,  # Annahme: 1 min unter Schwelle gilt als Standby
            idle_s=600,  # Annahme: eingeschaltet ohne Last bis 10 min
            running_w=40.0,  # Annahme: Office-Last ca. 40 W
            running_s=30,  # Annahme: 30 s Last gilt als laufend
            smoothing_s=20,  # Annahme: Lastwechsel glätten
        ),
        min_cycle_s=60,  # Annahme: Boot-/Arbeitszyklen ab 1 min
        icons=_icons("mdi:desktop-tower", "mdi:desktop-tower", "mdi:desktop-tower"),
        protection=False,
        auto_off_s=0,  # 0 = kein Auto-Off
    ),
    "tv": Profile(
        key="tv",
        power=PowerConfig(
            standby_w=3.0,  # Annahme: Standby mit Schnellstart/Netzwerk 1-10 W
            standby_s=60,  # Annahme: 1 min unter Schwelle gilt als Standby
            idle_s=300,  # Annahme: Bereitschaft ohne Bild bis 5 min
            running_w=80.0,  # Annahme: LCD-/OLED-TV typ. 60-150 W
            running_s=60,  # Annahme: 1 min Wiedergabe gilt als laufend
            smoothing_s=30,  # Annahme: Helligkeitsschwankungen glätten
        ),
        min_cycle_s=300,  # Annahme: Sehdauer ab 5 min
        icons=_icons("mdi:television", "mdi:television", "mdi:television"),
        protection=False,
        auto_off_s=0,  # 0 = kein Auto-Off
    ),
    "printer": Profile(
        key="printer",
        power=PowerConfig(
            standby_w=1.0,  # Annahme: Ruhemodus typ. unter 1-2 W
            standby_s=120,  # Annahme: 2 min unter Schwelle gilt als Standby
            idle_s=300,  # Annahme: Bereitschaft bis 5 min
            running_w=20.0,  # Annahme: Druckspitzen mit Fixierer ca. 20 W+
            running_s=10,  # Annahme: Druckvorgänge sind kurz (Sekunden)
            smoothing_s=5,  # Annahme: kurze Spitzen nicht wegglätten
        ),
        min_cycle_s=30,  # Annahme: einzelner Druckjob ab 30 s
        icons=_icons("mdi:printer", "mdi:printer", "mdi:printer-off"),
        protection=False,
        auto_off_s=900,  # Annahme: Auto-Off nach 15 min Bereitschaft
    ),
    "coffee_machine": Profile(
        key="coffee_machine",
        power=PowerConfig(
            standby_w=0.5,  # Annahme: Display/Uhr im Standby ca. 0.5 W
            standby_s=60,  # Annahme: 1 min unter Schwelle gilt als Standby
            idle_s=180,  # Annahme: Warmhalten/Nachheizen bis 3 min
            running_w=800.0,  # Annahme: Heizleistung typ. 800-1500 W
            running_s=30,  # Annahme: Brühvorgang 30-60 s, Untergrenze 30 s
            smoothing_s=10,  # Annahme: Heizer taktet, kurz glätten
        ),
        min_cycle_s=60,  # Annahme: Brühvorgang ab 1 min
        icons=_icons("mdi:coffee-maker", "mdi:coffee-maker", "mdi:power-plug-off"),
        protection=False,
        auto_off_s=1800,  # Annahme: Auto-Off nach 30 min
    ),
}


def get_profile(key: str) -> Profile:
    """Return the profile for ``key``; unknown keys fall back to ``generic``."""
    return PROFILES.get(key, PROFILES["generic"])
