"""Verify the exact plain-source HACS TEST archive, not a mock package.

Run after `python scripts/dev.py package`, with the target Home Assistant
version installed. The archive is the same bytes attached to the GitHub
TEST release; HACS itself installs the matching immutable repository tag.
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from dev import (ROOT, archive_bytes, frontend_bytes, identity, test_request,
                 verify_qualification_ha, verify_rollback_source)

PREFIX = "custom_components/robotix_multicharge/"

# Each invocation imports its own immutable/extracted code in a separate
# interpreter, using actual native Home Assistant Store I/O. These are isolated
# component checkpoint tests, not a replacement for full HA backup/restore.
CHECKPOINT_TEST = r"""
import asyncio
import json
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from custom_components.robotix_multicharge.configuration import validate_configuration
from custom_components.robotix_multicharge.runtime import MultiChargeRuntime

root = pathlib.Path.cwd()
mode, config_dir, version = sys.argv[1:]
directory = pathlib.Path(config_dir)
assert pathlib.Path(sys.modules[MultiChargeRuntime.__module__].__file__).is_relative_to(root)
assert json.loads((root / "custom_components/robotix_multicharge/manifest.json").read_text())["version"] == version
config_path = directory / "fixture_configuration.json"
expected_path = directory / "fixture_receipts.json"

async def run():
    hass = HomeAssistant(str(directory))
    store = Store(hass, 1, "robotix_multicharge_test-entry_control")
    if mode == "seed":
        cfg = validate_configuration({
            "controller": {"id": "home", "name": "Home", "mode": "Off"},
            "assets": [{"id": "car", "name": "Car", "requested_duration_minutes": 15}],
            "chargers": [{"id": "drive", "name": "Drive", "kind": "on_off",
                          "rated_power_kw": 3.6, "asset": "car",
                          "control_entity": "switch.drive",
                          "connected_entity": "binary_sensor.plug",
                          "power_entity": "sensor.power",
                          "control_owner": "external"}],
        })
        runtime = MultiChargeRuntime(hass, cfg)
        stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
        receipts = [
            {"charger_id": "drive", "asset_id": "car",
             "started_at": (stamp+timedelta(minutes=i*2)).isoformat(),
             "ended_at": (stamp+timedelta(minutes=i*2+1)).isoformat(),
             "actual_energy_kwh": 0.05, "physical_stop_confirmed": True}
            for i in range(200)
        ]
        snapshot = {**runtime.executor.export_state(), "sessions": receipts,
                    "paused": ["drive"], "completed": {"car": "old-completed"},
                    "inflight": {"car": "old-unresolved"}}
        runtime.attach_control_store(store, snapshot)
        assert runtime.executor._persistence_verified
        assert await runtime.persist_control_state()
        config_path.write_text(json.dumps(cfg))
        expected_path.write_text(json.dumps(receipts))
        return
    raw = json.loads(config_path.read_text())
    receipts = json.loads(expected_path.read_text())
    original = await store.async_load()
    cfg = validate_configuration(raw)
    runtime = MultiChargeRuntime(hass, cfg)
    runtime.attach_control_store(store, original)
    assert runtime.executor._persistence_verified
    assert runtime.executor.export_state()["sessions"] == receipts
    assert runtime.executor.export_state()["paused"] == ["drive"]
    assert runtime.executor.export_state()["completed"] == {"car": "old-completed"}
    assert runtime.executor.export_state()["inflight"] == {"car": "old-unresolved"}
    assert not runtime.executor.session_snapshot()
    assert (cfg["controller"]["id"], cfg["assets"][0]["id"],
            cfg["chargers"][0]["id"]) == ("home", "car", "drive")
    if mode == "upgrade":
        cfg["controller"]["power_adjustment_interval_minutes"] = 7
        cfg["chargers"][0]["dedicated_asset_id"] = "car"
        cfg = validate_configuration(cfg)
        runtime.configuration = cfg
        stamp = datetime(2026, 1, 2, tzinfo=timezone.utc)
        receipts.append({"charger_id": "drive", "asset_id": "car",
                         "started_at": stamp.isoformat(),
                         "ended_at": (stamp+timedelta(minutes=1)).isoformat(),
                         "actual_energy_kwh": 0.07, "physical_stop_confirmed": True})
        runtime.executor.restore_state({**runtime.executor.export_state(), "sessions": receipts})
        assert runtime.executor._persistence_verified
        assert await runtime.persist_control_state()
        config_path.write_text(json.dumps(cfg))
        expected_path.write_text(json.dumps(receipts))
    elif mode == "forward":
        assert len(receipts) == 201
        assert cfg["controller"]["power_adjustment_interval_minutes"] == 7
        assert cfg["chargers"][0]["dedicated_asset_id"] == "car"
        assert "tariff_bindings" in original and "pending_cost_archive" in original
    else:
        assert mode == "rollback"
        assert len(receipts) == 200
        assert await runtime.persist_control_state()
        assert (await Store(hass, 1, "robotix_multicharge_test-entry_control").async_load())["sessions"] == receipts

