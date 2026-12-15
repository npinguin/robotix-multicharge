#!/usr/bin/env python3
"""Real headless Chromium D0–D4 UI checks, with source-backed fake HA inputs.

This verifies browser DOM, responsive width, keyboard-native disclosure and
read-only roles. It does NOT claim an installed HA or physical Charger test.
"""
from __future__ import annotations

from html import unescape
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlencode
import asyncio
import errno
from contextlib import asynccontextmanager
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "tests" / "fixtures" / "browser_shell.html"
PROOF = ROOT / "dist" / "ux-browser-proof"

# Deliberately bounded real Chromium process count. All five count/role
# families, three actual viewport sizes and light/dark are represented.
CASES = [
    (390, 0, "admin", "overview", False),
    (390, 1, "admin", "asset", False),
    (390, 1, "resident", "asset", True),
    (390, 4, "admin", "charger", True),
    (390, 2, "resident", "charger", False),
    (1024, 4, "admin", "asset", False),
    (1024, 4, "admin", "overview", False),
    (1024, 2, "resident", "asset", True),
    (390, 2, "admin", "plan", False),
    (1024, 10, "admin", "plan", True),
    (1600, 2, "resident", "plan", False),
    (1600, 10, "resident", "overview", True),
    (1600, 10, "admin", "charger", False),
    (1600, 4, "admin", "overview", False),
    (1600, 1, "resident", "charger", True),
    (390, 1, "admin", "locale", False),
    (1024, 1, "resident", "locale", True),
    (390, 4, "admin", "finance", False),
    (1024, 4, "resident", "finance", True),
    (390, 4, "admin", "depth", False),
    (1024, 4, "resident", "depth", True),
    (1600, 4, "admin", "depth", False),
    *((width, 2, "admin", "omnidevice", False) for width in (320, 375, 390, 768, 1024, 1280, 1920)),
]


def chrome_path():
    for binary in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if found := shutil.which(binary):
            return found
    raise RuntimeError("Real Chromium not installed; browser acceptance cannot PASS")


