"""Verify and assemble the Android and iOS 1.0.2 release with the paired input fixes."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import plistlib
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from latter_brilliant_guide import offline_page
from package_ios_i13 import APP, ROOT, checksums, entry
from package_r085 import guide
from package_r093 import (ANDROID_CERT, checked_entry, macho_uuid, read_verified,
                          verify_crc, verify_settings)
from package_r094 import compare, require

RELEASE = json.loads((ROOT / "work/r102/version.json").read_bytes())
VERSION, BUILD = RELEASE["version"], RELEASE["build"]
TAG = "R" + VERSION
require((TAG, BUILD) == ("R1.0.2", 97), "Release coordinates")
GUIDE = f"DS2-{TAG}-Latter-Brilliant"
DOCS = ROOT / "docs/versions"
APK = f"SomJs-DS2-Android-arm64-{VERSION}.apk"
IPA = f"SomJs-DS2-arm64-iOS-{VERSION}-{TAG}-LC.ipa"
SYMBOLS = f"SomJs-DS2-iOS-{TAG}-LC-symbols.zip"
APK_SHA = "7d8431fdfe2aa1d4e49b0ea2503086d6dd16a3f87adcf17188b2ec1048665271"
LIB_SHA = "b79dd01d1afe0ed25327334ff2d8575ad00d56685b63f21b2f9d7ccf79a45805"
IPA_SHA = "f4602f8f6c049db5e4ec1d40365572dad06a53d2c7c76f52bca92e438a67c0aa"
SYMBOLS_SHA = "576a066182cdc2a787677dd705e0598143e81289e64ee5e9cd8cb9e97b268dec"
IOS_UUID = "0E415E41-A35C-3237-AF8F-43D8CEA18801"
ART = {
    "en": "7c7e6c5f031ff1486971ff2a139d44fbf3931f0f1c232f3cd3bff974cc41bca7",
    "zh-Hans": "94fb3ce520af2503e3691f8a560945cb1ff28640510f2df74b800d9b4394e931"
}


def read_json(path):
    return json.loads(path.read_bytes())


def prior(project, extension):
    old = read_json(DOCS / "R1.0.0.json")["files"]
    name, = [key for key in old if key.endswith(extension)]
    source = project / "work/build/r100" / ("android" if extension == ".apk" else "ios/mac-out")
    return read_verified(source / name, old[name]["sha256"])


def android(project):
    folder = project / "work/build/r102/android"
    data = read_verified(folder / APK, APK_SHA)
    meta = read_json(folder / "package.json")
    require((meta["application_id"], meta["version"], meta["code"], meta["signer"],
             meta["sha256"], meta["fixture"]) ==
            ("com.somjs.ds2.android", VERSION, BUILD, ANDROID_CERT, APK_SHA, False), "Android receipt")
    signed = {"AndroidManifest.xml", "META-INF/MANIFEST.MF", "META-INF/DS2.RSA", "META-INF/DS2.SF"}
    lib = "lib/arm64-v8a/libds2.so"
    with ZipFile(BytesIO(data)) as z, ZipFile(BytesIO(prior(project, ".apk"))) as previous:
        compare(z, previous, signed | {"classes.dex"})
        native = checked_entry(z, lib)
        require(entry(native)["sha256"] == LIB_SHA, "Wrong Android renderer")
        require(b"ds2DF24(" in native and b"[r094-" not in native, "Unexpected probe or shader")
        settings = z.read("assets/ds2-settings.json")
        verify_settings(settings)
        verify_controls(settings, False)
        dex = z.read("classes.dex")
        require(entry(dex)["sha256"] == "64e7292e5f9ae08ec6070a6d2934dd655ff5ed8bca7106af48cd582c4846b0e8",
                "DEX differs from the tested DV zero-G fix")
        require(all(t in dex for t in (b"smaa96Notice", b"ds2_first_play", b"Troubleshooting",
                                       b"Sync map", b"Confirm and play", b"Export diagnostics")),
                "Missing Android launcher feature")
        require(b"[buffer-time]" in native and b"[buffer-mode]" in native, "Buffer diagnostics")
    return data, {"packageId": meta["application_id"], "build": BUILD, "signer": ANDROID_CERT,
                  "nativeSha256": LIB_SHA, "gameVibrationDefault": False, "antiAliasing": "SMAA 1x"}


def verify_controls(data, ios):
    spec = json.loads(data)
    base, touch = spec["items"], spec.get("lookItems", [])
    require((len(base), len(touch)) == ((29, 6) if ios else (47, 0)), "Settings ABI")
    rows = {x["id"]: x for x in base + touch}
    require(len(rows) == len(base) + len(touch), "Repeated option")
    defaults = {"kinesisLock": 0, "flightSensitivity": 0, "kinesisSensitivity": 0,
                "directLook": 2, "gyroMode": 0, "gyroSpeed": 100, "fxaa": 2, "mode": 3}
    if not ios:
        defaults.update(rumbleEnabled=0, rumbleMode=0, rumbleStrength=70, bufferCompat=0, stripeProbe=0)
        require(rows["bufferCompat"]["values"] == [0, 5, 2, 1, 6, 3, 4]
                and len(rows["bufferCompat"]["labels"]) == 7, "Buffer compatibility modes")
    else:
        require("bufferCompat" not in rows, "Android-only upload control")
    for key, value in defaults.items():
        require(rows[key]["default"] == value, "Unexpected default for " + key)
    require(rows["fxaa"]["values"] == [0, 1, 2] and rows["fxaa"]["labels"][2] == "SMAA 1×", "AA choices")


def ios(project):
    folder = project / "work/build/r102/ios/mac-out"
    data = read_verified(folder / IPA, IPA_SHA)
    symbols = read_verified(folder / SYMBOLS, SYMBOLS_SHA)
    receipt = read_json(folder / "RESULT.json")
    aot, host = receipt["objects"]["aot"], receipt["objects"]["host"]
    trial = read_json(project / "work/ios-input-b96/mac-out/RESULT.json")
    prior_objects = trial["objects"]
    require(trial["baselineIpaSha256"] == entry(prior(project, ".ipa"))["sha256"]
            and trial["ipa"]["sha256"] == receipt["baselineIpaSha256"] ==
            "e4e605d66cb1c920c65942da276151595dd655135bb13748ad922aff7e1d79ab"
            and trial["uuid"] == IOS_UUID and trial["build"] == 96
            and prior_objects["aot"]["unchanged"] == 806 and prior_objects["host"]["unchanged"] == 69
            and set(prior_objects["host"]["changed"]) == {"DS2CompactPad.m", "ios_main.m"},
            "Unexpected input changes since R1.0.0")
    require(aot["unchanged"] == aot["count"] == 806 and not aot["changed"]
            and host["unchanged"] == host["count"] == 71 and not host["changed"]
            and receipt["strictAdHocValid"] and receipt["uuid"] == IOS_UUID
            and receipt["version"] == VERSION and receipt["build"] == BUILD
            and receipt["machODifference"]["changedMachOBytes"] == "LC_CODE_SIGNATURE payload only",
            "Unexpected iOS code change from the tested build")
    for key, log, count in (("firstPlay", "fixture.log", 2), ("macChecks", "mac-checks.log", 15)):
        lines = (folder / log).read_text(encoding="utf-8").splitlines()
        require(receipt["fixtures"][key] == {"exitCode": 0, "log": log}
                and sum(line.startswith("PASS ") for line in lines) == count
                and not any(line.startswith("FAIL") for line in lines), "Failed iOS checks")
    with ZipFile(BytesIO(data)) as z, ZipFile(BytesIO(prior(project, ".ipa"))) as previous, \
            ZipFile(BytesIO(symbols)) as syms:
        compare(z, previous, {APP + n for n in ("DS2Game", "Info.plist", "_CodeSignature/CodeResources",
                "ds2-help.en.txt", "ds2-help.zh.txt")})
        verify_crc(syms)
        require(sorted(syms.namelist()) == sorted(["DS2Game.map", "DS2Game.unstripped", "ios.rsp", "objects.txt"]),
                "Symbols archive contents")
        info = plistlib.loads(z.read(APP + "Info.plist"))
        require((info["CFBundleIdentifier"], info["CFBundleDisplayName"], info["CFBundleShortVersionString"],
                 info["CFBundleVersion"], info["MinimumOSVersion"]) ==
                ("com.somjs.ds2.ios.lc", "DeadSpace2Port", VERSION, str(BUILD), "15.0"), "IPA metadata")
        binary = checked_entry(z, APP + "DS2Game")
        require(macho_uuid(binary) == macho_uuid(syms.read("DS2Game.unstripped")) == IOS_UUID, "Symbol UUID")
        require(b"DS2.FirstPlay.confirmed" in binary and b"[ios] DeadSpace2Port R%s (%s) launch" in binary and
                b"CoreMotion" in binary and info.get("NSMotionUsageDescription") and
                b"[ios-depth]" in binary and b"[r094-" not in binary and b"ch1-live-" not in binary, "iOS content")
        require(all(marker in binary for marker in (b"[input96] gap interact", b"[input96] hardware poll",
                                                     b"[input96] sprint gyroTurn")), "Missing input fixes")
        for name in ("ds2-settings.json", "ds2-settings.en.json"):
            verify_settings(z.read(APP + name))
            verify_controls(z.read(APP + name), True)
        require(b"[smaa] pipeline" in binary and b"[look91]" in binary and
                b"SMAA" in z.read(APP + "Notices.txt"), "Missing SMAA or motion support")
    return data, symbols, {"bundleId": info["CFBundleIdentifier"], "build": BUILD, "uuid": IOS_UUID, "antiAliasing": "SMAA 1x"}


def kit(platform, installer, data, guides, notes):
    members = {installer: data, **guides, "release-notes.md": notes}
    members["SHA256SUMS.txt"] = checksums(members)
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for name, content in members.items():
            info = ZipInfo(name, (2026, 12, 28, 0, 0, 0))
            archive.writestr(info, content, ZIP_STORED if name == installer else ZIP_DEFLATED)
    zipped = output.getvalue()
    with ZipFile(BytesIO(zipped)) as archive:
        verify_crc(archive)
        require(archive.namelist() == list(members) and all(archive.read(k) == v for k, v in members.items()),
                f"Unexpected {platform} tester content")
    return f"SomJs-DS2-{platform}-{TAG}-Tester.zip", zipped


def render_guide(lang):
    data = guide(lang, TAG)
    # Keep package IDs, long preset names and English words within narrow table cells.
    style = b"td,th,h1,h2,h3,li,p{overflow-wrap:anywhere} @media(max-width:480px){td,th{padding:.45em;font-size:.93rem}}"
    require(data.count(b"</style>") == 1, "Guide layout template")
    return data.replace(b"</style>", style + b"</style>")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="Local project with signed packages and their build records")
    parser.add_argument("--output", type=Path, help="Optional empty directory for a verification build")
    args = parser.parse_args()
    project = args.project.resolve()
    apk, android_info = android(project)
    ipa, symbols, ios_info = ios(project)
    print("PASS Android and iOS payloads, metadata and paired symbols")
    index = read_json(ROOT / "community-controls/index.json")
    for platform, name in (("android", APK), ("ios", IPA)):
        item = index[platform]
        require((item["tag"], item["version"], item["asset"]) == (TAG, VERSION, name)
                and item["url"].endswith("/releases/tag/" + TAG) and item["notesZh"]
                and item["notesEn"] and item["notes"] == " ".join(item["notesEn"]), platform + " update index")
    notes = (DOCS / "r1.0.2-release-notes.md").read_bytes()
    guides = {f"DS2-{TAG}-Guide.{lang}.html": render_guide(lang) for lang in ("en", "zh-Hans")}
    for doc in [notes, *guides.values()]:
        for word in (VERSION, str(BUILD), "SMAA 1×", "DV", "DS2-log-", "DS2-iOS-diagnostics-"):
            require(word.encode() in doc, "Missing guide content " + word)
    for lang, statement in (("zh-Hans", "本版本没有额外图形修复。"),
                            ("en", "This release contains no additional graphics fixes.")):
        guide_data = guides[f"DS2-{TAG}-Guide.{lang}.html"]
        require(statement.encode() in notes and statement.encode() in guide_data, "Graphics scope")
        for word in ("865", "FXAA", "Latter_Brilliant"):
            require(word.encode() in guide_data, "Missing control or graphics help")
    guides[GUIDE + ".html"] = offline_page(TAG)
    require(GUIDE == f"DS2-{TAG}-Latter-Brilliant", "Unexpected control guide version")
    files = {APK: apk, IPA: ipa, SYMBOLS: symbols, **guides}
    files.update([kit("Android", APK, apk, guides, notes), kit("iOS", IPA, ipa, guides, notes)])
    for lang, checksum in ART.items():
        name = f"{GUIDE}.{lang}.png"
        files[name] = read_verified(project / "work/build/r102/lb" / name, checksum)
    files["SHA256SUMS.txt"] = checksums(files)
    dist = args.output or (project / "deliverables" / TAG)
    dist.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        target = dist / name
        if not target.exists():
            with target.open("xb") as f:
                f.write(content)
        read_verified(target, entry(content)["sha256"])
    require(set(p.name for p in dist.iterdir()) == set(files), "Unexpected release files")
    record = {"tag": TAG, "title": TAG + " 正式版", "version": VERSION, "channel": "stable",
              "displayName": "DeadSpace2Port", "android": android_info, "ios": ios_info,
              "testControlScheme": "Latter_Brilliant compat",
              "files": {name: entry(data) for name, data in files.items()}}
    (DOCS / (TAG + ".json")).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                                        encoding="utf-8", newline="\n")
    print(f"PASS {TAG} {len(files)} assets, bilingual guides, both tester kits and checksums")


if __name__ == "__main__":
    main()
