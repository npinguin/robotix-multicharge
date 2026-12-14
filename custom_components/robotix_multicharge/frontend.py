"""Optional standalone native Home Assistant frontend, independent of backend operation.

Only fixed public bundled JavaScript and branding assets are served. No HA
data or physical commands are exposed by these static endpoints.
"""
from __future__ import annotations

import logging
from pathlib import Path

from aiohttp import web
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import HomeAssistantView, StaticPathConfig

from .const import DOMAIN, frontend_script_bytes, manifest_version

_LOGGER = logging.getLogger(__name__)
RESOURCE = "/robotix_multicharge/frontend/robotix-multicharge.js"
COMPONENT = Path(__file__).parent
# The loaded integration version owns both registration and served JS.
_VERSION = manifest_version(COMPONENT)
VERSIONED_RESOURCE = f"{RESOURCE}?v={_VERSION}"
APEX_RESOURCE = "/robotix_multicharge/frontend/vendor/apexcharts.min.js"
APEX_SCRIPT = Path(__file__).parent / "frontend" / "vendor" / "apexcharts.min.js"
BRAND_RESOURCE = "/robotix_multicharge/frontend/brand/icon.png"
BRAND_ICON = Path(__file__).parent / "brand" / "icon.png"
KEY = f"{DOMAIN}_frontend"
PANEL_PATH = "robotix-multicharge"
PANEL_ELEMENT = f"robotix-multicharge-panel-v{_VERSION.replace('.', '-')}"
PANEL_TITLE = "Robotix MultiCharge"
PANEL_ICON = "mdi:ev-station"
PANEL_KEY = f"{DOMAIN}_sidebar_panel"

class MultiChargeScriptView(HomeAssistantView):
    def __init__(self, hass):
        self.hass = hass

    url = RESOURCE
    name = "robotix_multicharge:frontend"
    requires_auth = False  # Static JavaScript only, no user/HA observations.

    async def get(self, request):
        data = await self.hass.async_add_executor_job(frontend_script_bytes, COMPONENT, _VERSION)
        return web.Response(body=data, content_type="text/javascript",
                            headers={"Cache-Control": "no-store",
                                     "X-Content-Type-Options": "nosniff"})

class MultiChargeApexView(HomeAssistantView):
    """Version-pinned MIT ApexCharts, served locally for offline HACS UX."""

    url = APEX_RESOURCE
    name = "robotix_multicharge:apexcharts"
    requires_auth = False  # Static vendor JS only; no HA entity data.

    def __init__(self, hass):
        self.hass = hass

    async def get(self, request):
        data = await self.hass.async_add_executor_job(APEX_SCRIPT.read_bytes)
        return web.Response(body=data, content_type="text/javascript",
                            headers={"Cache-Control": "public, max-age=86400",
                                     "X-Content-Type-Options": "nosniff"})


async def async_register_frontend(hass):
    """Register the fixed bundled resources for card and standalone panel."""
    if getattr(hass, "http", None) is None or hass.data.get(KEY + "_route"):
        return
    hass.http.register_view(MultiChargeApexView(hass))
    hass.http.register_view(MultiChargeScriptView(hass))
    await hass.http.async_register_static_paths([
        StaticPathConfig(BRAND_RESOURCE, str(BRAND_ICON)),
    ])
    hass.data[KEY + "_route"] = True

def reconcile_frontend(hass, entry=None):
    """Expose optional bundled card without touching user-owned dashboards."""
    enabled = entry is not None and entry.options.get("enable_ux", True) is True
    # Native frontend initializes this URL manager only when its module
    # loader is available. Minimal/headless HA has no global card loader;
    # the sidebar's explicit module URL is independently registered.
    if frontend.DATA_EXTRA_MODULE_URL not in hass.data:
        hass.data.pop(KEY, None)
        return
    active = hass.data.get(KEY, False)
    if enabled == active:
        return
    try:
        if enabled:
            # Only the owning card loads its private chart library on demand.
            frontend.add_extra_js_url(hass, VERSIONED_RESOURCE)
        else:
            frontend.remove_extra_js_url(hass, VERSIONED_RESOURCE)
    except (AttributeError, ValueError, KeyError) as exc:
        _LOGGER.warning("MultiCharge optional UI registration failed: %s", exc)
        return
    hass.data[KEY] = enabled



async def register_sidebar_panel(hass, entry):
    """Publish the existing six-view frontend as a native HA sidebar panel.

    The panel is a view onto one canonical runtime, not a second dashboard
    storage or a new charging writer. It is readable by all signed-in users.
    """
    if entry.options.get("enable_ux", True) is not True:
        return
    if hass.data.get(PANEL_KEY):
        return
    if frontend.async_panel_exists(hass, PANEL_PATH):
        # Never overwrite a preexisting, user-owned panel at our URL.
        _LOGGER.error("MultiCharge sidebar URL already occupied: /%s", PANEL_PATH)
        return
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name=PANEL_ELEMENT,
        frontend_url_path=PANEL_PATH,
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        module_url=VERSIONED_RESOURCE,
        embed_iframe=False,
        require_admin=False,
    )
    hass.data[PANEL_KEY] = True


def unregister_sidebar_panel(hass):
    """Remove only our panel on successful entry unload; keep other panels."""
    if not hass.data.pop(PANEL_KEY, False):
        return
    frontend.async_remove_panel(hass, PANEL_PATH, warn_if_unknown=False)