def run_case(chrome: str, base_url: str, size: int, count: int, role: str, view: str, dark: bool, *, metrics_tag=None, upgrade_tag=None, lazy_vendor=False, native_panel=False):
    params = {"width": size, "count": count, "role": role, "view": view, "metrics": "1" if metrics_tag else "0"}
    if upgrade_tag:
        params["upgrade_tag"] = upgrade_tag
    if lazy_vendor:
        params["lazy_vendor"] = "1"
    if native_panel:
        params["native_panel"] = "1"
    query = urlencode(params)
    url = base_url + "/tests/fixtures/browser_shell.html?" + query
    label = f"{size}px_{count}chargers_{role}_{view}_{'dark' if dark else 'light'}"
    if metrics_tag:
        label += f"_{metrics_tag}_metrics"
    if upgrade_tag:
        label += f"_{upgrade_tag}_upgrade"
    if native_panel:
        label += "_native_panel"
    PROOF.mkdir(parents=True, exist_ok=True)
    screenshot = PROOF / (label + ".png")
    args = [
        chrome, "--headless=new", "--no-sandbox", "--disable-gpu",
        "--disable-dev-shm-usage", "--no-first-run", "--no-default-browser-check",
        "--hide-scrollbars", "--force-device-scale-factor=1",
        f"--window-size={max(500,size)},900", "--virtual-time-budget="+("8000" if view == "omnidevice" else "3500"),
        f"--screenshot={screenshot}", "--dump-dom",
    ]
    if dark:
        args.append("--force-dark-mode")
    args.append(url)
    proc = subprocess.run(args, capture_output=True, text=True, timeout=55)
    match = re.search(r'<pre id="smoke-result">([^<]+)</pre>', proc.stdout)
    if proc.returncode != 0 or not match:
        raise AssertionError(f"{label}: browser process failed ({proc.returncode}): "
                             + proc.stderr[-600:] + proc.stdout[-400:])
    row = json.loads(unescape(match.group(1)))
    if row.get("fatal"):
        raise AssertionError(f"{label}: {row['fatal']}\n{row.get('stack') or ''}")
    if not row.get("render"):
        raise AssertionError(f"{label}: bundled custom card did not render")
    expected_tabs = ["Overview", "Charging Plan", "Chargeable Assets", "Chargers"]
    if not (metrics_tag and base_url.endswith("/ux-prior")
            and tuple(map(int, metrics_tag.lstrip("v").split("."))) < (0, 1, 30)):
        expected_tabs.append("Finance & Consumption")
    expected_tabs.append("Settings")
    if row["tabs"] != expected_tabs:
        raise AssertionError(f"{label}: tab UX drift: {row['tabs']}")
    if row["documentWidth"] > row["viewport"] + 3:
        raise AssertionError(f"{label}: horizontal page overflow: {row}")
    if (row["viewport"], row["viewportHeight"]) != (size, {320: 640, 375: 812, 390: 844, 768: 1024, 1024: 768, 1280: 900, 1600: 900, 1920: 1080}[size]):
        raise AssertionError(f"{label}: requested viewport not actually honored: {row}")
    if row["dark"] != dark:
        raise AssertionError(f"{label}: requested color scheme not actually honored: {row}")
    if metrics_tag:
        if not base_url.endswith("/ux-prior") and row.get("chartIsolation") is not True:
            raise AssertionError(f"{label}: foreign chart globals changed: {row}")
        if row["apexHosts"] < 1 or row["apexLive"] != row["apexHosts"]:
            raise AssertionError(f"{label}: measured chart hosts did not render: {row}")
        print(f"BROWSER EXACT ARTIFACT METRICS {metrics_tag}: {row}")
        return row
    if view == "locale":
        if row.get("localeProof") != ["en", "nl", "fr", "da", "nb", "sv", "de", "es"] or not row.get("noWrites"):
            raise AssertionError(f"{label}: six-view multilingual journey failed: {row}")
        print(f"BROWSER PASS {label}: six tabs and read-only navigation in eight locales")
        return
    if view == "finance":
        if not all(row.get(key) is True for key in ("period", "history", "noWrites", "contained", "hourlyChart", "ownerChart", "year", "custom")):
            raise AssertionError(f"{label}: finance chart, owner filter, session journey or layout failed: {row}")
        if not screenshot.is_file() or screenshot.stat().st_size == 0:
            raise AssertionError(f"{label}: finance screenshot missing")
        print(f"BROWSER PASS {label}: independent finance period, session evidence and permissions")
        return
    if view == "depth":
        required = ("basic", "advanced", "advancedPlan", "expertPlan", "expertYaml",
                    "expertOwner", "authorized", "basicAgain", "persisted", "noWrites")
        if not all(row.get(key) is True for key in required):
            raise AssertionError(f"{label}: detail-level or permission regression: {row}")
        print(f"BROWSER PASS {label}: three presentation depths, owner access, persistence and permissions")
        return
    if view == "setup":
        required = ("observed", "visibleSetup", "prefilled", "progressive", "noWrite",
                    "reviewed", "denied", "active", "ordinarySetup")
        if not all(row.get(key) is True for key in required):
            raise AssertionError(f"{label}: setup/activation/session journey failed: {row}")
        if not screenshot.is_file() or screenshot.stat().st_size == 0:
            raise AssertionError(f"{label}: charger setup screenshot missing")
        print(f"BROWSER PASS {label}: reviewed native setup, observed session, busy refusal and retry")
        return
    if view == "manual":
        required = ("direct", "adjusted", "opensWithoutWrite", "bounded", "active", "sameControl", "stopped", "automatic", "denied", "cancelled", "liveDraft", "capabilityRecovery", "alternativeReady")
        if not all(row.get(key) is True for key in required):
            raise AssertionError(f"{label}: manual resident journey failed: {row}")
        if upgrade_tag and row.get("upgradeVersion") is not True:
            raise AssertionError(f"{label}: predecessor element still owns upgraded native panel: {row}")
        if not screenshot.is_file() or screenshot.stat().st_size == 0:
            raise AssertionError(f"{label}: manual charging screenshot missing")
        print(f"BROWSER PASS {label}: Start/Stop/Auto, bounded request, owner parity and denied budget")
        return
    if view == "omnidevice":
        expected = [f"{level}:{tab}" for level in ("Basic", "Advanced", "Expert") for tab in expected_tabs]
        if (row.get("proof") != expected or not 1 <= row.get("maxDepth", 99) <= 3
                or not all(row.get(key) is True for key in (
                    "primaryVisible", "retained", "rotated", "restored",
                    "navigationRetained", "cancelled", "rejected", "saved",
                    "filterApplied", "chartAnnotations"))
                or row.get("commands") != 0):
            raise AssertionError(f"{label}: responsive six-tab/depth/guarded editing failed: {row}")
        print(f"BROWSER PASS {label}: 18 view/depth combinations, maximum native fold depth {row['maxDepth']}, visible daily actions, rotation and guarded edit")
        return
    if view == "goal":
        required = ("initial", "compact", "actionable", "allDays", "noImplicitWrite",
                    "saved", "reopened", "shared", "variants")
        if not all(row.get(key) is True for key in required):
            raise AssertionError(f"{label}: resident outcome/schedule journey failed: {row}")
        if not screenshot.is_file() or screenshot.stat().st_size == 0:
            raise AssertionError(f"{label}: resident outcome screenshot missing")
        print(f"BROWSER PASS {label}: goal metrics, real-shaped timeline, compact schedule, one Save/readback")
        return
    if view == "edit":
        required = ("focused", "inputRetained", "backgroundSaved",
                    "dirtyRetained", "rejectedRetained", "explicitRepaint")
        if not all(row.get(key) is True for key in required):
            raise AssertionError(f"{label}: an edit was auto-closed or lost: {row}")
        if row.get("backendResponses", 0) < 2:
            raise AssertionError(f"{label}: 350ms background update not exercised: {row}")
        if not screenshot.is_file() or screenshot.stat().st_size == 0:
            raise AssertionError(f"{label}: browser edit screenshot missing")
        print(f"BROWSER PASS {label}: active and dirty input survives HA + "
              "late source requests, rejected save, 350ms refresh")
        return
    if view == "yaml":
        required = ("textareaOpen", "saveAvailable", "draftRetained",
                    "savedConfirmed", "cancelled")
        if not all(row.get(key) is True for key in required):
            raise AssertionError(f"{label}: YAML review/save/regression failed: {row}")
        if row.get("backendResponses", 0) < 2:
            raise AssertionError(f"{label}: HA refresh did not occur: {row}")
        if not screenshot.is_file() or screenshot.stat().st_size == 0:
            raise AssertionError(f"{label}: YAML screenshot missing")
        print(f"BROWSER PASS {label}: direct YAML Save/readback, "
              "350ms refresh and explicit Cancel")
        return
    if view in ("overview", "asset", "charger") and not all(row.get(key) is True for key in ("equalCardRows", "balancedActions", "orderedActions", "stableFoldWidth")):
        raise AssertionError(f"{label}: topic card geometry or action hierarchy failed: {row}")
    if view in ("asset", "charger"):
        if row["cards"] != count:
            raise AssertionError(f"{label}: object count drift: {row}")
        if count and (not row["folds"] or not row["firstFoldClosed"]
                      or not row["technicalReadable"]):
            raise AssertionError(f"{label}: inaccessible or missing owner fold: {row}")
    if view == "asset" and count:
        if row["goalEditable"] != (role == "admin"):
            raise AssertionError(f"{label}: novice goal or resident auth drift: {row}")
    if view == "overview":
        if (not row["siteFirst"] or not row["siteDetailsLocal"] or not row["overviewGrid"] or row["quickSelectors"] != 0
                or row["assetAssignmentActions"] != (count if role == "admin" else 0)
                or not row["navigationReset"] or not row["financeCompact"] or not row["visibleSafety"]
                or not row["runtimeEvidence"]):
            raise AssertionError(f"{label}: site-first asset assignment hierarchy lost: {row}")
    if view == "charger":
        if row["quickSelectors"] != 0 or row["assignmentEdits"] != (count if role == "admin" else 0):
            raise AssertionError(f"{label}: compact assignment or native permission drift: {row}")
    if view == "plan" and count:
        if row.get("chartIsolation") is not True or (upgrade_tag and row.get("upgradeVersion") is not True):
            raise AssertionError(f"{label}: foreign chart coexistence or upgrade failed: {row}")
        # Two Chargers have source-qualified plan data; the remaining
        # lanes must not manufacture charts or measurements.
        if not row["chartLifecycle"] or row["defaultChartHosts"] > row["foldedChartHosts"]:
            raise AssertionError(f"{label}: compact chart lifecycle/host reduction failed: {row}")
        print(f"BROWSER CHART HOSTS {label}: default={row['defaultChartHosts']}, expanded={row['foldedChartHosts']}, cleanup={row['chartLifecycle']}")
        if row["apexHosts"] < 1 or row["apexLive"] != row["apexHosts"]:
            raise AssertionError(f"{label}: all source-qualified local ApexCharts must render: {row}")
        if row.get("apexErrors"):
            raise AssertionError(f"{label}: a real browser ApexCharts error occurred: {row}")
        if not all(row.get(key) for key in ("legendContained", "legendToggle", "priceAndForecast", "sameRange", "forecastVisible", "pixelAligned")):
            raise AssertionError(f"{label}: price/forecast legend layout or interaction lost: {row}")
    if row["commandButtons"]:
        raise AssertionError(f"{label}: uncommissioned external Charger shows physical writes")
    if not screenshot.is_file() or screenshot.stat().st_size == 0:
        raise AssertionError(f"{label}: browser screenshot missing")
    print(f"BROWSER PASS {label}: {row['cards']} objects, "
          f"{row['folds']} folds, {row['viewport']}px, {row['role']}")


