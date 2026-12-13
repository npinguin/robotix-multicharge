"""Integration identity; no site-specific configuration."""

import json
from pathlib import Path

DOMAIN = "robotix_multicharge"
NAME = "Robotix MultiCharge"

# Canonical product policy and nominal setup proposals (not wiring evidence).
DEFAULT_POWER_ADJUSTMENT_INTERVAL_MINUTES = 5
NOMINAL_PHASE_COUNT = 1
NOMINAL_PHASE_VOLTAGE_V = 230.0
MIN_AC_CURRENT_A = 6.0

# Defaults for absent asset policy preferences, not observed vehicle facts.
DEFAULT_ASSET_PRIORITY = 0
DEFAULT_CONTINUOUS_CHARGING = False
DEFAULT_OPPORTUNISTIC_KIND = "off"

# Absent legacy preferences preserve the live SoC goal; new assets opt in.
DEFAULT_MAINTAIN_SOC_UNTIL_READY_BY = True


def manifest_version(component: Path) -> str:
    """The installed manifest is the only software-version authority."""
    version = json.loads((component / "manifest.json").read_text(encoding="utf-8"))["version"]
    if not isinstance(version, str) or not version:
        raise ValueError("Invalid MultiCharge manifest version")
    return version


def frontend_script_bytes(component: Path, version: str | None = None) -> bytes:
    """Render fixed bundled JavaScript with the loaded integration version."""
    source = (component / "frontend" / "robotix-multicharge.js").read_bytes()
    marker = b"const MC_FRONTEND_VERSION=__MC_MANIFEST_VERSION__;"
    if source.count(marker) != 1:
        raise ValueError("Expected exactly one frontend manifest version binding")
    version = manifest_version(component) if version is None else version
    return source.replace(marker, b"const MC_FRONTEND_VERSION=" +
                          json.dumps(version).encode("utf-8") + b";", 1)
