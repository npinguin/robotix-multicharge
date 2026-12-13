"""Static package and source-level safety checks; no Home Assistant runtime."""

from __future__ import annotations

import ast
import io
import json
import re
import sys
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "robotix_multicharge"


class PackageTest(unittest.TestCase):
    def test_browser_profile_cleanup_retries_only_observed_race(self):
        import asyncio
        import errno
        from unittest.mock import AsyncMock, patch
        from scripts.qa_browser import keyboard_profile

        async def run_profile():
            async with keyboard_profile() as profile:
                self.assertEqual(profile, "/tmp/mc-keyboard-test")

        with patch("scripts.qa_browser.tempfile.mkdtemp",
                   return_value="/tmp/mc-keyboard-test"), \
             patch("scripts.qa_browser.shutil.rmtree",
                   side_effect=[OSError(errno.ENOTEMPTY, "busy helper"), None]) as remove, \
             patch("scripts.qa_browser.asyncio.sleep", new_callable=AsyncMock) as sleep:
            asyncio.run(run_profile())
            self.assertEqual(remove.call_count, 2)
            sleep.assert_awaited_once_with(.1)

        with patch("scripts.qa_browser.tempfile.mkdtemp",
                   return_value="/tmp/mc-keyboard-test"), \
             patch("scripts.qa_browser.shutil.rmtree",
                   side_effect=PermissionError(errno.EACCES, "denied")) as remove:
            with self.assertRaises(PermissionError):
                asyncio.run(run_profile())
            remove.assert_called_once()

    def test_canonical_functional_specification_keeps_every_approved_journey(self):
        """UC authority lives in docs, not in a long-running PR/issue body."""
        spec = (ROOT / "docs" / "FUNCTIONAL_SPECIFICATION.md").read_text(
            encoding="utf8"
        )
        for prefix, expression, count in (
            ("UC", r"^### UC(\d{2}) —", 29),
            ("FLEX", r"^\| FLEX-(\d{2}) \|", 20),
            ("FORECAST", r"^\| FORECAST-(\d{2}) \|", 12),
            ("UI-OWNER", r"^\| UI-OWNER-(\d{2}) \|", 10),
        ):
            indices = [int(x) for x in re.findall(expression, spec, re.M)]
            self.assertEqual(
                indices, list(range(1, count + 1)),
                f"{prefix}: every approved use case must remain traceable",
            )
        for block in re.split(r"(?=^### UC\d{2} —)", spec, flags=re.M)[1:]:
            for label in (
                "Persona / eigenaar", "GIVEN", "WHEN", "THEN",
                "Negatief / fail-closed", "Bewijs",
            ):
                self.assertIn(label, block)
        for path in ("README.md", "docs/ARCHITECTURE.md",
                     "docs/INTERFACES.md"):
            self.assertIn(
                "FUNCTIONAL_SPECIFICATION.md",
                (ROOT / path).read_text(encoding="utf8"),
                f"{path} must point to the single canonical UC authority",
            )

    def test_standalone_product_boundary(self):
        """Guard native runtime independence and public repository references."""
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf8"))
        self.assertEqual(manifest["dependencies"], [])
        self.assertEqual(manifest["requirements"], [])
        self.assertLessEqual(set(manifest["after_dependencies"]),
                             {"energy", "frontend", "http", "recorder"})
        for path in COMPONENT.rglob("*.py"):
            syntax = ast.parse(path.read_text(encoding="utf8"))
            for node in ast.walk(syntax):
                modules = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                           else [node.module or ""] if isinstance(node, ast.ImportFrom)
                           and node.level == 0 else [])
                for module in modules:
                    root = module.split(".", 1)[0]
                    # The only non-stdlib libraries are supplied by Home Assistant.
                    native = {"homeassistant", "aiohttp", "voluptuous", "yaml"}
                    own = (module == "custom_components.robotix_multicharge"
                           or module.startswith("custom_components.robotix_multicharge."))
                    self.assertTrue(
                        own or root in sys.stdlib_module_names or root in native,
                        f"{path.name}:{node.lineno}: unsupported runtime import {module}",
                    )
        # This product's own repository and explicitly reviewed public upstream
        # projects are the only repository references in its public documents.
        public_repositories = {"npinguin/robotix-multicharge",
                               "jonasbkarlsson/ev_smart_charging"}
        for path in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md")),
                     ROOT / "release" / "TEST_REQUEST.json"]:
            source = path.read_text(encoding="utf8")
            for repo in re.findall(r"https://github[.]com/([\w.-]+/[\w.-]+)", source):
                self.assertIn(repo, public_repositories, path.name)

    def test_distribution_retains_original_and_vendor_license(self):
        from scripts.dev import archive_bytes

        content = archive_bytes()
        self.assertEqual(content, archive_bytes())
        with ZipFile(io.BytesIO(content)) as archive:
            prefix = "custom_components/robotix_multicharge/"
            vendor_notice = prefix + "frontend/vendor/apexcharts-license.js"
            self.assertEqual(archive.read("LICENSE"), (ROOT / "LICENSE").read_bytes())
            self.assertEqual(archive.read(vendor_notice), (ROOT / vendor_notice).read_bytes())
            brand_icon = prefix + "brand/icon.png"
            self.assertEqual(archive.read(brand_icon), (ROOT / brand_icon).read_bytes())
            self.assertTrue(all(name == "LICENSE" or name.startswith(prefix)
                                for name in archive.namelist()))

    def test_manifest_key_order_for_hassfest(self):
        text = (COMPONENT / "manifest.json").read_text(encoding="utf8")
        obj = json.loads(text)
        self.assertEqual(
            list(obj), ["domain", "name", *sorted(set(obj) - {"domain", "name"})]
        )

    def test_local_robotix_brand_is_packaged_as_real_pngs(self):
        """HA 2026.3+ and Marketplace use native local integration branding."""
        for name, size in (("icon.png", 256), ("icon@2x.png", 512),
                           ("logo.png", 256), ("logo@2x.png", 512)):
            path = COMPONENT / "brand" / name
            payload = path.read_bytes()
            with self.subTest(asset=name):
                self.assertEqual(payload[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(payload[12:16], b"IHDR")
                width = int.from_bytes(payload[16:20], "big")
                height = int.from_bytes(payload[20:24], "big")
                self.assertGreaterEqual(width, size)
                self.assertGreaterEqual(height, size)

    def test_native_setup_translation_contract(self):
        """Translation data is an artifact contract; the native flow tests own behavior."""
        for language in ("en", "nl", "fr", "da", "nb", "sv", "de", "es"):
            t = json.loads((COMPONENT / "translations" / (language + ".json")).read_text(
                encoding="utf8"
            ))
            for step in ("charger_details", "charger_electrical"):
                self.assertTrue(t["config"]["step"][step]["title"])
                self.assertTrue(t["config"]["step"][step]["description"])
            self.assertEqual(
                set(t["config"]["step"]["charger"]["data"]),
                {"action", "name", "control_entity", "configure_details", "add_another"}
            )

    def test_frontend_registration_uses_manifest_version(self):
        from tempfile import TemporaryDirectory
        from shutil import copy2
        from scripts.dev import frontend_bytes

        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf8"))
        rendered = frontend_bytes()
        self.assertIn(('const MC_FRONTEND_VERSION="' + manifest["version"] + '";').encode(), rendered)
        self.assertNotIn(b"__MC_MANIFEST_VERSION__", rendered)
        with TemporaryDirectory() as directory:
            component = Path(directory)
            (component / "frontend").mkdir()
            copy2(COMPONENT / "const.py", component / "const.py")
            script = component / "frontend" / "robotix-multicharge.js"
            copy2(COMPONENT / "frontend" / script.name, script)
            # Changing ONLY the manifest must change the served version.
            (component / "manifest.json").write_text(json.dumps({**manifest, "version": "99.2.3"}))
            changed = frontend_bytes(component)
            self.assertEqual(changed, rendered.replace(
                ('const MC_FRONTEND_VERSION="' + manifest["version"] + '";').encode(),
                b'const MC_FRONTEND_VERSION="99.2.3";', 1))
            script.write_bytes(script.read_bytes().replace(b"__MC_MANIFEST_VERSION__", b'"0.0.0"'))
            with self.assertRaisesRegex(ValueError, "exactly one"):
                frontend_bytes(component)

    def test_test_request_preflight_rejects_version_and_rollback_drift(self):
        from copy import deepcopy
        from scripts.dev import identity, test_request, validate_test_request

        manifest = identity()
        request = test_request()
        for change in (
                {"expected_tag": "v0.0.0"}, {"qualification_level": "BASIC_TEST"},
                {"distribution": "private"}, {"status": "HOLD"}, {"precompile": True},
                {"qualification_ha_version": "latest"}, {"qualification_ha_version": "2026.12.0b1"},
                {"rollback_evidence": {**request["rollback_evidence"], "sha256": "unknown"}},
                {"rollback_evidence": {**request["rollback_evidence"], "source_sha": "unknown"}},
                {"rollback_evidence": {**request["rollback_evidence"], "artifact": "other.zip"}},
                {"rollback_evidence": {**request["rollback_evidence"],
                    "tag": request["expected_tag"],
                    "artifact": "robotix_multicharge-" + manifest["version"] + ".zip"}},
        ):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    validate_test_request(manifest, {**deepcopy(request), **change})

    def test_rollback_source_rejects_moved_or_missing_git_tag(self):
        from scripts.dev import test_request, verify_rollback_source

        rollback = test_request()["rollback_evidence"]
        sha, ref = rollback["source_sha"], "refs/tags/" + rollback["tag"]
        verify_rollback_source(rollback, f"{sha}\t{ref}\n")
        verify_rollback_source(rollback, f"{'a' * 40}\t{ref}\n{sha}\t{ref}^{{}}\n")
        for refs in ("", f"{'0' * 40}\t{ref}\n", f"{sha}\t{ref}^{{}}\n",
                     f"{sha}\t{ref}\n{'0' * 40}\t{ref}^{{}}\n"):
            with self.subTest(refs=refs):
                with self.assertRaises(ValueError):
                    verify_rollback_source(rollback, refs)

    def test_manifest_is_standalone(self):
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from scripts import dev

        m = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf8"))
        self.assertEqual(m["domain"], "robotix_multicharge")
        self.assertTrue(m["config_flow"])
        self.assertEqual(dev.identity(), m)
        # Packaging rejects foreign requirements/order dependencies directly.
        with TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            with patch.object(dev, "MANIFEST", path):
                for invalid in (
                    {"dependencies": ["other_integration"]},
                    {"requirements": ["other-package==1.0"]},
                    {"after_dependencies": ["other_integration"]},
                ):
                    with self.subTest(invalid=invalid):
                        path.write_text(json.dumps({**m, **invalid}), encoding="utf8")
                        with self.assertRaisesRegex(ValueError, "standalone|ordering"):
                            dev.archive_bytes()

    def test_translation_source_consistency(self):
        self.assertEqual(
            json.loads((COMPONENT / "strings.json").read_text(encoding="utf8")),
            json.loads((COMPONENT / "translations/en.json").read_text(encoding="utf8")),
        )

    def test_eight_locales_preserve_all_native_entity_keys(self):
        reference = json.loads((COMPONENT / "strings.json").read_text(encoding="utf8"))
        for lang in ("en", "nl", "fr", "da", "nb", "sv", "de", "es"):
            with self.subTest(language=lang):
                translated = json.loads(
                    (COMPONENT / "translations" / (lang + ".json")).read_text(
                        encoding="utf8"
                    )
                )
                for platform, entities in reference["entity"].items():
                    self.assertEqual(
                        set(entities), set(translated["entity"][platform])
                    )
                    for uid, original in entities.items():
                        item = translated["entity"][platform][uid]
                        self.assertTrue(item.get("name"))
                        self.assertEqual(
                            set(original.get("state", {})),
                            set(item.get("state", {}))
                        )
                        self.assertTrue(all(item.get("state", {}).values()))
                self.assertEqual(
                    translated["entity"]["select"]["kind"]["state"].keys(),
                    reference["entity"]["select"]["kind"]["state"].keys()
                )

    def test_one_physical_writer_no_bypass_in_setup_sensors_or_gui(self):
        for name in ("__init__.py", "sensor.py", "config_flow.py", "runtime.py",
                     "command_query.py"):
            source = (COMPONENT / name).read_text(encoding="utf8")
            self.assertNotIn("services.async_call(", source)
        evidence = (COMPONENT / "source_evidence.py").read_text(encoding="utf8")
        self.assertEqual(evidence.count("services.async_call("), 1)
        self.assertIn('"nordpool", "get_prices_for_date",', evidence)
        self.assertIn("blocking=True, return_response=True", evidence)
        executor = (COMPONENT / "execution.py").read_text(encoding="utf8")
        self.assertIn("services.async_call(", executor)
        # Architecture policy, not an assertion about command syntax.
        frontend = (COMPONENT / "frontend" / "robotix-multicharge.js").read_text(encoding="utf8")
        self.assertNotIn('this._hass.callService("switch"', frontend)
        self.assertNotIn("c.current_control_entity", frontend)
        self.assertNotIn(".innerHTML", frontend)

    def test_logical_devices_not_reparented(self):
        source = (COMPONENT / "sensor.py").read_text(encoding="utf8")
        self.assertNotIn("via_device", source)

    def test_no_fourth_forecast_or_session_device(self):
        """HA entities attach to existing Controller, Charger or Asset."""
        platforms = (
            "sensor.py", "binary_sensor.py", "button.py", "select.py",
            "number.py", "datetime.py", "text.py",
        )
        for filename in platforms:
            source = (COMPONENT / filename).read_text(encoding="utf8")
            self.assertNotIn("via_device", source)
            self.assertNotIn('f"session/', source)
            self.assertNotIn('f"forecast/', source)
            self.assertIn('"identifiers"', source)

    def test_no_legacy_setup_or_alias_entities(self):
        source = (COMPONENT / "sensor.py").read_text(encoding="utf8")
        self.assertIn(":readiness", source)
        self.assertNotIn("Setup status", source)
        self.assertNotIn(":setup", source)
        for name in ("legacy_", "evsc_", "vehicle_bridge"):
            self.assertNotIn(name, source)

    def test_canonical_charging_product_vocabulary(self):
        """Keep obsolete product vocabulary out of owned docs and shipped text."""
        files = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
        files += sorted((ROOT / "scripts").glob("*.py"))
        files += [
            p for p in COMPONENT.rglob("*")
            if p.is_file() and p.suffix in {".py", ".json", ".yaml", ".js"}
            and "vendor" not in p.relative_to(COMPONENT).parts
        ]
        for path in files:
            with self.subTest(path=path.relative_to(ROOT)):
                self.assertIsNone(
                    re.search(r"(?i)\b(?:EVSEs?|EVSCs?)\b|\b(?:evse|evsc)_",
                              path.read_text(encoding="utf8")),
                    "Use the canonical charging product terminology",
                )

    def test_no_legacy_runtime_import(self):
        for path in COMPONENT.glob("*.py"):
            self.assertNotIn("ev_" + "smart_charging", path.read_text(encoding="utf8"))


if __name__ == "__main__":
    unittest.main()
