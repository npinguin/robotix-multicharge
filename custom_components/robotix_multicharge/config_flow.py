"""Guided native setup and one-authority expert JSON/YAML import."""

from __future__ import annotations

from copy import deepcopy
import json
import logging
from re import sub

import voluptuous as vol
import yaml
from homeassistant import config_entries
from homeassistant.helpers import selector

from .configuration import (
    charger_is_active,
    default_configuration,
    validate_configuration, configuration_revision, effective_configuration, saved_configuration,
    apply_new_asset_defaults, apply_new_charger_defaults, apply_new_import_defaults,
    energy_dashboard_suggestions,
    assert_expert_authority_change,
)
from .execution import _assert_safe_expert_import, _assert_safe_yaml_ui_commit as _assert_safe_yaml_ui_commit
from .const import DOMAIN, NAME, DEFAULT_POWER_ADJUSTMENT_INTERVAL_MINUTES, NOMINAL_PHASE_COUNT, NOMINAL_PHASE_VOLTAGE_V


_LOGGER = logging.getLogger(__name__)

ENERGY_ENTITY_FIELDS = (
    "solar_power_entity", "home_power_entity", "grid_power_entity",
    "solar_surplus_entity", "solar_entity", "price_entity",
    "current_price_entity", "export_price_entity",
)


async def _energy_dashboard_defaults(hass):
    """Read HA's own Energy Dashboard preferences without editing them.

    The optional first-party Energy integration is not required for manual
    setup or to run the standalone MultiCharge controller.
    """
    # Do not initialize an Energy Dashboard the owner never configured.
    # The manually selected native HA entities work with no Energy loaded.
    if "energy" not in hass.config.components:
        return {}
    try:
        from homeassistant.components.energy.data import async_get_manager

        manager = await async_get_manager(hass)
        return energy_dashboard_suggestions(manager.data)
    except (ImportError, ValueError, RuntimeError, KeyError, TypeError):
        return {}


def _optional_native_entity(key, defaults):
    """Use real Home Assistant EntitySelectors with validated suggestion IDs."""
    current = defaults.get(key)
    if current:
        return vol.Optional(key, default=current)
    return vol.Optional(key)


def _id(value: str) -> str:
    return sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")


def _phases(raw):
    return [item.strip().upper() for item in raw.split(",") if item.strip()]


def _native_status_labels(raw):
    """Parse user-supplied native Charger states, never infer provider semantics."""
    if not isinstance(raw, str):
        raise ValueError("Expected comma-separated native Charger states")
    return [item.strip() for item in raw.split(",") if item.strip()]


def _phase_limits(raw):
    entries = [item.strip() for item in raw.split(",") if item.strip()]
    try:
        return {phase.strip().upper(): float(value) for phase, value in
                (entry.split(":", 1) for entry in entries)}
    except (ValueError, TypeError) as exc:
        raise ValueError("Use L1:16,L2:16,L3:16") from exc


def _parse_editor_yaml(text):
    """Parse bounded data-only YAML/JSON without silent duplicate overrides."""
    if not isinstance(text, str) or not text.strip() or len(text.encode("utf-8")) > 131072:
        raise ValueError("YAML must contain 1–128 KiB of mapping data")

    class StrictSafeLoader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            seen = set()
            for key_node, _ in node.value:
                key = self.construct_object(key_node, deep=deep)
                if not isinstance(key, (str, int, float, bool)):
                    raise ValueError("YAML mapping keys must be scalar")
                if key in seen:
                    raise ValueError(
                        f"duplicate YAML key {key!r} at line {key_node.start_mark.line + 1}, "
                        f"column {key_node.start_mark.column + 1}"
                    )
                seen.add(key)
            return super().construct_mapping(node, deep=deep)

    try:
        document = yaml.load(text, Loader=StrictSafeLoader)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        location = (f" at line {mark.line + 1}, column {mark.column + 1}"
                    if mark is not None else "")
        raise ValueError("YAML syntax error or unsupported YAML tag" + location) from exc
    if not isinstance(document, dict):
        raise ValueError("YAML root must be a mapping")
    return document


class RobotixMultiChargeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Native beginner wizard; the resulting Config Entry remains sole authority."""

    VERSION = 1
    MINOR_VERSION = 2

    @staticmethod
    def async_get_options_flow(config_entry):
        return RobotixMultiChargeOptionsFlow()

    async def async_step_user(self, user_input=None):
        """Offer an actual first-install choice, not a mandatory partial wizard."""
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")
        if user_input is not None:
            # Preserve direct legacy user-flow submissions from older HA clients.
            return await self.async_step_guided(user_input)
        # Install the single native Config Entry immediately. Every site,
        # Charger and Asset setting is configured subsequently in MultiCharge.
        # Do not force a native HA wizard or free-text JSON/YAML upon users.
        cfg = default_configuration()
        cfg["controller"]["mode"] = "Automatic"
        return self.async_create_entry(
            title=NAME, data={"source": "ui", "configuration": cfg},
        )

    async def async_step_guided(self, user_input=None):
        """Existing guided onboarding remains unchanged after the mode choice."""
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")
        if user_input is not None:
            try:
                self._draft = default_configuration(user_input.get("name") or "Home charging")
                self._draft["controller"]["max_parallel"] = int(user_input.get("max_parallel", 1))
                if user_input.get("max_power_kw") is not None:
                    self._draft["controller"]["max_power_kw"] = user_input["max_power_kw"]
                self._draft["controller"]["mode"] = user_input.get("mode", "Automatic")
                if user_input.get("phase_limits_a"):
                    self._draft["controller"]["phase_limits_a"] = _phase_limits(
                        user_input["phase_limits_a"])
                preset = await _energy_dashboard_defaults(self.hass) if (
                    user_input.get("use_energy_dashboard")) else {}
                ctl = self._draft["controller"]
                for field in ENERGY_ENTITY_FIELDS:
                    value = user_input.get(field) or preset.get(field)
                    if value:
                        ctl[field] = value
                if user_input.get("binding_entity"):
                    ctl["binding_entity"] = user_input["binding_entity"]
                ctl["solar_source_kind"] = user_input.get(
                    "solar_source_kind", "none")
                ctl["grid_power_direction"] = user_input.get(
                    "grid_power_direction", "import_positive")
                validate_configuration(self._draft)
            except (KeyError, ValueError):
                return self.async_show_form(
                    step_id="guided", data_schema=self._site_schema(),
                    errors={"base": "invalid_config"},
                )
            return await self.async_step_charger()
        return self.async_show_form(
            step_id="guided", data_schema=self._site_schema()
        )

    async def async_step_expert(self, user_input=None):
        """Optional expert first-install path; default install stays one-click."""
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")
        errors = {}
        if user_input is not None:
            try:
                cfg = apply_new_import_defaults(
                    {"assets": []}, validate_configuration(_parse_editor_yaml(user_input["yaml_text"])),
                    site_time_zone=self.hass.config.time_zone,
                )
                if any(row.get("control_owner") != "external"
                       or row.get("physical_commissioned") is True
                       for row in cfg["chargers"]):
                    raise ValueError("Commissioning is never performed by initial setup")
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=NAME, data={"source": "ui", "configuration": cfg},
                )
            except (ValueError, KeyError, TypeError):
                errors["base"] = "invalid_config"
        return self.async_show_form(
            step_id="expert", errors=errors,
            data_schema=vol.Schema({
                vol.Required("yaml_text", default=(user_input or {}).get(
                    "yaml_text", json.dumps(default_configuration(), indent=2),
                )): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
            }),
            description_placeholders={"note": "Optional complete configuration; one Config Entry."},
        )

    def _site_schema(suggestions=None):
        suggestions = suggestions or {}
        # Explicit box widgets, never implicit range sliders in HA forms.
        # The unverified electrical ceiling is genuinely optional.
        return vol.Schema({
            vol.Optional("name", default="Home charging"): str,
            vol.Optional("mode", default="Automatic"): vol.In(
                ["Automatic", "Solar", "Economy", "Ready By", "Force Charge", "Off"]
            ),
            vol.Optional("max_parallel", default=1): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1, max=16, step=1, mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Optional("max_power_kw"): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.01, max=1000, step=0.1,
                    mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Optional("phase_limits_a"): str,
            vol.Optional("use_energy_dashboard", default=False): bool,
            vol.Optional("solar_source_kind", default="none"): vol.In({
                "none": "Not selected / monitoring only",
                "intervals": "Qualified 15-minute Solar forecast intervals",
                "grid_export": "Live measured grid export",
                "direct_surplus": "Live measured available solar surplus",
            }),
            vol.Optional("grid_power_direction", default="import_positive"): vol.In({
                "import_positive": "Positive = import, negative = export (HA default)",
                "export_positive": "Positive = export, negative = import",
            }),
            **{
                _optional_native_entity(key, suggestions):
                    selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
                for key in ENERGY_ENTITY_FIELDS
            },
            vol.Optional("binding_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")
            ),
        })

    async def async_step_charger(self, user_input=None):
        """Basic connection first. All metering/electrical proof is optional here."""
        if user_input is not None:
            try:
                if user_input["action"] == "add":
                    name = (user_input.get("name") or "").strip()
                    control = user_input.get("control_entity")
                    if not name or not control:
                        raise ValueError("charger name and command entity required to add")
                    uid = _id(name)
                    if not uid or any(c["id"] == uid for c in self._draft["chargers"]):
                        raise ValueError("charger identity must be unique")
                    # Safe setup defaults are planning assumptions, never electrical proof.
                    charger = {
                        "id": uid, "name": name, "kind": "on_off",
                        "rated_power_kw": 3.6, "control_entity": control,
                        "control_owner": user_input.get("control_owner", "multicharge"),
                    }
                    trial = deepcopy(self._draft)
                    trial["chargers"].append(charger)
                    self._draft = validate_configuration(trial)
                    self._advanced_charger_id = uid
                    self._add_another_after_details = bool(
                        user_input.get("add_another", False)
                    )
                    if user_input.get("configure_details"):
                        return await self.async_step_charger_details()
                    if self._add_another_after_details:
                        return self.async_show_form(
                            step_id="charger", data_schema=self._charger_schema()
                        )
                return await self.async_step_asset()
            except (KeyError, ValueError):
                return self.async_show_form(
                    step_id="charger", data_schema=self._charger_schema(),
                    errors={"base": "invalid_config"},
                )
        return self.async_show_form(step_id="charger", data_schema=self._charger_schema())

    @staticmethod
    def _charger_schema():
        # Name and command are mandatory only *when adding*: on Finish the
        # same form must allow users to leave them blank.
        return vol.Schema({
            vol.Required("action", default="add"): vol.In(["add", "finish"]),
            vol.Optional("name"): str,
            vol.Optional("control_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="switch")
            ),
            vol.Optional("control_owner", default="multicharge"): vol.In(["multicharge", "external"]),
            vol.Optional("configure_details", default=False): bool,
            vol.Optional("add_another", default=False): bool,
        })

    async def _after_charger_details(self):
        if self._add_another_after_details:
            return self.async_show_form(
                step_id="charger", data_schema=self._charger_schema()
            )
        return await self.async_step_asset()

    async def async_step_charger_details(self, user_input=None):
        """Optional technical sources: never required for read-only setup."""
        if user_input is not None:
            try:
                trial = deepcopy(self._draft)
                charger = next(
                    c for c in trial["chargers"] if c["id"] == self._advanced_charger_id
                )
                for field in ("kind", "rated_power_kw", "connected_entity",
                              "power_entity", "energy_entity"):
                    if user_input.get(field) is not None:
                        charger[field] = user_input[field]
                for field in ("connected_states", "disconnected_states"):
                    if field in user_input:
                        charger[field] = _native_status_labels(user_input[field])
                if (user_input.get("configure_electrical")
                        or charger["kind"] == "variable_current"):
                    # Explicit electrical review: native current bounds are optional
                    # overrides, not a second set of hardware capabilities.
                    self._pending_charger_details = trial
                    return await self.async_step_charger_electrical()
                self._draft = validate_configuration(trial)
                if hasattr(self, "_pending_charger_details"):
                    del self._pending_charger_details
                return await self._after_charger_details()
            except (KeyError, ValueError, StopIteration):
                return self.async_show_form(
                    step_id="charger_details", data_schema=self._charger_details_schema(),
                    errors={"base": "invalid_config"},
                )
        return self.async_show_form(
            step_id="charger_details", data_schema=self._charger_details_schema()
        )

    @staticmethod
    def _charger_details_schema():
        return vol.Schema({
            vol.Optional("kind", default="on_off"):
                vol.In(["on_off", "variable_current"]),
            vol.Optional("rated_power_kw", default=3.6): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.01, max=1000, step=0.1,
                    mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Optional("connected_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["binary_sensor", "sensor"])
            ),
            vol.Optional("power_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")
            ),
            vol.Optional("energy_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")
            ),
            vol.Optional("connected_states"): str,
            vol.Optional("disconnected_states"): str,
            vol.Optional("configure_electrical", default=False): bool,
        })

    async def async_step_charger_electrical(self, user_input=None):
        """Optional wiring/current proof. No actuation gets commissioned here."""
        if user_input is not None:
            try:
                trial = deepcopy(
                    getattr(self, "_pending_charger_details", self._draft)
                )
                charger = next(
                    c for c in trial["chargers"] if c["id"] == self._advanced_charger_id
                )
                for field in ("phase_count", "min_current_a", "max_current_a",
                              "voltage_v", "current_step_a", "fixed_current_a",
                              "circuit_id", "circuit_limit_a",
                              "current_control_entity", "current_readback_entity"):
                    if user_input.get(field) is not None:
                        charger[field] = user_input[field]
                if user_input.get("phase_ids"):
                    charger["phase_ids"] = _phases(user_input["phase_ids"])
                self._draft = validate_configuration(trial)
                return await self._after_charger_details()
            except (KeyError, ValueError, StopIteration):
                return self.async_show_form(
                    step_id="charger_electrical", data_schema=self._charger_electrical_schema(),
                    errors={"base": "invalid_config"},
                )
        return self.async_show_form(
            step_id="charger_electrical", data_schema=self._charger_electrical_schema()
        )

    def _charger_electrical_schema(self):
        charger = next((c for c in getattr(self, "_pending_charger_details", self._draft)["chargers"]
                        if c["id"] == self._advanced_charger_id), {})
        def wiring_field(key, nominal):
            if key in charger:
                return vol.Optional(key, default=charger[key])
            if charger.get("kind") == "variable_current":
                return vol.Optional(key, default=nominal)
            return vol.Optional(key)
        return vol.Schema({
            wiring_field("phase_count", NOMINAL_PHASE_COUNT): vol.In([1, 2, 3]),
            vol.Optional("phase_ids"): str,
            wiring_field("voltage_v", NOMINAL_PHASE_VOLTAGE_V): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=200, max=260, step=1, mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Optional("min_current_a"): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.01, max=1000, step=0.1,
                    mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Optional("max_current_a"): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.01, max=1000, step=0.1,
                    mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Optional("current_step_a"): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.01, max=100, step=0.1,
                    mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Optional("fixed_current_a"): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.01, max=1000, step=0.1,
                    mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Optional("circuit_id"): str,
            vol.Optional("circuit_limit_a"): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.01, max=1000, step=0.1,
                    mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Optional("current_control_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="number")
            ),
            vol.Optional("current_readback_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")
            ),
        })

    async def async_step_asset(self, user_input=None):
        if user_input is not None:
            try:
                if user_input["action"] == "add":
                    uid = _id(user_input["name"])
                    if not uid or any(a["id"] == uid for a in self._draft["assets"]):
                        raise ValueError("asset identity must be unique")
                    asset = {"id": uid, "name": user_input["name"],
                             "kind": user_input["kind"]}
                    for key in ("soc_entity", "soc_stale_entity", "capacity_kwh", "target_soc",
                                "requested_kwh", "requested_duration_minutes",
                                "ready_by", "ready_by_repeat", "charge_efficiency", "max_charge_kw",
                                "temporary", "expires_at",
                                "priority"):
                        if user_input.get(key) is not None:
                            asset[key] = user_input[key]
                    apply_new_asset_defaults(asset, site_time_zone=self.hass.config.time_zone)
                    trial = deepcopy(self._draft)
                    trial["assets"].append(asset)
                    validate_configuration(trial)
                    self._draft = trial
                    if user_input["add_another"]:
                        return self.async_show_form(step_id="asset",
                                                    data_schema=self._asset_schema())
                return await self.async_step_sources()
            except (KeyError, ValueError):
                return self.async_show_form(
                    step_id="asset", data_schema=self._asset_schema(),
                    errors={"base": "invalid_config"},
                )
        return self.async_show_form(step_id="asset", data_schema=self._asset_schema())

    @staticmethod
    def _asset_schema():
        return vol.Schema({
            vol.Required("action", default="add"): vol.In(["add", "finish"]),
            vol.Optional("name"): str,
            vol.Required("kind", default="car"): vol.In(
                ["car", "bicycle", "motorcycle", "scooter", "other"]
            ),
            vol.Optional("soc_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")
            ),
            vol.Optional("soc_stale_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="binary_sensor")
            ),
            vol.Optional("capacity_kwh"): vol.All(vol.Coerce(float), vol.Range(min=0.01)),
            vol.Optional("target_soc"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
            vol.Optional("requested_kwh"): vol.All(vol.Coerce(float), vol.Range(min=0)),
            vol.Optional("requested_duration_minutes"):
                vol.All(vol.Coerce(int), vol.Range(min=1)),
            vol.Optional("ready_by"): selector.DateTimeSelector(),
            vol.Optional("ready_by_repeat"): vol.In(["none", "daily", "weekly"]),
            vol.Optional("temporary"): bool,
            vol.Optional("expires_at"): str,
            vol.Optional("charge_efficiency"):
                vol.All(vol.Coerce(float), vol.Range(min=0.01, max=1)),
            vol.Optional("max_charge_kw"): vol.All(vol.Coerce(float), vol.Range(min=0.01)),
            vol.Optional("priority"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
            vol.Required("add_another", default=False): bool,
        })

    async def async_step_sources(self, user_input=None):
        if user_input is not None:
            try:
                trial = deepcopy(self._draft)
                for name in ("price_entity", "solar_entity", "binding_entity"):
                    if user_input.get(name):
                        trial["controller"][name] = user_input[name]
                # The historical wizard's Sources page selects an interval
                # provider. Preserve that explicit choice even if the Site
                # step initially defaulted to monitoring-only.
                if (user_input.get("solar_entity")
                        and trial["controller"].get("solar_source_kind", "none") == "none"):
                    trial["controller"]["solar_source_kind"] = "intervals"
                for charger in trial["chargers"]:
                    selected = user_input.get("assign_" + charger["id"])
                    if selected:
                        charger["asset"] = selected
                self._draft = validate_configuration(trial)
                return await self.async_step_verify()
            except (KeyError, ValueError):
                return self.async_show_form(
                    step_id="sources", data_schema=self._sources_schema(),
                    errors={"base": "invalid_config"},
                )
        return self.async_show_form(step_id="sources",
                                    data_schema=self._sources_schema())

    def _sources_schema(self):
        schema = {
            vol.Optional("price_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")
            ),
            vol.Optional("solar_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")
            ),
            vol.Optional("binding_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")
            ),
        }
        candidates = [""] + [a["id"] for a in self._draft["assets"]]
        for charger in self._draft["chargers"]:
            schema[vol.Optional("assign_" + charger["id"])] = vol.In(candidates)
        return vol.Schema(schema)

    async def async_step_verify(self, user_input=None):
        if user_input is not None:
            if user_input.get("confirm") is not True:
                return self.async_show_form(
                    step_id="verify", data_schema=self._verify_schema(),
                    errors={"base": "verification_required"},
                    description_placeholders=self._verification_summary(),
                )
            try:
                cfg = validate_configuration(self._draft)
            except ValueError:
                return self.async_abort(reason="invalid_config")
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=NAME, data={"source": "ui", "configuration": cfg}
            )
        return self.async_show_form(
            step_id="verify", data_schema=self._verify_schema(),
            description_placeholders=self._verification_summary(),
        )

    @staticmethod
    def _verify_schema():
        return vol.Schema({vol.Required("confirm", default=False): bool})

    def _verification_summary(self):
        cfg = self._draft
        ceiling = cfg["controller"].get("max_power_kw")
        limit = (f"{ceiling} kW group ceiling (not field-verified)"
                 if ceiling is not None else "Group power ceiling not yet configured")
        return {"summary": (
            f"{len(cfg['chargers'])} charging points, {len(cfg['assets'])} assets. "
            f"{limit}. New chargers default Active; choose Inactive for monitoring. Use "
            "relevant native "
            "sensor and safe-idle readback."
        )}

    async def async_step_import(self, user_input):
        """Import expert JSON/YAML via native Config Entry, without any wizard."""
        await self.async_set_unique_id(DOMAIN)
        cfg = validate_configuration(user_input)
        expert_format = self.context.get("expert_format", "yaml")
        if expert_format not in ("yaml", "json"):
            raise ValueError("Unsupported expert configuration format")
        entries = self._async_current_entries()
        captured = (expert_format, cfg)
        source_key = f"{DOMAIN}_file_source"
        if not entries:
            self.hass.data[source_key] = captured
            cfg = apply_new_import_defaults(
                {"assets": []}, cfg, site_time_zone=self.hass.config.time_zone,
            )
            return self.async_create_entry(
                title=NAME, data={"source": expert_format, "configuration": cfg}
            )

        entry = entries[0]
        runtime = self.hass.data.get(DOMAIN, {}).get(entry.entry_id)

        def adopt():
            # Read both authorities inside the existing command/settings lock.
            # Initial entry.data can predate years of native Options edits.
            applied = effective_configuration(entry)
            saved = saved_configuration(entry)
            proposed = apply_new_import_defaults(
                saved, cfg, site_time_zone=self.hass.config.time_zone,
            )
            next_data = {"source": expert_format, "configuration": proposed}
            next_options = {
                key: value for key, value in entry.options.items()
                if key not in ("configuration", "pending_configuration")
            }
            if runtime is not None and runtime._file_adoption is not None:
                raise ValueError("FILE_ADOPTION_IN_PROGRESS")
            if entry.data.get("source") in ("yaml", "json"):
                self.hass.data[source_key] = captured
                if runtime is not None:
                    was_verified = runtime.file_source_verified
                    runtime.reconcile_file_source(entry)
                    if was_verified != runtime.file_source_verified:
                        runtime.refresh()
                    else:
                        runtime.notify()
            if proposed["controller"]["id"] != applied["controller"]["id"]:
                raise ValueError("CONTROLLER_ID_IMMUTABLE")
            if entry.data == next_data and entry.options == next_options:
                return self.async_abort(reason="already_configured")
            if (entry.options.get("pending_configuration") is not None
                    and entry.data.get("source") not in ("yaml", "json")
                    and proposed != saved):
                raise ValueError("PENDING_SETTINGS_MUST_BE_RESOLVED_BEFORE_FILE_ADOPTION")
            if (self.hass.config_entries.async_get_entry(entry.entry_id) is not entry
                    or self.hass.data.get(DOMAIN, {}).get(entry.entry_id) is not runtime):
                raise ValueError("STALE_SETTINGS_REFRESH")
            if runtime is not None:
                if not runtime.active or runtime.configuration != applied:
                    raise ValueError("STALE_SETTINGS_REFRESH")
                _assert_safe_expert_import(
                    runtime, proposed,
                    source_changed=entry.data.get("source") != expert_format,
                )
            elif any(charger_is_active(row) for row in (
                    *applied["chargers"], *saved["chargers"], *proposed["chargers"])):
                # An unloaded entry cannot establish idle/readback for a
                # currently applied, pending, or proposed physical owner.
                raise ValueError("EXPERT_IMPORT_REQUIRES_LOADED_VERIFIED_CHARGERS")
            previous_capture = self.hass.data.get(source_key)
            self.hass.data[source_key] = captured
            if runtime is not None:
                runtime._file_adoption = {
                    "previous_data": deepcopy(dict(entry.data)),
                    "previous_options": deepcopy(dict(entry.options)),
                    "candidate_data": deepcopy(next_data),
                    "applying": False,
                }
            try:
                self.hass.config_entries.async_update_entry(
                    entry, data=next_data, options=next_options
                )
            except Exception:
                self.hass.data[source_key] = previous_capture
                if runtime is not None:
                    runtime._file_adoption = None
                    runtime.reconcile_file_source(entry)
                raise
            if runtime is not None:
                runtime.file_source_verified = False
                runtime.executor._grants.clear()
                runtime.notify()
            if runtime is None:
                self.hass.async_create_task(
                    self.hass.config_entries.async_reload(entry.entry_id)
                )
            return self.async_abort(reason="configuration_updated")

        if runtime is None:
            return adopt()
        try:
            async with runtime.executor._lock:
                return adopt()
        finally:
            # A rejected changed file still leaves the original writer
            # responsible for protective STOP, not new admission.
            if not runtime.file_source_verified and runtime._file_adoption is None:
                self.hass.async_create_task(runtime.executor.supervise())


class RobotixMultiChargeOptionsFlow(config_entries.OptionsFlow):
    """UI-owned settings; YAML entries remain read-only until explicit migration."""

    def _current(self):
        return saved_configuration(self.config_entry)

    async def _safe_structural_save(self, configuration):
        """Never change a commissioned physical writer without real idle proof.

        The native Options flow uses the same executor lock / guards as expert
        YAML. A fresh uncommissioned setup may still be edited while offline.
        """
        self._last_config_error = ""
        if self.config_entry.data.get("source") in ("yaml", "json"):
            self._last_config_error = "This configuration is managed by the original YAML/JSON file"
            return None
        try:
            updated = validate_configuration(configuration)
        except ValueError as exc:
            self._last_config_error = str(exc)
            return None

        def same_version():
            return (
                not hasattr(self, "_form_baseline_revision")
                or configuration_revision(self._current())
                == self._form_baseline_revision
            )

        if not same_version():
            self._last_config_error = "Configuration was changed after opening the editor. Reopen the current configuration."
            return None
        runtime = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        from .command_query import commit_ui_configuration_locked
        expected = getattr(self, "_form_baseline_revision", configuration_revision(self._current()))

        async def commit():
            await commit_ui_configuration_locked(
                self.hass, self.config_entry, runtime, updated,
                expected_revision=expected, scope="controller",
                target_id=updated["controller"]["id"],
                action="save", changes={"format": "native_options"},
            )

        try:
            if runtime is None:
                await commit()
            else:
                async with runtime.executor._lock:
                    await commit()
            # Native HA OptionsFlowManager explicitly skips updating options
            # for CREATE_ENTRY with data=None (pinned HA 2026.11.2).
            # A successful flow must not write a second stale candidate.
            return self.async_create_entry(title="", data=None)
        except ValueError as exc:
            self._last_config_error = str(exc)
            return None

    async def async_step_yaml(self, user_input=None):
        """Edit the complete current Config Entry with one native Save.

        Explicit activation changes use the same validated Config Entry.
        """
        cfg = self._current()
        if not hasattr(self, "_form_baseline_revision"):
            self._form_baseline_revision = configuration_revision(cfg)
        errors = {}
        validation_error = ""
        if user_input is not None:
            try:
                document = _parse_editor_yaml(user_input["yaml_text"])
                proposed = apply_new_import_defaults(
                    cfg, validate_configuration(document),
                    site_time_zone=self.hass.config.time_zone,
                    raw_assets=document.get("assets", []),
                )
                if proposed["controller"]["id"] != cfg["controller"]["id"]:
                    raise ValueError("CONTROLLER_ID_IMMUTABLE")
                assert_expert_authority_change(cfg, proposed)
                result = await self._safe_structural_save(proposed)
                if result is not None:
                    return result
                errors["base"] = (
                    "selection_changed"
                    if configuration_revision(self._current())
                    != self._form_baseline_revision else "invalid_config"
                )
                validation_error = getattr(self, "_last_config_error", "") or "Configuration was not saved"
            except (KeyError, ValueError, TypeError) as exc:
                errors["base"] = "invalid_config"
                validation_error = str(exc)
        if validation_error:
            # HA displays the original key if there is no matching translation.
            # Use the actual reason in the error as well as the description,
            # so a cached translation cannot hide the failed field or guard.
            if errors.get("base") == "invalid_config":
                errors["base"] = validation_error[:4096]
            _LOGGER.warning("MultiCharge expert Save rejected: %s", validation_error[:4096])
        return self.async_show_form(
            step_id="yaml", errors=errors,
            data_schema=vol.Schema({
                vol.Required("yaml_text", default=(user_input or {}).get(
                    "yaml_text", json.dumps({**cfg, "chargers": [
                        {k: v for k, v in row.items() if k != "physical_commissioned"}
                        for row in cfg["chargers"]
                    ]}, indent=2),
                )): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
            }),
            description_placeholders={
                "note": "Edit the existing Controller, Chargers, Assets, energy and prices. "
                        "Save updates this same Config Entry; hardware ownership is separate.",
                "validation_error": (
                    "Save failed: " + validation_error if validation_error else ""
                ),
            },
        )

    async def async_step_init(self, user_input=None):
        """Configure is optional after zero-source, one-click installation."""
        if self.config_entry.data.get("source") in ("yaml", "json"):
            return self.async_abort(reason="yaml_managed")
        self._form_baseline_revision = configuration_revision(self._current())
        return self.async_show_menu(
            step_id="init",
            menu_options=["controller", "charger_pick", "asset_pick", "energy",
                          "yaml", "display"],
        )

    async def async_step_energy(self, user_input=None):
        """Optional HA-standard source choices; Energy Dashboard is read-only.

        Import associations once into the same UI-owned Config Entry, without
        depending on the Energy integration during charging or copying its
        statistics as a second system of record.
        """
        cfg = self._current()
        discovered = await _energy_dashboard_defaults(self.hass)
        errors = {}
        if user_input is not None:
            trial = deepcopy(cfg)
            ctl = trial["controller"]
            preset = discovered if user_input.get("use_energy_dashboard") else {}
            for field in ENERGY_ENTITY_FIELDS:
                # Missing optional UI fields are not an instruction to erase a
                # previously selected native source. Explicit empty clears.
                if field not in user_input and field not in preset:
                    continue
                value = user_input.get(field) or preset.get(field)
                if value:
                    ctl[field] = value
                else:
                    ctl.pop(field, None)
            for field in ("solar_source_kind", "grid_power_direction"):
                if field in user_input:
                    ctl[field] = user_input[field]
            result = await self._safe_structural_save(trial)
            if result is not None:
                return result
            errors["base"] = "invalid_config"
        # Existing saved selection is the only default. Energy Dashboard
        # suggestions are intentionally NOT silently imported when the
        # operator leaves its opt-in checkbox unticked.
        chosen = {
            key: cfg["controller"][key] for key in ENERGY_ENTITY_FIELDS
            if cfg["controller"].get(key)
        }
        return self.async_show_form(
            step_id="energy", errors=errors,
            data_schema=vol.Schema({
                vol.Optional("use_energy_dashboard", default=False): bool,
                vol.Required("solar_source_kind", default=cfg["controller"].get(
                    "solar_source_kind", "none")): vol.In({
                        "none": "Monitoring only / not configured",
                        "intervals": "Qualified 15-minute Solar intervals",
                        "grid_export": "Live grid export power (W/kW)",
                        "direct_surplus": "Live available solar surplus power (W/kW)",
                    }),
                vol.Required("grid_power_direction", default=cfg["controller"].get(
                    "grid_power_direction", "import_positive")): vol.In({
                        "import_positive": "Import positive (HA Energy standard)",
                        "export_positive": "Export positive",
                    }),
                **{
                    _optional_native_entity(key, chosen):
                        selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
                    for key in ENERGY_ENTITY_FIELDS
                },
            }),
            description_placeholders={
                "note": (
                    "Choose existing native Home Assistant sensors. "
                    "Use Energy Dashboard imports its configured grid/solar "
                    "live power and current price entity references only when "
                    "opted in. Available suggestions: "
                    + (", ".join(f"{key}: {value}" for key, value in
                                 sorted(discovered.items())) or "none")
                    + ". Home consumption is selected manually, not "
                    "calculated by adding appliance counters. Power W/kW is "
                    "different from Energy Wh/kWh. Live prices are indicative "
                    "and cannot replace future tariff intervals."
                ),
            },
        )

    async def async_step_controller(self, user_input=None):
        """Edit actual site identity, strategy and planning limits in native HA."""
        cfg = self._current()
        current = cfg["controller"]
        errors = {}
        if user_input is not None:
            trial = deepcopy(cfg)
            ctl = trial["controller"]
            for key in ("name", "mode", "max_power_kw"):
                if key in user_input:
                    ctl[key] = user_input[key]
            for key in ("max_parallel", "power_adjustment_interval_minutes"):
                if key not in user_input:
                    continue
                value = user_input[key]
                if (type(value) not in (int, float)
                        or not float(value).is_integer()):
                    errors["base"] = "invalid_config"
                else:
                    # HA NumberSelector returns a float even with step=1.
                    ctl[key] = int(value)
            if user_input.get("phase_limits_a"):
                try:
                    ctl["phase_limits_a"] = _phase_limits(user_input["phase_limits_a"])
                except ValueError:
                    errors["base"] = "invalid_config"
            elif "phase_limits_a" in user_input:
                ctl.pop("phase_limits_a", None)
            if not errors:
                result = await self._safe_structural_save(trial)
                if result is not None:
                    return result
                errors["base"] = "invalid_config"
        schema = {
            vol.Required("name", default=current["name"]): str,
            vol.Required("mode", default=current.get("mode", "Automatic")):
                vol.In(["Automatic", "Solar", "Economy", "Ready By",
                        "Force Charge", "Off"]),
            vol.Required("max_parallel", default=current.get("max_parallel", 1)):
                selector.NumberSelector(selector.NumberSelectorConfig(
                    min=1, max=16, step=1, mode=selector.NumberSelectorMode.BOX,
                )),
            vol.Required("power_adjustment_interval_minutes",
                         default=current.get("power_adjustment_interval_minutes", DEFAULT_POWER_ADJUSTMENT_INTERVAL_MINUTES)):
                selector.NumberSelector(selector.NumberSelectorConfig(
                    min=1, max=1440, step=1, mode=selector.NumberSelectorMode.BOX,
                    unit_of_measurement="min",
                )),
            vol.Optional("phase_limits_a", default=",".join(
                f"{p}:{x}" for p, x in current.get("phase_limits_a", {}).items()
            )): str,
        }
        if current.get("max_power_kw") is not None:
            field = vol.Optional("max_power_kw", default=current["max_power_kw"])
        else:
            field = vol.Optional("max_power_kw")
        schema[field] = selector.NumberSelector(selector.NumberSelectorConfig(
            min=0.01, max=1000, step=0.1, mode=selector.NumberSelectorMode.BOX,
        ))
        return self.async_show_form(
            step_id="controller", data_schema=vol.Schema(schema), errors=errors,
        )

    async def async_step_asset_pick(self, user_input=None):
        """Choose an existing asset by name or add a new one; no ID guessing."""
        rows = self._current()["assets"]
        if user_input is not None:
            target = user_input["selected"]
            self._edit_asset_id = None if target == "__new__" else target
            return await self.async_step_asset()
        choices = {"__new__": "Add chargeable asset"}
        choices.update({row["id"]: row["name"] for row in rows})
        return self.async_show_form(
            step_id="asset_pick",
            data_schema=vol.Schema({vol.Required(
                "selected", default="__new__"): vol.In(choices)}),
        )

    async def async_step_asset(self, user_input=None):
        """Add, edit or delete the selected actual asset in one form."""
        cfg = self._current()
        selected = getattr(self, "_edit_asset_id", None)
        original = next(
            (dict(row) for row in cfg["assets"] if row["id"] == selected), {},
        )
        errors = {}
        if user_input is not None:
            uid = selected or _id(user_input.get("id") or user_input.get("name") or "")
            action = user_input.get("action", "save")
            if (not uid or (action == "delete" and not selected)
                    or (not selected and any(
                        row["id"] == uid for row in cfg["assets"]))):
                errors["base"] = "invalid_config"
            else:
                trial = deepcopy(cfg)
                if action == "delete":
                    trial["assets"] = [
                        row for row in trial["assets"] if row["id"] != uid
                    ]
                else:
                    record = next(
                        (dict(row) for row in trial["assets"] if row["id"] == uid),
                        {"id": uid},
                    )
                    if not user_input.get("name") and not record.get("name"):
                        errors["base"] = "invalid_config"
                    else:
                        for key in ("name", "kind", "soc_entity",
                                    "soc_stale_entity", "capacity_kwh",
                                    "target_soc", "vehicle_control_entity",
                                    "vehicle_current_entity"):
                            if key in user_input:
                                if user_input[key] not in (None, ""):
                                    record[key] = user_input[key]
                                else:
                                    record.pop(key, None)
                        record.setdefault("kind", "car")
                        if not any(row["id"] == uid for row in trial["assets"]):
                            apply_new_asset_defaults(record, site_time_zone=self.hass.config.time_zone)
                            trial["assets"].append(record)
                        else:
                            trial["assets"] = [
                                record if row["id"] == uid else row
                                for row in trial["assets"]
                            ]
                if not errors:
                    result = await self._safe_structural_save(trial)
                    if result is not None:
                        return result
                    errors["base"] = "invalid_config"

        def field(key):
            return (vol.Optional(key, default=original[key])
                    if key in original else vol.Optional(key))

        schema = {
            vol.Required("action", default="save"): vol.In(
                ["save", "delete"] if selected else ["save"]),
            vol.Required("name", default=original.get("name", "")): str,
            vol.Required("kind", default=original.get("kind", "car")):
                vol.In(["car", "bicycle", "motorcycle", "scooter", "other"]),
            field("soc_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")),
            field("soc_stale_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="binary_sensor")),
            field("vehicle_control_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="switch")),
            field("vehicle_current_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="number")),
            field("capacity_kwh"): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.01, max=1000, step=0.1,
                    mode=selector.NumberSelectorMode.BOX)),
            field("target_soc"): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0, max=100, step=1,
                    mode=selector.NumberSelectorMode.BOX)),
        }
        if not selected:
            schema[vol.Optional("id")] = str
        return self.async_show_form(
            step_id="asset", data_schema=vol.Schema(schema), errors=errors,
        )

    async def async_step_charger_pick(self, user_input=None):
        """Choose a real charger by its name or create another."""
        rows = self._current()["chargers"]
        if user_input is not None:
            target = user_input["selected"]
            self._edit_charger_id = None if target == "__new__" else target
            return await self.async_step_charger()
        choices = {"__new__": "Add charger"}
        choices.update({row["id"]: row["name"] for row in rows})
        return self.async_show_form(
            step_id="charger_pick",
            data_schema=vol.Schema({vol.Required(
                "selected", default="__new__"): vol.In(choices)}),
        )

    async def async_step_charger(self, user_input=None):
        """Edit real HA sources without rewriting the electrical controls."""
        cfg = self._current()
        selected = getattr(self, "_edit_charger_id", None)
        original = next(
            (dict(row) for row in cfg["chargers"] if row["id"] == selected), {},
        )
        errors = {}
        if user_input is not None:
            uid = selected or _id(user_input.get("id") or user_input.get("name") or "")
            action = user_input.get("action", "save")
            if (not uid or (action == "delete" and not selected)
                    or (not selected and any(
                        row["id"] == uid for row in cfg["chargers"]))):
                errors["base"] = "invalid_config"
            else:
                trial = deepcopy(cfg)
                if action == "delete":
                    trial["chargers"] = [
                        row for row in trial["chargers"] if row["id"] != uid
                    ]
                else:
                    record = next(
                        (dict(row) for row in trial["chargers"] if row["id"] == uid),
                        {"id": uid},
                    )
                    if not user_input.get("name") and not record.get("name"):
                        errors["base"] = "invalid_config"
                    else:
                        if "control_owner" in user_input:
                            record.pop("physical_commissioned", None)
                        for key in ("name", "kind", "rated_power_kw", "control_owner",
                                    "control_entity", "connected_entity",
                                    "power_entity", "energy_entity",
                                    "current_control_entity",
                                    "current_readback_entity", "phase_count", "voltage_v"):
                            if key in user_input:
                                if user_input[key] not in (None, ""):
                                    record[key] = int(user_input[key]) if key == "phase_count" else user_input[key]
                                else:
                                    record.pop(key, None)
                        record.setdefault("kind", "on_off")
                        if "rated_power_kw" not in record:
                            errors["base"] = "invalid_config"
                        elif not any(row["id"] == uid for row in trial["chargers"]):
                            apply_new_charger_defaults(record)
                            trial["chargers"].append(record)
                        else:
                            trial["chargers"] = [
                                record if row["id"] == uid else row
                                for row in trial["chargers"]
                            ]
                if not errors:
                    result = await self._safe_structural_save(trial)
                    if result is not None:
                        return result
                    errors["base"] = "invalid_config"

        def field(key):
            return (vol.Optional(key, default=original[key])
                    if key in original else vol.Optional(key))

        schema = {
            vol.Required("action", default="save"): vol.In(
                ["save", "delete"] if selected else ["save"]),
            vol.Required("name", default=original.get("name", "")): str,
            vol.Required("kind", default=original.get("kind", "on_off")):
                vol.In(["on_off", "variable_current"]),
            vol.Required("rated_power_kw", default=original.get(
                "rated_power_kw", 3.6)): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.01, max=1000, step=0.1,
                        mode=selector.NumberSelectorMode.BOX)),
            vol.Required("control_owner", default=original.get("control_owner", "multicharge")):
                vol.In(["external", "multicharge"]),
            field("control_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="switch")),
            field("connected_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["binary_sensor", "sensor"])),
            field("power_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")),
            field("energy_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")),
            field("current_control_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="number")),
            field("current_readback_entity"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")),
        }
        # Do not commission missing wiring implicitly while editing other preferences.
        if original.get("kind") == "variable_current":
            schema[field("phase_count")] = vol.In([1, 2, 3])
            schema[field("voltage_v")] = vol.All(vol.Coerce(float), vol.Range(min=200, max=260))
        if not selected:
            schema[vol.Optional("id")] = str
        return self.async_show_form(
            step_id="charger", data_schema=vol.Schema(schema), errors=errors,
        )

    async def async_step_display(self, user_input=None):
        """Optional frontend is a display preference, never a charging control."""
        current = self.config_entry.options.get("enable_ux", True)
        if user_input is not None:
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                options={**self.config_entry.options, "enable_ux": bool(user_input["enable_ux"])},
            )
            return self.async_create_entry(title="", data=None)
        return self.async_show_form(
            step_id="display",
            data_schema=vol.Schema({vol.Required("enable_ux", default=current): bool}),
        )