asyncio.run(run())
print("Native artifact checkpoint", mode, version, "PASS")
"""


# Invoke the native HA Core archive writer and startup restoration on
# disposable test directories only. No production .storage access.
BACKUP_TEST = r"""
import asyncio
import json
from pathlib import Path
import sys
from homeassistant.backup_restore import restore_backup, RESTORE_BACKUP_FILE
from homeassistant.components.backup.manager import CoreBackupReaderWriter
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant

action, config, archive = sys.argv[1:]
config = Path(config)
archive = Path(archive)
assert config.is_dir() and archive.parent != config
if action == "backup":
    async def run():
        hass = HomeAssistant(str(config))
        writer = CoreBackupReaderWriter(hass)
        metadata = {
            "compressed": True, "date": "2026-11-25T00:00:00+00:00",
            "extra": {}, "homeassistant": {
                "exclude_database": False, "version": HA_VERSION},
            "name": "MultiCharge checkpoint QA", "protected": False,
            "slug": archive.stem, "type": "partial", "version": 2,
        }
        path, size = await hass.async_add_executor_job(
            writer._mkdir_and_generate_backup_contents, metadata, True, None, archive)
        assert path == archive and size > 0
    asyncio.run(run())
else:
    assert action == "restore" and archive.is_file()
    (config / RESTORE_BACKUP_FILE).write_text(json.dumps({
        "path": str(archive), "password": None, "remove_after_restore": False,
        "restore_database": True, "restore_homeassistant": True,
    }))
    assert restore_backup(str(config))
    assert archive.is_file()
    assert not (config / RESTORE_BACKUP_FILE).exists()
print("Native HA Core", action, archive.name, "PASS")
"""


# Same deterministic workload in two isolated interpreters of the actual
# predecessor/candidate archives, on the same CI runner. Not HAOS field timing.
PLAN_BENCHMARK = r"""
import hashlib
import json
import resource
from datetime import datetime, timedelta, timezone
from time import perf_counter, process_time
from custom_components.robotix_multicharge.contracts import ChargeDemand, PriceSlot
from custom_components.robotix_multicharge.domain import ChargeController, Charger
from custom_components.robotix_multicharge.planner import compile_plan

now = datetime(2026, 11, 26, 8, tzinfo=timezone.utc)
quarter = timedelta(minutes=15)
prices = tuple(PriceSlot(now+i*quarter, now+(i+1)*quarter,
                         0.1+(i%31)/1000, "EUR") for i in range(192))
report = {}
for n in (0, 1, 4, 10):
    ctl = ChargeController(uid="site", name="Site", max_parallel=max(1,n),
                           max_group_power_kw=max(1,n)*3.6)
    chargers = {f"c{i}": Charger(uid=f"c{i}", name=f"Charger {i}",
                controller_uid="site", control_kind="on_off", rated_power_kw=3.6)
                for i in range(n)}
    demands = [ChargeDemand(asset_uid=f"a{i}", charger_uid=f"c{i}",
                remaining_grid_kwh=12, ready_by=now+timedelta(hours=36), priority=1)
                for i in range(n)]
    tariffs = {uid: prices for uid in chargers}
    def plan():
        return compile_plan(ctl, chargers, demands, now, mode="Economy", tariffs=tariffs)
    result = plan()
    signature = [(slot.charger_uid, slot.asset_uid, slot.start.isoformat(),
                  slot.end.isoformat(), slot.power_kw, slot.current_a)
                 for slot in result.plan.slots]
    samples = []
    started = process_time()
    for _ in range(20):
        first = perf_counter()
        plan()
        samples.append((perf_counter()-first)*1000)
    ranked = sorted(samples)
    report[str(n)] = {"p50_ms": round((ranked[9]+ranked[10])/2, 3),
                      "p95_ms": round(ranked[18], 3),
                      "cpu_ms": round((process_time()-started)*1000, 3),
                      "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      "slots": len(signature),
                      "signature": hashlib.sha256(json.dumps(signature).encode()).hexdigest()}