class QuietFiles(SimpleHTTPRequestHandler):
    def do_GET(self):
        target = Path(self.translate_path(self.path))
        if (target.name == "robotix-multicharge.js" and target.parent.name == "frontend"
                and target.parent.parent.name == "robotix_multicharge"):
            # Serve production-rendered bytes from the exact artifact.
            if __package__:
                from .dev import frontend_bytes
            else:
                from dev import frontend_bytes
            component = target.parent.parent
            predecessor = (component.parents[1] == Path(self.directory) / "ux-prior")
            data = frontend_bytes(component, predecessor=predecessor)
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()

    def translate_path(self, path):
        if path.split("?", 1)[0] == "/robotix_multicharge/frontend/brand/icon.png":
            root = Path(self.directory)
            if not (root / "custom_components").is_dir():
                root = root / "ux-candidate"
            return str(root / "custom_components" / "robotix_multicharge" / "brand" / "icon.png")
        if path.split("?", 1)[0] == "/robotix_multicharge/frontend/vendor/apexcharts.min.js":
            root = Path(self.directory)
            if not (root / "custom_components").is_dir():
                root = root / "ux-candidate"
            return str(root / "custom_components" / "robotix_multicharge" / "frontend" / "vendor" / "apexcharts.min.js")
        return super().translate_path(path)

    def log_message(self, format, *args):
        pass


