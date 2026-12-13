"""Small repository-owned developer checks and deterministic source packaging.

No publishing, tags, network access or extra runtime framework. The same
commands run locally and in the existing PR CI. Generated archives never
include private test, governance, site or local-cache content.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
from runpy import run_path
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "robotix_multicharge"
MANIFEST = COMPONENT / "manifest.json"
ARTIFACTS = ROOT / "dist"
ALLOWED_SUFFIXES = {".py", ".json", ".js", ".css", ".html", ".svg", ".png", ".webp"}


def identity() -> dict:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("domain") != "robotix_multicharge":
        raise ValueError("unexpected integration domain")
    if not isinstance(manifest.get("version"), str) or not manifest["version"]:
        raise ValueError("manifest must own a nonempty software version")
    if manifest.get("dependencies") != [] or manifest.get("requirements") != []:
        raise ValueError("MultiCharge must remain standalone")
    if not set(manifest.get("after_dependencies", ())) <= {"energy", "frontend", "http", "recorder"}:
        raise ValueError("Only supported native Home Assistant ordering is permitted")
    return manifest


def validate_test_request(manifest, request):
    """Cheap version, distribution and rollback preflight before native QA."""
    if (request.get("status") != "AUTHORIZED_FOR_TEST"
            or request.get("distribution") != "open_source_community"
            or request.get("qualification_level") != "FULLY_QUALIFIED_TEST"
            or request.get("precompile") is not False):
        raise ValueError("Invalid standalone FULLY_QUALIFIED_TEST authorization")
    if request.get("expected_tag") != "v" + manifest["version"]:
        raise ValueError("TEST candidate tag disagrees with manifest")
    target = request.get("qualification_ha_version")
    if not isinstance(target, str) or not re.fullmatch(r"20\d{2}\.\d{1,2}\.\d+", target):
        raise ValueError("Invalid pinned Home Assistant qualification version")
    rollback = request.get("rollback_evidence")
    if not isinstance(rollback, dict):
        raise ValueError("Missing rollback identity")
    tag = rollback.get("tag")
    if (not isinstance(tag, str) or not re.fullmatch(r"v\d+\.\d+\.\d+", tag)
            or tag == request["expected_tag"]
            or rollback.get("artifact") != "robotix_multicharge-" + tag[1:] + ".zip"
            or not re.fullmatch(r"[a-f0-9]{40}", str(rollback.get("source_sha", "")))
            or not re.fullmatch(r"[a-f0-9]{64}", str(rollback.get("sha256", "")))):
        raise ValueError("Invalid or self-referential rollback identity")
    for value in (request.get("qualification_scope"), request.get("limitations"),
                  rollback.get("scope")):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Missing TEST scope or limitations")
    return request


def test_request():
    request = json.loads((ROOT / "release" / "TEST_REQUEST.json").read_text(encoding="utf-8"))
    return validate_test_request(identity(), request)


def verify_qualification_ha():
    """Reject an environment which differs from the declared qualification target."""
    from importlib.metadata import version
    target = test_request()["qualification_ha_version"]
    actual = version("homeassistant")
    if actual != target:
        raise ValueError(f"Expected Home Assistant {target}, installed {actual}")
    print(f"Native Home Assistant qualification target {actual} verified")


def verify_rollback_source(rollback, refs):
    """Match the exact predecessor commit, including a peeled annotated tag."""
    ref = "refs/tags/" + rollback["tag"]
    found = {}
    for line in refs.splitlines():
        sha, name = line.split()
        if name not in (ref, ref + "^{}") or name in found:
            raise ValueError("Unexpected rollback Git reference")
        if not re.fullmatch(r"[a-f0-9]{40}", sha):
            raise ValueError("Invalid rollback Git reference SHA")
        found[name] = sha
    if ref not in found or found.get(ref + "^{}", found[ref]) != rollback["source_sha"]:
        raise ValueError("Rollback tag source SHA mismatch")


def frontend_bytes(component=COMPONENT, *, predecessor=False):
    """Reuse the installed component's renderer for source and artifact QA.

    Preserve exact original bytes of the earlier static-script artifact.
    """
    identity_module = run_path(str(component / "const.py"))
    renderer = identity_module.get("frontend_script_bytes")
    if renderer is not None:
        return renderer(component)
    if not predecessor:
        raise ValueError("Candidate frontend manifest renderer missing")
    version = json.loads((component / "manifest.json").read_text(encoding="utf-8"))["version"]
    data = (component / "frontend" / "robotix-multicharge.js").read_bytes()
    if (b"const MC_FRONTEND_VERSION=" + json.dumps(version).encode() + b";") not in data:
        raise ValueError("Predecessor frontend does not match its own manifest")
    return data


def run(*command: str) -> None:
    subprocess.run(command, cwd=ROOT, check=True)


def test() -> None:
    run(sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v")


def check() -> None:
    test_request()
    frontend_bytes()
    run(sys.executable, "-m", "compileall", "-q", "custom_components", "tests", "scripts")
    # Select correctness and syntax checks first; layout formatting is available
    # separately through "format" and can be applied in the existing PR.
    run(sys.executable, "-m", "ruff", "check", "--select", "F,E4,E7,E9",
        "custom_components", "tests", "scripts")
    run("node", "--check",
        "custom_components/robotix_multicharge/frontend/robotix-multicharge.js")
    run("node", "--check",
        "custom_components/robotix_multicharge/frontend/vendor/apexcharts.min.js")
    run("node", "tests/test_frontend.cjs")
    test()
    # Run the same independent finite economic oracle during development
    # and exact artifact qualification. Only the pure domain package is
    # loaded here, before the pinned HA dependency is installed by CI.
    from qa_hacs_artifact import ECONOMY_BENCHMARK, ECONOMY_SCALE_BENCHMARK
    pure_domain = (
        "import sys, types, pathlib\n"
        "name='custom_components.robotix_multicharge'\n"
        "package=types.ModuleType(name)\n"
        "package.__path__=[str(pathlib.Path.cwd()/'custom_components'/'robotix_multicharge')]\n"
        "sys.modules[name]=package\n"
    )
    economics = json.loads(subprocess.check_output(
        [sys.executable, "-c", pure_domain+ECONOMY_BENCHMARK], cwd=ROOT, text=True))
    for name, result in economics.items():
        gap = result["cost"]-result["oracle"]
        assert result["complete"] and gap >= -1e-8, name
        assert gap <= max(abs(result["oracle"])*0.01, 1e-8), (name, result)
        print("MC_SOURCE_ECONOMY", name, result, "gap_eur", round(gap, 8))
    scale = json.loads(subprocess.check_output(
        [sys.executable, "-c", pure_domain+ECONOMY_SCALE_BENCHMARK], cwd=ROOT, text=True))
    for count, result in scale.items():
        print("MC_SOURCE_ECONOMY_SCALE", count, result)


def archive_bytes() -> bytes:
    identity()
    frontend_bytes()
    files = sorted(
        p for p in COMPONENT.rglob("*")
        if p.is_file()
        and (p.suffix in ALLOWED_SUFFIXES or p == COMPONENT / "services.yaml")
        and "__pycache__" not in p.parts
        and not any(part.startswith(".") for part in p.relative_to(COMPONENT).parts)
    )
    license_file = ROOT / "LICENSE"
    if not files or MANIFEST not in files or not license_file.is_file():
        raise ValueError("integration package or original license incomplete")
    # The source repository and downloadable ZIP share the original notice.
    # Do not maintain a second copy of the license inside the component.
    files = sorted([*files, license_file])
    output = io.BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for file in files:
            entry = ZipInfo(
                file.relative_to(ROOT).as_posix(),
                date_time=(1980, 1, 1, 0, 0, 0),
            )
            entry.compress_type = ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, file.read_bytes(), compress_type=ZIP_DEFLATED,
                             compresslevel=9)
    data = output.getvalue()
    with ZipFile(io.BytesIO(data)) as archive:
        if archive.testzip() is not None:
            raise ValueError("corrupted source artifact")
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("duplicate packaged paths")
    return data


def package() -> None:
    test_request()
    manifest = identity()
    data = archive_bytes()
    if data != archive_bytes():
        raise ValueError("nondeterministic archive bytes")
    ARTIFACTS.mkdir(exist_ok=True)
    target = ARTIFACTS / f"robotix_multicharge-{manifest['version']}.zip"
    target.write_bytes(data)
    print(f"Package: {target.relative_to(ROOT)}")
    print(f"SHA256: {hashlib.sha256(data).hexdigest()}")
    print("Source-only development artifact; NOT a qualified HACS release")


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in {
        "info", "check", "test", "format", "package", "frontend",
    }:
        raise SystemExit("Usage: python scripts/dev.py info|check|test|format|package|frontend")
    command = sys.argv[1]
    if command == "info":
        item = identity()
        print(f"{item['name']} {item['version']} ({item['domain']})")
    elif command == "frontend":
        sys.stdout.buffer.write(frontend_bytes())
    elif command == "check":
        check()
    elif command == "test":
        test()
    elif command == "format":
        run(sys.executable, "-m", "ruff", "format",
            "custom_components", "tests", "scripts")
    else:
        package()


if __name__ == "__main__":
    main()
