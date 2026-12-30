#!/usr/bin/env python3
"""Verify a Termux AOT bundle before spending time building Android native dependencies."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fail(message: str) -> None:
    raise SystemExit(f"AOT bundle validation failed: {message}")


def main() -> int:
    config_path = ROOT / "config/modules.json"
    bundle_path = ROOT / "build-input-bundle.json"
    if not config_path.is_file() or not bundle_path.is_file():
        fail("config/modules.json or build-input-bundle.json is missing")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    modules = config.get("modules", [])
    if len(modules) != 1 or modules[0].get("name") != "deadspace2":
        fail("this offline bundle validator expects the single deadspace2 module")
    module = modules[0]
    expected = {
        "format": 2,
        "project": "Snap888/DeadSpace2-PC2ARM64",
        "game_executable_sha256": module.get("sha256"),
        "game_executable_included": False,
        "game_assets_included": False,
    }
    for key, value in expected.items():
        if bundle.get(key) != value:
            fail(f"manifest field {key!r} is {bundle.get(key)!r}, expected {value!r}")
    if not re.fullmatch(r"[0-9a-f]{40}", str(bundle.get("source_commit", ""))):
        fail("source_commit is missing or is not a full Git commit hash")
    # The pack-only Termux fast_aot.sh intentionally records hashes and source
    # commit but does not repeat analysis-tool provenance. Older full-generation
    # bundles include these optional fields; when present, validate them strictly.
    generated_modules = bundle.get("generated_modules")
    if generated_modules is not None and "deadspace2" not in generated_modules:
        fail("deadspace2 is not listed in generated_modules")
    if "disassembler_patch" in bundle and bundle["disassembler_patch"] != "ds2-low-memory-v2-bounded-capstone":
        fail("unsupported disassembler_patch")
    if "capstone_version" in bundle and bundle["capstone_version"] != "5.0.7":
        fail("unsupported capstone_version")

    generated = ROOT / "generated"
    report = generated / "deadspace2/report.json"
    globals_file = generated / "input/ds2-globals.bin"
    pe_tables = ROOT / "android/game/pe_tables.inc"
    checks = {
        "generated_report_sha256": report,
        "modules_sha256": generated / "modules.inc",
        "dispatch_sha256": generated / "dispatch.c",
        "globals_sha256": globals_file,
        "pe_tables_sha256": pe_tables,
    }
    for field, path in checks.items():
        if not path.is_file():
            fail(f"required generated file is missing: {path.relative_to(ROOT)}")
        actual = sha256(path)
        if bundle.get(field) != actual:
            fail(f"{field} does not match {path.relative_to(ROOT)}")

    # The vkd3d source subset is deliberately absent from Git (reference/
    # is globally ignored). CI receives it in the same verified archive as the
    # AOT inputs; check all pinned files before spending time compiling Turnip.
    native = ROOT / "ext/android-port-native-libs"
    vkd3d_manifest_path = native / "dependencies-vkd3d.json"
    if not vkd3d_manifest_path.is_file():
        fail("offline bundle is missing ext/android-port-native-libs/reference/vkd3d and its pin manifest")
    vkd3d_manifest = json.loads(vkd3d_manifest_path.read_text(encoding="utf-8"))
    vkd3d_tree = native / "reference/vkd3d"
    if not vkd3d_tree.is_dir():
        fail("offline bundle is missing ext/android-port-native-libs/reference/vkd3d")
    actual_vkd3d = {}
    for path in sorted(p for p in vkd3d_tree.rglob("*") if p.is_file()):
        data = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        actual_vkd3d[path.relative_to(native).as_posix()] = hashlib.sha256(data).hexdigest()
    if actual_vkd3d != vkd3d_manifest.get("files", {}):
        expected_vkd3d = vkd3d_manifest.get("files", {})
        missing = sorted(set(expected_vkd3d) - set(actual_vkd3d))
        extra = sorted(set(actual_vkd3d) - set(expected_vkd3d))
        changed = sorted(k for k in set(actual_vkd3d) & set(expected_vkd3d)
                         if actual_vkd3d[k] != expected_vkd3d[k])
        fail(f"vkd3d reference source pins differ: missing={missing[:5]}, extra={extra[:5]}, changed={changed[:5]}")
    print(f"  vkd3d reference: {len(actual_vkd3d)} pinned files verified")

    report_data = json.loads(report.read_text(encoding="utf-8"))
    if report_data.get("image_sha256") != module.get("sha256"):
        fail("report image_sha256 does not match config/modules.json")
    if report_data.get("original_sha256") != module.get("sha256"):
        fail("report original_sha256 does not match config/modules.json")

    for forbidden in (
        ROOT / "generated/input/deadspace2.exe",
        ROOT / "inputs/game/deadspace2.exe",
    ):
        if forbidden.exists():
            fail(f"the original executable must not be included: {forbidden.relative_to(ROOT)}")

    print("Verified offline AOT bundle:")
    print(f"  EXE SHA-256: {module['sha256']}")
    print(f"  Functions: {report_data.get('functions', 'unknown')}")
    print(f"  PE globals: {globals_file.stat().st_size:,} bytes")
    print(f"  PE tables: {pe_tables.stat().st_size:,} bytes")
    print(f"  Disassembler: {bundle.get('disassembler_patch', 'not recorded by pack-only bundler')} / "
          f"Capstone {bundle.get('capstone_version', 'not recorded by pack-only bundler')}")
    print(f"  Source commit: {bundle['source_commit']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