def compare_frontend_metrics(prior, candidate, work, prior_tag, candidate_tag):
    """Same bounded fixture/Chromium for the two checksum-verified bundles."""
    for name, source in (("ux-prior", prior), ("ux-candidate", candidate)):
        dest = work / name
        shutil.copytree(source / "custom_components", dest / "custom_components",
                        ignore=shutil.ignore_patterns("__pycache__"))
        fixtures = dest / "tests" / "fixtures"
        fixtures.mkdir(parents=True)
        for filename in ("browser_shell.html", "browser_smoke.html"):
            shutil.copy2(PAGE.parent / filename, fixtures / filename)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietFiles, directory=str(work)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        chrome = chrome_path()
        old = run_case(chrome, base + "/ux-prior", 1024, 10, "admin", "plan", False,
                       metrics_tag=prior_tag)
        new = run_case(chrome, base + "/ux-candidate", 1024, 10, "admin", "plan", False,
                       metrics_tag=candidate_tag)
        # Count real mounted charts and requested history; virtual-time browser
        # timings are observations, not claims of physical HA/Recorder latency.
        # Field UX: owner summaries remain present, but detail charts mount
        # only on deliberate disclosure. The main chart remains unchanged.
        assert len(new["laneCharts"]) == 10, new
        assert all(row["hosts"] == 0 for row in new["laneCharts"]), new
        assert new["siteCharts"] == 1, new
        assert new["apexHosts"] == 1, new
        # Full browser plan cases open, close and reopen all qualified lanes
        # for actual SVG and aligned-axis proof; this compares default hosts.
        assert new["historyRequests"] <= old["historyRequests"], (old, new)
        assert new["planRequests"] <= old["planRequests"], (old, new)
        # Both artifacts see the same 250ms simulated Recorder response.
        # This is a controlled browser-path comparison, not site latency.
        assert new["firstLiveMs"] is not None and old["firstLiveMs"] is not None, (old, new)
        # v0.1.29 already separates live and delayed history reads. Requiring
        # another fixed 100 ms improvement on each release is not a valid
        # regression condition. Prove the causal non-blocking behavior directly.
        assert new["firstLiveBeforeHistory"] is True, (old, new)
        # Virtual-clock milliseconds are diagnostic only. The causal check
        # above proves that deferred history cannot block the live view.
        print("Exact predecessor/candidate Chromium chart host and query comparison PASS")
        run_case(chrome, base + "/ux-candidate", 1024, 2, "admin", "manual", False,
                 upgrade_tag=candidate_tag)
        print("Exact predecessor registered before candidate native panel: Start/Stop/Auto PASS")
        run_case(chrome, base + "/ux-candidate", 1024, 2, "admin", "plan", False,
                 upgrade_tag=candidate_tag, lazy_vendor=True)
        print("Exact predecessor chart globals coexist with the lazy-loaded candidate native plan: PASS")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@asynccontextmanager