print(json.dumps(report, sort_keys=True))
"""


# Independent finite oracle over representative fixed-current assignments.
# Uses the same exact predecessor/candidate archives as existing qualification.
ECONOMY_BENCHMARK = r"""
import inspect
import itertools
import json
from datetime import datetime, timedelta, timezone
from time import perf_counter
from custom_components.robotix_multicharge.contracts import ChargeDemand, PriceSlot, PowerLimitSlot, PlannedChargeSlot
from custom_components.robotix_multicharge.domain import ChargeController, Charger
from custom_components.robotix_multicharge.planner import compile_plan

now = datetime(2026, 11, 26, 8, tzinfo=timezone.utc)
q = timedelta(minutes=15)
result = {}
# Inputs: fixed kW, number of needed quarters, deadline in quarters, rates.
# Exhaustive reference does not call the production planner.
cases = {
    "cross_deadline": ([2, 3], [1, 1], [2, 3], [.10, .30, .40]),
    "negative": ([2, 3], [1, 1], [2, 3], [-.10, .30, .40]),
    "three_assets": ([2, 3, 4], [1, 1, 1], [3, 3, 4], [.04, .12, .20, .50]),
    # Deadline/size/scarcity heuristics alone choose .405 EUR.
    # Only the feasible c2,c0,c1 processing order attains .375 EUR.
    "three_asset_order_trap": ([2, 3, 4], [1, 1, 1], [2, 3, 3], [.08, .14, .30, .50, .40]),
    "two_quarters": ([2, 3], [2, 1], [3, 4], [.05, .20, .40, .50]),
}
for name, (power, needs, deadlines, rates) in cases.items():
    n = len(power)
    ctl = ChargeController(uid="site", name="Site", max_parallel=1,
                           max_group_power_kw=max(power))
    chargers = {f"c{i}": Charger(uid=f"c{i}", name=f"C{i}", controller_uid="site",
                                control_kind="on_off", rated_power_kw=p)
                for i, p in enumerate(power)}
    demands = [ChargeDemand(f"a{i}", f"c{i}", power[i]*needs[i]/4,
                            now+deadlines[i]*q) for i in range(n)]
    prices = tuple(PriceSlot(now+i*q, now+(i+1)*q, rate, "EUR")
                   for i, rate in enumerate(rates))
    best = min(sum(power[j]/4*rates[i] for i, j in enumerate(choice) if j >= 0)
               for choice in itertools.product(range(-1, n), repeat=len(rates))
               if all(choice.count(j) == needs[j] for j in range(n))
               and all(j < 0 or i < deadlines[j] for i, j in enumerate(choice)))
    for mode in ("Economy", "Automatic"):
        first = perf_counter()
        plan = compile_plan(ctl, chargers, demands, now, mode=mode,
                            tariffs={uid: prices for uid in chargers})
        elapsed = (perf_counter()-first)*1000
        cost = sum(row.expected_power_kw/4*rates[(row.start-now)//q] for row in plan.plan.slots)
        assert len({row.start for row in plan.plan.slots}) == len(plan.plan.slots)
        assert all(row.end <= demands[int(row.charger_uid[1:])].ready_by
                   and row.power_kw <= max(power) for row in plan.plan.slots)
        result[name+"_"+mode] = {"cost": round(cost, 8), "oracle": round(best, 8),
            "complete": all(v == "COMPLETE" for v in plan.coverage.values()),
            "energy": dict(plan.proposed_kwh), "elapsed_ms": round(elapsed, 3)}
# Variable-current reference: known draw 2.76 kW at 12 A; exactly .69 kWh.
ctl = ChargeController(uid="site", name="Site", max_parallel=1, max_group_power_kw=3.6)
charger = Charger(uid="c0", name="C", controller_uid="site", control_kind="variable_current",
                  rated_power_kw=3.6, phase_count=1, voltage_v=230,
                  min_current_a=6, max_current_a=16, current_step_a=1)
prices = (PriceSlot(now, now+q, .10, "EUR"), PriceSlot(now+q, now+2*q, .40, "EUR"))
demand = ChargeDemand("a0", "c0", .69, now+2*q, observed_session_draw_kw=2.76,
                      observed_draw_setpoint_kw=2.76)
plan = compile_plan(ctl, {"c0": charger}, [demand], now, mode="Economy", tariffs={"c0":prices})
result["verified_current"] = {"cost": round(sum(row.expected_power_kw/4*prices[(row.start-now)//q].effective_price_per_kwh
                                                  for row in plan.plan.slots),8),
                              "oracle": .069, "complete": plan.coverage["c0"] == "COMPLETE",
                              "energy": dict(plan.proposed_kwh)}
# Independent discrete joint-current oracle. Amp-quarter integers avoid
# rounding and constrain each phase/circuit before evaluating money.
for name, rates, locked in (
        ("shared_current_phase", (.10, .20, .40), False),
        ("shared_current_negative", (-.10, .20, .40), False),
        ("shared_current_reserved_circuit", (.10, .20, .40), True)):
    cap_a = 18
    ctl = ChargeController(uid="site", name="Site", max_parallel=3,
                           max_group_power_kw=cap_a*.23, phase_limits_a={"L1":cap_a})
    chargers = {uid: Charger(uid=uid, name=uid, controller_uid="site",
                    control_kind="variable_current", rated_power_kw=2.76,
                    phase_count=1, phase_ids=("L1",), voltage_v=230,
                    min_current_a=6, max_current_a=12, current_step_a=1,
                    circuit_id="shared", circuit_limit_a=cap_a)
                for uid in ("a", "b")}
    reserves = ()
    if locked:
        chargers["reserved"] = Charger(uid="reserved", name="Reserved", controller_uid="site",
            control_kind="on_off", rated_power_kw=1.38, fixed_current_a=6,
            phase_count=1, phase_ids=("L1",), voltage_v=230,
            circuit_id="shared", circuit_limit_a=cap_a)
        reserves = (PlannedChargeSlot("reserved", None, now, now+q, 1.38),)
    prices = tuple(PriceSlot(now+i*q, now+(i+1)*q, rate, "EUR")
                   for i, rate in enumerate(rates))
    requests = [ChargeDemand(uid, uid, .69, now+3*q,
                             observed_session_draw_kw=2.76, observed_draw_setpoint_kw=2.76)
                for uid in ("a", "b")]
    possible = [tuple((a,b) for a in (0,*range(6,13)) for b in (0,*range(6,13))
                      if a+b <= cap_a-(6 if locked and i==0 else 0))
                for i in range(3)]
    best = min(sum((a+b)*.23/4*rates[i] for i,(a,b) in enumerate(schedule))
               for schedule in itertools.product(*possible)
               if sum(a for a,b in schedule)==12 and sum(b for a,b in schedule)==12)
    for mode in ("Automatic", "Economy"):
        first = perf_counter()
        plan = compile_plan(ctl, chargers, requests, now, mode=mode,
                            tariffs={uid:prices for uid in chargers}, reserved_slots=reserves)
        elapsed = (perf_counter()-first)*1000
        for i in range(3):
            rows = [row for row in plan.plan.slots if row.start==now+i*q]
            assert sum(row.current_a for row in rows) <= cap_a-(6 if locked and i==0 else 0)
            assert all(row.current_a in range(6,13) and row.charger_uid in ("a","b") for row in rows)
            assert len({row.charger_uid for row in rows})==len(rows)
        cost = sum(row.expected_power_kw/4*rates[(row.start-now)//q] for row in plan.plan.slots)
        result[name+"_"+mode] = {"cost": round(cost,8), "oracle": round(best,8),
            "complete": all(v=="COMPLETE" for v in plan.coverage.values()),
            "energy":dict(plan.proposed_kwh), "elapsed_ms":round(elapsed,3)}
# Qualified solar opportunity uses the same actual tariff values in the
# independent evaluator even when the predecessor cannot consume export data.
ctl = ChargeController(uid="site", name="Site", max_parallel=1, max_group_power_kw=3.6)
charger = Charger(uid="c0", name="C", controller_uid="site", control_kind="on_off", rated_power_kw=3)
prices = (PriceSlot(now, now+q, .20, "EUR"), PriceSlot(now+q, now+2*q, .04, "EUR"))
export = (PriceSlot(now, now+2*q, .08, "EUR"),)
kwargs = {"export_tariffs": export} if "export_tariffs" in inspect.signature(compile_plan).parameters else {}
plan = compile_plan(ctl, {"c0":charger}, [ChargeDemand("a0", "c0", .75, now+2*q)],
                    now, mode="Automatic", tariffs={"c0":prices},
                    solar=(PowerLimitSlot(now, now+q, 3),), **kwargs)
result["solar_opportunity"] = {"cost": round(sum(row.expected_power_kw/4*(.08 if row.start == now else .04)
                                                 for row in plan.plan.slots),8),
                               "oracle": .03, "complete": plan.coverage["c0"] == "COMPLETE",
                               "energy": dict(plan.proposed_kwh)}
print(json.dumps(result, sort_keys=True))
"""


# Representative shared-capacity workload, not an exhaustive optimum.
# All plans must meet each target with the same electrical constraints.
ECONOMY_SCALE_BENCHMARK = r"""
import json
from datetime import datetime, timedelta, timezone
from time import perf_counter
from custom_components.robotix_multicharge.contracts import ChargeDemand, PriceSlot
from custom_components.robotix_multicharge.domain import ChargeController, Charger
from custom_components.robotix_multicharge.planner import compile_plan
now = datetime(2026,11,26,8,tzinfo=timezone.utc)
q = timedelta(minutes=15)
prices = tuple(PriceSlot(now+i*q, now+(i+1)*q,
    .08+(i%29)/100 if i%37 else -.02,"EUR") for i in range(192))
report = {}
for n in (4,10):
    ctl = ChargeController(uid="site",name="Site",max_parallel=2,
                           max_group_power_kw=3.68,phase_limits_a={"L1":16})
    chargers = {f"c{i}":Charger(uid=f"c{i}",name=f"C{i}",controller_uid="site",
        control_kind="variable_current",rated_power_kw=2.76,phase_count=1,
        phase_ids=("L1",),voltage_v=230,min_current_a=6,max_current_a=12,
        current_step_a=1,circuit_id="shared",circuit_limit_a=16)
        for i in range(n)}
    requests = [ChargeDemand(f"a{i}",f"c{i}",2.76,now+timedelta(hours=24+i%3),
                 observed_session_draw_kw=2.76,observed_draw_setpoint_kw=2.76)
                for i in range(n)]
    tariffs = {uid:prices for uid in chargers}
    samples=[]
    for _ in range(20):
        started=perf_counter()
        plan=compile_plan(ctl,chargers,requests,now,mode="Economy",tariffs=tariffs)
        samples.append((perf_counter()-started)*1000)
    assert all(v=="COMPLETE" for v in plan.coverage.values())
    usage={}
    for row in plan.plan.slots:
        assert row.current_a in range(6,13)
        assert row.end<=requests[int(row.charger_uid[1:])].ready_by
        usage[row.start]=usage.get(row.start,0)+row.current_a
    assert all(v<=16 for v in usage.values())
    cost=sum(row.expected_power_kw/4*prices[(row.start-now)//q].effective_price_per_kwh
             for row in plan.plan.slots)
    ranked=sorted(samples)
    report[str(n)]={"p50_ms":round((ranked[9]+ranked[10])/2,3),
                    "p95_ms":round(ranked[18],3),"cost":round(cost,8),
                    "energy":dict(plan.proposed_kwh)}
print(json.dumps(report,sort_keys=True))
"""


# Same synthetic dense native Recorder samples against both immutable
# artifacts. This measures projection work, not live database or Charger latency.
HISTORY_BENCHMARK = r"""
import asyncio
import hashlib
import json
import resource
from datetime import datetime, timedelta, timezone
from time import perf_counter, process_time
from types import SimpleNamespace
from custom_components.robotix_multicharge.contracts import PriceSlot
from custom_components.robotix_multicharge.history import read_actual_history

first = datetime(2026, 11, 26, tzinfo=timezone.utc)
last = first+timedelta(hours=48)
cfg = {"chargers": [], "assets": []}
raw = {}
receipts = []
for i in range(4):
    uid, asset, source = f"c{i}", f"a{i}", f"sensor.power_{i}"
    cfg["chargers"].append({"id": uid, "power_entity": source})
    cfg["assets"].append({"id": asset})
    rows = []
    for n in range(48*240):
        value = "unavailable" if n % 509 == 0 else str(1000+(n%7)*250 if n%240 < 120 else 0)
        rows.append(SimpleNamespace(state=value, last_updated=first+timedelta(seconds=n*15),
                                    attributes={"unit_of_measurement": "W"}))
    raw[source] = rows
    for hour in range(48):
        # Include unowned draw, overlapping claims and partially observed runs.
        a = first+timedelta(hours=hour, minutes=5)
        b = a+timedelta(minutes=15)
        receipts.append({"charger_id": uid, "asset_id": asset, "started_at": a.isoformat(),
                         "ended_at": b.isoformat(), "physical_stop_confirmed": True,
                         "actual_energy_kwh": None})
        if hour % 11 == 0:
            receipts.append({**receipts[-1], "started_at": (a+timedelta(minutes=2)).isoformat()})
prices = tuple(PriceSlot(first+timedelta(minutes=15*i),
                        first+timedelta(minutes=15*(i+1)), (i%31-3)/100, "EUR")
               for i in range(192))
hass = SimpleNamespace(config=SimpleNamespace(components={"recorder"}, time_zone="UTC"),
                       async_add_executor_job=asyncio.to_thread)
async def samples(a, b, entities):
    return {uid: raw[uid] for uid in entities}
def canonical(value):
    if isinstance(value, dict):
        return {str(key): canonical(row) for key, row in value.items()}
    if isinstance(value, (list, tuple)):
        return [canonical(row) for row in value]
    return value
async def run():
    elapsed = []
    cpu = []
    signatures = []
    for _ in range(3):
        t, c = perf_counter(), process_time()
        result = await read_actual_history(hass, cfg, first, last, as_of=last,
            session_receipts=receipts, price_slots=prices, include_valuations=True,
            include_observed_sessions=True, read_samples=samples,
            financial_days={"first": (first, first+timedelta(hours=24)),
                            "second": (first+timedelta(hours=24), last)})
        elapsed.append((perf_counter()-t)*1000)
        cpu.append((process_time()-c)*1000)
        signatures.append(hashlib.sha256(json.dumps(canonical(result), sort_keys=True).encode()).hexdigest())
    assert len(set(signatures)) == 1
    return {"rows": sum(map(len, raw.values())), "receipts": len(receipts),
            "median_wall_ms": round(sorted(elapsed)[1], 3), "median_cpu_ms": round(sorted(cpu)[1], 3),
            "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "signature": signatures[0]}
print(json.dumps(asyncio.run(run()), sort_keys=True))
"""


def verify_rollback_checkpoint(candidate, manifest, work):
    rollback = test_request()["rollback_evidence"]
    tag, filename = rollback["tag"], rollback["artifact"]
    if tag != "v"+filename.removeprefix("robotix_multicharge-").removesuffix(".zip"):
        raise ValueError("rollback artifact identity mismatch")
    ref = "refs/tags/" + tag
    refs = subprocess.check_output(
        ["git", "ls-remote", "--exit-code", "https://github.com/npinguin/robotix-multicharge.git",
         ref, ref + "^{}"], cwd=ROOT, text=True, timeout=30,
    )
    verify_rollback_source(rollback, refs)
    print("Exact rollback tag source commit PASS:", rollback["source_sha"])
    # Verify the actual immutable tag/asset bytes; never substitute current
    # checkout files or a simulated predecessor implementation.
    url = "https://github.com/npinguin/robotix-multicharge/releases/download/"
    with urlopen(url + tag + "/" + filename, timeout=60) as response:
        content = response.read(25_000_001)
    if len(content) > 25_000_000 or hashlib.sha256(content).hexdigest() != rollback["sha256"]:
        raise ValueError("rollback artifact digest mismatch")
    prior = work / "prior"
    prior.mkdir()
    with ZipFile(io.BytesIO(content)) as archive:
        names = archive.namelist()
        if (not names or len(names) != len(set(names))
                or any((name != "LICENSE" and not name.startswith(PREFIX)) or ".." in Path(name).parts
                       or name.endswith("/") for name in names)):
            raise ValueError("invalid rollback archive paths")
        if json.loads(archive.read(PREFIX + "manifest.json"))["version"] != tag[1:]:
            raise ValueError("rollback archive version mismatch")
        archive.extractall(prior)
    baseline = json.loads(subprocess.check_output(
        [sys.executable, "-c", PLAN_BENCHMARK], cwd=prior, text=True))
    measured = json.loads(subprocess.check_output(
        [sys.executable, "-c", PLAN_BENCHMARK], cwd=candidate, text=True))
    for count in baseline:
        assert measured[count]["signature"] == baseline[count]["signature"], count
        print("MC_EXACT_ARTIFACT_PLAN", count, "predecessor", tag, baseline[count],
              "candidate", manifest["version"], measured[count])
    prior_economics = json.loads(subprocess.check_output(
        [sys.executable, "-c", ECONOMY_BENCHMARK], cwd=prior, text=True))
    current_economics = json.loads(subprocess.check_output(
        [sys.executable, "-c", ECONOMY_BENCHMARK], cwd=candidate, text=True))
    for name, before in prior_economics.items():
        after = current_economics[name]
        assert after["complete"] and after["energy"] == before["energy"], name
        assert after["cost"] <= before["cost"]+1e-8, name
        assert after["cost"] >= after["oracle"]-1e-8, name
        # Report the absolute optimality gap. Do not hide a gap via a
        # denominator that changes sign for negative charging costs.
        print("MC_EXACT_ARTIFACT_ECONOMY", name, "predecessor", tag, before,
              "candidate", manifest["version"], after,
              "gap_eur", round(after["cost"]-after["oracle"], 8))
    prior_scale = json.loads(subprocess.check_output(
        [sys.executable, "-c", ECONOMY_SCALE_BENCHMARK], cwd=prior, text=True))
    current_scale = json.loads(subprocess.check_output(
        [sys.executable, "-c", ECONOMY_SCALE_BENCHMARK], cwd=candidate, text=True))
    for count, before in prior_scale.items():
        after = current_scale[count]
        assert before["energy"] == after["energy"], count
        assert after["cost"] <= before["cost"]+1e-8, count
        print("MC_EXACT_ARTIFACT_ECONOMY_SCALE", count, "predecessor", tag, before,
              "candidate", manifest["version"], after)
    prior_history = json.loads(subprocess.check_output(
        [sys.executable, "-c", HISTORY_BENCHMARK], cwd=prior, text=True))
    current_history = json.loads(subprocess.check_output(
        [sys.executable, "-c", HISTORY_BENCHMARK], cwd=candidate, text=True))
    assert prior_history["signature"] == current_history["signature"], "History projection parity"
    print("MC_EXACT_ARTIFACT_HISTORY", "predecessor", tag, prior_history,
          "candidate", manifest["version"], current_history)
    # Compare exact bundled frontends with the same bounded existing fixture.
    from qa_browser import compare_frontend_metrics
    compare_frontend_metrics(prior, candidate, work, tag, "v" + manifest["version"])
    # No invented physical speedup or arbitrary cross-runner timing threshold.
    pre = work / "pre-upgrade"
    pre.mkdir()
    upgraded = work / "upgraded"
    restored = work / "restored"
    def run(code, action, state, version):
        subprocess.run([sys.executable, "-c", CHECKPOINT_TEST, action, str(state), version],
                       cwd=code, check=True)

    def backup(action, state, archive):
        subprocess.run([sys.executable, "-c", BACKUP_TEST, action, str(state), str(archive)],
                       cwd=work, check=True)

    def install(code, state):
        target = state / PREFIX
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(code / PREFIX, target, ignore=shutil.ignore_patterns("__pycache__"))

    def verify_installed(code, state):
        expected = {p.relative_to(code / PREFIX): p.read_bytes()
                    for p in (code / PREFIX).rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts}
        actual = {p.relative_to(state / PREFIX): p.read_bytes()
                  for p in (state / PREFIX).rglob("*")
                  if p.is_file() and "__pycache__" not in p.parts}
        assert actual == expected, "Restored integration differs from exact artifact"

    run(prior, "seed", pre, tag[1:])
    install(prior, pre)
    before = work / "pre-upgrade.tar"
    after = work / "upgraded.tar"
    backup("backup", pre, before)
    shutil.copytree(pre, upgraded)
    install(candidate, upgraded)
    run(candidate, "upgrade", upgraded, manifest["version"])
    backup("backup", upgraded, after)
    # The prior release supports this Store schema. Verify its read-only
    # interpretation on a separate snapshot without authorizing a live downgrade.
    compatible = work / "prior-reader"
    shutil.copytree(upgraded, compatible)
    run(prior, "forward", compatible, tag[1:])

    # Restore into a genuinely upgraded directory, not an empty or prior
    # directory. The actual native HA startup restore must replace code/state.
    shutil.copytree(upgraded, restored)
    backup("restore", restored, before)
    verify_installed(prior, restored)
    run(prior, "rollback", restored, tag[1:])
    backup("restore", restored, after)
    verify_installed(candidate, restored)
    run(candidate, "forward", restored, manifest["version"])
    assert before.is_file() and after.is_file()
    print("Exact predecessor/candidate native Core backup/restore and Store checkpoint PASS")
    print("Actual site backup UI, Charger STOP and physical acceptance are separate gates")


def main() -> None:
    verify_qualification_ha()
    manifest = identity()
    artifact = ROOT / "dist" / f"robotix_multicharge-{manifest['version']}.zip"
    content = artifact.read_bytes()
    if content != archive_bytes():
        raise ValueError("artifact differs from current complete source tree")
    with ZipFile(io.BytesIO(content)) as archive:
        names = archive.namelist()
        if (not names or len(names) != len(set(names))
                or any((x != "LICENSE" and not x.startswith(PREFIX)) or x.endswith("/")
                       or ".." in Path(x).parts or x.endswith((".pyc", ".pyo"))
                       for x in names)):
            raise ValueError("unexpected archive path or duplicate")
        if PREFIX + "manifest.json" not in names:
            raise ValueError("integration manifest missing")
        if "LICENSE" not in names or archive.read("LICENSE") != (ROOT / "LICENSE").read_bytes():
            raise ValueError("original MIT license missing or changed")
        vendor_notice = PREFIX + "frontend/vendor/apexcharts-license.js"
        if vendor_notice not in names or archive.read(vendor_notice) != (ROOT / vendor_notice).read_bytes():
            raise ValueError("bundled ApexCharts license missing or changed")
        shipped = json.loads(archive.read(PREFIX + "manifest.json"))
        if shipped != manifest:
            raise ValueError("shipped metadata disagrees with source")
        if (not any(x.endswith("robotix-multicharge.js") for x in names)
                or PREFIX + "diagnostics.py" not in names):
            raise ValueError("functional UX or diagnostics missing")
        with tempfile.TemporaryDirectory(prefix="multicharge-ha-artifact-") as tmp:
            archive.extractall(tmp)
            if frontend_bytes(Path(tmp) / PREFIX) != frontend_bytes():
                raise ValueError("Extracted frontend rendering differs from source candidate")
            # Import the *shipped extracted files* under the pinned actual HA
            # API, not the development checkout. Not a live Charger qualification.
            checks = """
import json
import pathlib
import sys
from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import __version__ as ha_version
from custom_components.robotix_multicharge import (
    config_flow, plan_query, command_query, sensor, button, select,
    number, datetime, text, binary_sensor, diagnostics, frontend,
)
root = pathlib.Path.cwd().resolve()
installed = pathlib.Path(diagnostics.__file__).resolve()
assert installed.is_relative_to(root), (installed, root)
assert hasattr(diagnostics, 'async_get_config_entry_diagnostics')
assert hasattr(button, '_ConfirmCurrentAssetButton')
assert hasattr(plan_query, 'websocket_get_plan')
print('Extracted HACS source Home Assistant API imports PASS: ' + str(ha_version))
"""
            subprocess.run([sys.executable, "-c", checks], cwd=tmp, check=True)
            with tempfile.TemporaryDirectory(prefix="multicharge-rollback-") as state:
                verify_rollback_checkpoint(Path(tmp), manifest, Path(state))
    print(f"Source artifact SHA256: {hashlib.sha256(content).hexdigest()}")
    print(f"Source artifact file count: {len(names)}")
    print("HACS source artifact + native HA module import PASS")
    print("Installed HA UI and physical/site readback remain separate qualification")


if __name__ == "__main__":
    main()
