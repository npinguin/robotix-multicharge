"""Native HA device-owned charging preferences; Config Entry remains sole authority."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .command_query import apply_native_preference, native_preference_authority
from .configuration import (PLAN_COLORS, WEEKDAYS, charger_is_active, asset_selection_options,
                            saved_configuration, configuration_revision)
from .const import DOMAIN, DEFAULT_CONTINUOUS_CHARGING, DEFAULT_OPPORTUNISTIC_KIND, DEFAULT_MAINTAIN_SOC_UNTIL_READY_BY

MODES = {
    "automatic": "Automatic", "solar": "Solar", "economy": "Economy",
    "ready_by": "Ready By", "force_charge": "Force Charge", "off": "Off",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    runtime = hass.data[DOMAIN][entry.entry_id]
    started = runtime.platform_setup_started("select")
    choices = runtime.configuration
    entities = [
        _OwnedSelect(entry, runtime, "controller", choices["controller"], field)
        for field in ("plan_label_mode", "plan_color_by",
                      "show_indicative_forecast", "mode",
                      "solar_source_kind", "grid_power_direction")
    ]
    for asset in choices["assets"]:
        entities.append(_OwnedSelect(entry, runtime, "asset", asset, "resident_access"))
        entities.append(_OwnedSelect(entry, runtime, "asset", asset, "plan_color"))
        entities.append(_OwnedSelect(entry, runtime, "asset", asset, "ready_by_repeat"))
        entities.append(_OwnedSelect(entry, runtime, "asset", asset, "kind"))
        entities.append(_OwnedSelect(entry, runtime, "asset", asset, "continuous_charging"))
        entities.append(_OwnedSelect(entry, runtime, "asset", asset, "maintain_soc_until_ready_by"))
        entities.append(_OwnedSelect(entry, runtime, "asset", asset, "opportunistic_kind"))
        entities.extend(
            _OwnedSelect(entry, runtime, "asset", asset, "ready_day_" + day)
            for day in WEEKDAYS
        )
    for charger in choices["chargers"]:
        entities.append(_OwnedSelect(entry, runtime, "charger", charger, "resident_access"))
        entities.append(_OwnedSelect(entry, runtime, "charger", charger, "plan_color"))
        entities.append(_OwnedSelect(entry, runtime, "charger", charger, "asset"))
        entities.append(_OwnedSelect(entry, runtime, "charger", charger, "control_owner"))
    async_add_entities(entities)
    runtime._record_performance("setup_select_submit", started)


def _saved_weekday_times(asset, site_zone):
    """Only presentation/edit migration of historical single-weekday intent.

    Do not interpret a persisted timestamp using the server's OS timezone.
    """
    if asset.get("ready_by_repeat") == "daily" and asset.get("ready_by"):
        local = datetime.fromisoformat(asset["ready_by"]).astimezone(ZoneInfo(site_zone))
        return {day: local.strftime("%H:%M") for day in WEEKDAYS}
    if asset.get("ready_by_weekdays"):
        return dict(asset["ready_by_weekdays"])
    if asset.get("ready_by_repeat") != "weekly" or not asset.get("ready_by"):
        return {}
    instant = datetime.fromisoformat(asset["ready_by"])
    local = instant.astimezone(ZoneInfo(site_zone))
    return {WEEKDAYS[local.weekday()]: local.strftime("%H:%M")}


class _OwnedSelect(SelectEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry, runtime, kind, data, field):
        self.entry = entry
        self.runtime = runtime
        self.kind = kind
        self.uid = data["id"]
        self.field = field
        self._unsubscribe = None
        self._attr_unique_id = f"{DOMAIN}:{kind}:{self.uid}:{field}"
        self._attr_translation_key = (
            "selected_vehicle" if field == "asset" else field
        )
        if field in ("control_owner", "mode", "ready_by_repeat", "asset", "continuous_charging"):
            self._attr_entity_category = None
        self._attr_device_info = {
            "identifiers": {(DOMAIN, f"{kind}/{self.uid}")},
            "name": data["name"],
            "manufacturer": "Robotix",
            "model": {
                "controller": "ChargeController", "charger": "Charger",
                "asset": "ChargeableAsset",
            }[kind],
        }
        self._refresh_value()

    def _record(self):
        collection = (
            [self.runtime.configuration["controller"]]
            if self.kind == "controller"
            else self.runtime.configuration[
                "assets" if self.kind == "asset" else "chargers"
            ]
        )
        return next((row for row in collection if row["id"] == self.uid), None)

    def _options(self):
        if self.field.startswith("ready_day_"):
            return ["off"] + [f"{hour:02d}:{minute:02d}"
                              for hour in range(24)
                              for minute in (0, 15, 30, 45)]
        if self.field == "resident_access":
            return ["admin_only", "ha_permissions"]
        if self.field == "plan_color":
            return list(PLAN_COLORS)
        if self.field == "plan_label_mode":
            return ["vehicle", "charger", "both"]
        if self.field == "plan_color_by":
            return ["vehicle", "charger"]
        if self.field in ("show_indicative_forecast", "maintain_soc_until_ready_by"):
            return ["on", "off"]
        if self.field == "control_owner":
            return ["inactive", "active"]
        if self.field == "mode":
            return list(MODES)
        if self.field == "solar_source_kind":
            return ["none", "intervals", "grid_export", "direct_surplus"]
        if self.field == "grid_power_direction":
            return ["import_positive", "export_positive"]
        if self.field == "ready_by_repeat":
            return ["none", "daily", "specific_days"]
        if self.field == "continuous_charging":
            return ["flexible", "continuous"]
        if self.field == "opportunistic_kind":
            return ["off", "type1", "type2"]
        if self.field == "kind":
            return ["car", "bicycle", "motorcycle", "scooter", "other"]
        # The selected Charger owns the ONLY editable assignment relationship.
        # User-facing select options are names, not opaque vehicle IDs.
        return list(asset_selection_options(self.runtime.configuration["assets"]))

    def _refresh_value(self):
        self._attr_options = self._options()
        current = self._record()
        if current is None:
            self._attr_current_option = None
        elif self.field == "resident_access":
            self._attr_current_option = current.get("resident_access", "admin_only")
        elif self.field == "control_owner":
            self._attr_current_option = ("active" if charger_is_active(current) else "inactive")
        elif self.field == "asset":
            choices = asset_selection_options(self.runtime.configuration["assets"])
            self._attr_extra_state_attributes = {"asset_ids_by_option": choices}
            self._attr_current_option = next((
                label for label, uid in choices.items() if uid == current.get("asset")
            ), "none")
        elif self.field == "solar_source_kind":
            self._attr_current_option = current.get("solar_source_kind",
                "intervals" if current.get("solar_entity") else "none")
        elif self.field == "grid_power_direction":
            self._attr_current_option = current.get("grid_power_direction",
                "import_positive")
        elif self.field == "mode":
            self._attr_current_option = next((
                name for name, source in MODES.items()
                if source == current.get("mode")
            ), "off")
        elif self.field in ("show_indicative_forecast", "maintain_soc_until_ready_by"):
            self._attr_current_option = (
                "on" if current.get(self.field, DEFAULT_MAINTAIN_SOC_UNTIL_READY_BY if self.field == "maintain_soc_until_ready_by" else True) else "off"
            )
        elif self.field == "continuous_charging":
            self._attr_current_option = ("continuous" if current.get(self.field, DEFAULT_CONTINUOUS_CHARGING)
                                         else "flexible")
        elif self.field == "opportunistic_kind":
            self._attr_current_option = current.get(self.field, DEFAULT_OPPORTUNISTIC_KIND)
        elif self.field == "ready_by_repeat":
            # Keep legacy Weekly on disk until an explicit edit; never show it
            # as a new resident option or silently rewrite HA identities.
            mode = current.get("ready_by_repeat", "none")
            self._attr_current_option = (
                "specific_days" if mode == "weekly" else mode
            )
        elif self.field.startswith("ready_day_"):
            saved = _saved_weekday_times(
                current, self.runtime.hass.config.time_zone,
            )
            self._attr_current_option = saved.get(self.field[-3:], "off")
        else:
            self._attr_current_option = current.get(
                self.field, "none" if self.field == "ready_by_repeat" else None
            )

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self._unsubscribe = self.runtime.subscribe(self._refresh, configuration_only=True)

    @callback
    def _refresh(self):
        self._refresh_value()
        self.async_write_ha_state()

    async def async_will_remove_from_hass(self):
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        await super().async_will_remove_from_hass()

    async def async_select_option(self, option: str) -> None:
        authority = await native_preference_authority(self, self.kind, self.uid, "select", self.field)
        if option not in self._options():
            raise ValueError("unsupported_choice")
        if self.field.startswith("ready_day_"):
            desired = saved_configuration(self.entry)
            revision = configuration_revision(desired)
            asset = next((row for row in desired["assets"] if row["id"] == self.uid), None)
            if asset is None:
                raise ValueError("asset_not_found")
            selected = _saved_weekday_times(
                asset, self.runtime.hass.config.time_zone,
            )
            if option == "off":
                selected.pop(self.field[-3:], None)
            else:
                selected[self.field[-3:]] = option
            if not selected:
                raise ValueError("at_least_one_specific_day_required")
            changes = {"ready_by_repeat": "specific_days", "ready_by_weekdays": selected}
            authority = await native_preference_authority(self, self.kind, self.uid, "select", self.field,
                changes=changes)
            if authority.pop("expected_revision", revision) != revision:
                raise ValueError("stale_settings")
            await apply_native_preference(
                self.hass, self.entry, self.runtime,
                "asset", self.uid, changes, expected_revision=revision, **authority,
            )
            return
        expected_revision = authority.pop("expected_revision", None)
        if self.field == "asset":
            choices = asset_selection_options(self.runtime.configuration["assets"])
            if option not in choices:
                raise ValueError("unknown_vehicle")
            value = choices[option]
            # Do not reinterpret a selected label or overwrite a concurrent
            # configuration while waiting for the existing executor lock.
            expected_revision = configuration_revision(saved_configuration(self.entry))
        elif self.field in ("show_indicative_forecast", "maintain_soc_until_ready_by"):
            value = option == "on"
        elif self.field == "continuous_charging":
            value = option == "continuous"
        elif self.field == "control_owner":
            value = "multicharge" if option == "active" else "external"
        elif self.field == "mode":
            value = MODES[option]
        else:
            value = option
        await apply_native_preference(
            self.hass, self.entry, self.runtime,
            self.kind, self.uid, {self.field: value},
            structural=self.field == "control_owner", expected_revision=expected_revision, **authority,
        )
