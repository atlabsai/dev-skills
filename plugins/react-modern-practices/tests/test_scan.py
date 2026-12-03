"""Tests for scan.py, run against a small fixture app (React 18, React Router 6, Vite 7)."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPT = PLUGIN / "skills" / "react-modern-practices" / "scripts" / "scan.py"
APP = Path(__file__).resolve().parent / "fixtures" / "app"


def scan(*args: str, cwd: Path | None = None) -> dict:
    out = subprocess.run(
        [sys.executable, str(SCRIPT), "--json", *args],
        cwd=cwd or APP,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(out.stdout)


def rule(report: dict, rule_id: str) -> dict:
    return next(r for r in report["rules"] if r["id"] == rule_id)


def hit_files(report: dict, rule_id: str) -> list[str]:
    return sorted({h["file"] for h in rule(report, rule_id)["hits"]})


@pytest.fixture(scope="module")
def report() -> dict:
    return scan("--root", str(APP))


def test_useformstate_from_react_hook_form_is_not_flagged(report):
    assert "src/HookFormField.tsx" not in hit_files(report, "M-USEFORMSTATE")


def test_useformstate_from_react_is_flagged(report):
    assert hit_files(report, "M-USEFORMSTATE") == ["src/ReactFormField.tsx"]


def test_suspense_rule_counts_boundaries_not_lazy_calls(report):
    assert hit_files(report, "R19-SUSPENSE") == ["src/LazyPanels.tsx"]


def test_error_boundary_rule_matches_class_boundaries_only(report):
    assert hit_files(report, "R19-ERROR-BOUNDARY") == ["src/Boundary.tsx"]


def test_href_is_not_a_string_ref(report):
    assert hit_files(report, "R19-STRING-REF") == []


def test_rules_inactive_below_their_version(report):
    assert report["installed"]["react"].startswith("18.")
    assert rule(report, "M-FORWARDREF")["active"] is False
    assert rule(report, "R19-GLOBAL-JSX")["active"] is False
    assert hit_files(report, "M-FORWARDREF") == ["src/FancyInput.tsx"]
    assert hit_files(report, "R19-GLOBAL-JSX") == ["src/FancyInput.tsx"]


def test_rules_turn_on_once_the_version_is_installed(tmp_path):
    app = tmp_path / "app"
    shutil.copytree(APP, app)
    pkg = json.loads((app / "package.json").read_text())
    pkg["dependencies"]["react"] = "19.3.1"
    (app / "package.json").write_text(json.dumps(pkg))
    upgraded = scan("--root", str(app))
    assert rule(upgraded, "M-FORWARDREF")["active"] is True


def test_root_autodetect(report):
    detected = scan(cwd=APP / "src")
    for rule_id in ("M-USEFORMSTATE", "R19-SUSPENSE", "RR8-DOM-PACKAGE"):
        assert hit_files(detected, rule_id) == hit_files(report, rule_id)


def test_vite_config_any_extension(report):
    assert hit_files(report, "V8-MANUALCHUNKS-OBJECT") == ["vite.config.ts"]
    assert hit_files(report, "V8-ROLLUP-OPTIONS") == ["vite.config.ts"]


def test_router_package_imports_and_config_entries_are_listed(report):
    assert hit_files(report, "RR8-DOM-PACKAGE") == [
        "src/FancyInput.tsx",
        "vite.config.ts",
    ]


def test_config_checks_cover_tsconfig_and_packages(report):
    ids = {c["id"] for c in report["config"]}
    assert {
        "TS7-TYPES-DEFAULT",
        "TS7-DOM-ITERABLE",
        "R19-TESTING-LIBRARY",
        "TS7-NO-COMPILER-API",
        "RR8-DEPENDENCY",
    } <= ids


def test_files_flag_limits_the_scan():
    only = scan("--root", str(APP), "--files", "src/LazyPanels.tsx")
    flagged = {h["file"] for r in only["rules"] for h in r["hits"]}
    assert flagged == {"src/LazyPanels.tsx"}


def test_exclude_flag_skips_matching_files():
    excluded = scan("--root", str(APP), "--exclude", "src/FancyInput.tsx")
    assert hit_files(excluded, "M-FORWARDREF") == []