async def keyboard_profile():
    """Chrome helpers can finish writing after the parent has exited."""
    profile = tempfile.mkdtemp(prefix="mc-keyboard-")
    try:
        yield profile
    finally:
        # Retry only the observed transient cleanup race, never a journey
        # assertion or an unrelated filesystem/permission error.
        for attempt in range(20):
            try:
                shutil.rmtree(profile)
                break
            except FileNotFoundError:
                if Path(profile).exists():
                    raise
                break
            except OSError as exc:
                if exc.errno != errno.ENOTEMPTY or attempt == 19:
                    raise
                await asyncio.sleep(.1)


async def verify_keyboard(chrome, base):
    """One trusted Chromium key sequence; no synthetic KeyboardEvent or new framework."""
    # aiohttp is already supplied by the pinned Home Assistant qualification.
    from aiohttp import ClientSession, ClientTimeout
    async with keyboard_profile() as profile:
        process = subprocess.Popen([
            chrome, "--headless=new", "--no-sandbox", "--disable-gpu",
            "--disable-dev-shm-usage", "--no-first-run",
            "--remote-debugging-port=0", f"--user-data-dir={profile}",
            base + "/tests/fixtures/browser_smoke.html?count=1&role=admin&view=charger&native_panel=1",
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            port_file = Path(profile) / "DevToolsActivePort"
            for _ in range(100):
                if port_file.exists():
                    break
                await asyncio.sleep(.1)
            assert port_file.exists(), "Chromium keyboard session did not start"
            port = port_file.read_text().splitlines()[0]
            async with ClientSession(timeout=ClientTimeout(total=15)) as session:
                async with session.get(f"http://127.0.0.1:{port}/json/list") as response:
                    target = next(item for item in await response.json()
                                  if item["type"] == "page" and "browser_smoke.html" in item["url"])
                async with session.ws_connect(target["webSocketDebuggerUrl"]) as ws:
                    serial = 0

                    async def cdp(method, **params):
                        nonlocal serial
                        serial += 1
                        await ws.send_json({"id": serial, "method": method, "params": params})
                        while True:
                            result = await ws.receive_json(timeout=10)
                            if result.get("id") == serial:
                                assert "error" not in result, result
                                return result["result"]

                    async def evaluate(expression):
                        result = await cdp("Runtime.evaluate", expression=expression, returnByValue=True)
                        assert "exceptionDetails" not in result, result
                        return result["result"].get("value")

                    for _ in range(100):
                        if await evaluate('Boolean(document.getElementById("smoke-result")?.textContent)'):
                            break
                        await asyncio.sleep(.1)
                    report = await evaluate('JSON.parse(document.getElementById("smoke-result").textContent)')
                    assert report.get("render") and not report.get("fatal"), report
                    panel = 'document.querySelector("robotix-multicharge-panel")'
                    card = panel + '._card'
                    root = card + '.shadowRoot'
                    menu = panel + '.shadowRoot.querySelector(".ha-menu")'
                    await evaluate(
                        'window.mcMenuEvents=0;document.addEventListener("hass-toggle-menu",'
                        'event=>{if(event.composed&&event.bubbles)window.mcMenuEvents++;});true')
                    # Observe the actual decoded image in this existing real-time
                    # browser session, not in every virtual-time task fixture.
                    brand = root + '.querySelector(".heading-brand img")'
                    image_loaded = f"Boolean({brand}?.complete && {brand}.naturalWidth > 0)"
                    for _ in range(100):
                        if await evaluate(image_loaded):
                            break
                        await asyncio.sleep(.1)
                    assert await evaluate(image_loaded), "Bundled Robotix.be icon did not load"
                    # Exercise the actual panel host inputs, including the
                    # negative sidebar ownership policies, in the same browser.
                    await evaluate(f'window.mcHost={panel}.hass;{panel}.narrow=false;'
                                   f'{panel}.hass={{...window.mcHost,dockedSidebar:"always_hidden"}};true')
                    assert not await evaluate(f'{menu}.hidden')
                    await evaluate(f'{panel}.narrow=true;'
                                   f'{panel}.hass={{...window.mcHost,kioskMode:true}};true')
                    assert await evaluate(f'{menu}.hidden')
                    await evaluate(f'{panel}.hass={{...window.mcHost,auth:{{external:{{config:{{hasSidebar:true}}}}}}}};true')
                    assert await evaluate(f'{menu}.hidden')
                    await evaluate(f'{panel}.hass=window.mcHost;true')
                    # All seven viewport widths for the native menu; retain
                    # the original complete disclosure journey at three classes.
                    for width, height in ((320, 640), (375, 812), (390, 844),
                                          (768, 1024), (1024, 768), (1280, 900),
                                          (1920, 1080)):
                        await cdp("Emulation.setDeviceMetricsOverride", width=width, height=height,
                                  deviceScaleFactor=1, mobile=False)
                        for _ in range(20):
                            if await evaluate("innerWidth") == width:
                                break
                            await asyncio.sleep(.05)
                        assert await evaluate("innerWidth") == width, (width, "viewport", await evaluate("innerWidth"))
                        await evaluate(f'{panel}.narrow=innerWidth<=870;true')
                        assert await evaluate(f'{menu}.hidden') == (width > 870), (width, "sidebar visibility")
                        if width <= 870:
                            assert await evaluate(
                                f'({menu}.getBoundingClientRect().width>=44 && '
                                f'{menu}.getBoundingClientRect().height>=44)'), (width, "44px touch target")
                            before_menu = await evaluate("window.mcMenuEvents")
                            assert await evaluate(
                                f'({menu}.focus(),{panel}.shadowRoot.activeElement==={menu})'), (width, "menu focus")
                            for event in ("keyDown", "keyUp"):
                                await cdp("Input.dispatchKeyEvent", type=event, key="Enter",
                                          code="Enter", windowsVirtualKeyCode=13,
                                          **({"text": "\r"} if event == "keyDown" else {}))
                            assert await evaluate("window.mcMenuEvents") == before_menu + 1, (width, "native menu event", before_menu, await evaluate("window.mcMenuEvents"))
                            assert await evaluate(
                                f'getComputedStyle({menu}).outlineStyle!=="none"'), (width, "menu focus outline")
                        assert await evaluate(f'{brand}.getBoundingClientRect().width') == 64, (width, "brand width", await evaluate(f'{brand}.getBoundingClientRect().width'))
                        assert await evaluate("document.documentElement.scrollWidth<=innerWidth+3"), (width, "document overflow", await evaluate("document.documentElement.scrollWidth"))
                        print(f"BROWSER PASS {width}px native HA menu and 64px brand")
                        if width not in (320, 768, 1280):
                            continue
                        for key in ("charger:charger_0:states", "charger:charger_0:settings"):
                            fold = root + f'.querySelector(\'details[data-disclosure="{key}"]\')'
                            summary = fold + '.querySelector("summary")'
                            assert await evaluate(f'!{fold}.open'), (width, key, "expected closed on entry")
                            assert await evaluate(
                                f'({summary}.focus(), {root}.activeElement === {summary})'
                            ), (width, key, "initial keyboard focus")
                            for expected in (True, False):
                                for event in ("keyDown", "keyUp"):
                                    await cdp("Input.dispatchKeyEvent", type=event, key="Enter",
                                              code="Enter", windowsVirtualKeyCode=13,
                                              **({"text": "\r"} if event == "keyDown" else {}))
                                # Native details.open changes synchronously, but its
                                # toggle event persists the disclosure state later.
                                # Await both before the next owner render or resize.
                                value = json.dumps(expected)
                                saved = (f'{card}._folds[{json.dumps(key)}] === {value}'
                                         if key.endswith(":states") else
                                         f'({card}._open === "charger:charger_0") === {value}')
                                settled = f'({fold}.open === {value}) && ({saved})'
                                for _ in range(20):
                                    if await evaluate(settled):
                                        break
                                    await asyncio.sleep(.05)
                                assert await evaluate(settled), (width, key, "open/owner state", expected)
                                assert await evaluate(
                                    f'{root}.activeElement === {summary} && '
                                    f'getComputedStyle({summary}).outlineStyle !== "none"'
                                ), (width, key, "visible keyboard focus")
                        print(f"BROWSER PASS {width}px native keyboard disclosure and visible focus")
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def main():
    chrome = chrome_path()
    # Serve the exact bundled source over a real local web origin. This also
    # makes the iframe genuinely same-origin and avoids Chromium file://
    # opaque-origin restrictions while testing its actual 390px viewport.
    server = ThreadingHTTPServer(("127.0.0.1", 0),
        partial(QuietFiles, directory=str(ROOT)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        # Report all independent regressions, not just the first failure.
        # Keep the overall qualification fail-closed.
        cases = CASES + [
            (width, count, "admin", view, False)
            for view, count in (("edit", 1), ("manual", 2))
            for width in (390, 1600)
        ] + [
            (1024, count, "admin", view, False)
            for view, count in (("yaml", 4), ("goal", 2), ("setup", 1))
        ]
        failures = []
        for case in cases:
            try:
                run_case(chrome, base, *case, native_panel=(case[0] == 390 and case[2] == "resident" and case[3] == "asset"))
            except (AssertionError, subprocess.TimeoutExpired) as exc:
                failures.append(f"{case}: {exc}")
                print(f"BROWSER FAIL {failures[-1]}", flush=True)
        # Run one real native key journey instead of treating summary markup
        # as keyboard proof across every responsive permutation.
        try:
            asyncio.run(verify_keyboard(chrome, base))
        except (AssertionError, OSError, TimeoutError, ValueError) as exc:
            failures.append(f"keyboard: {exc}")
        if failures:
            raise AssertionError(
                f"{len(cases) + 1 - len(failures)}/{len(cases) + 1} browser cases PASS; "
                f"{len(failures)} FAIL:\n" + "\n".join(failures))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    print(f"Real Chromium responsive source-UX PASS: {len(cases) + 1} cases "
          "(simulated HA input; installed target HA and real Charger separately unqualified)")


if __name__ == "__main__":
    main()
