"""Verify and assemble the Android and iOS 1.0.5 release with horizontal camera movement restored."""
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

RELEASE = json.loads((ROOT / "work/r105/version.json").read_bytes())
VERSION, BUILD = RELEASE["version"], RELEASE["build"]
TAG = "R" + VERSION
require((TAG, BUILD) == ("R1.0.5", 101), "Release coordinates")
GUIDE = f"DS2-{TAG}-Latter-Brilliant"
DOCS = ROOT / "docs/versions"
APK = f"SomJs-DS2-Android-arm64-{VERSION}.apk"
IPA = f"SomJs-DS2-arm64-iOS-{VERSION}-{TAG}-LC.ipa"
SYMBOLS = f"SomJs-DS2-iOS-{TAG}-LC-symbols.zip"
APK_SHA = "310d2c328772d9ac14fbafdb873d7c42314739492be5024161ed94712694c5b5"
LIB_SHA = "20cb73ce00bda1cef56c68b11545ed23c91f3e0908ed1f13a58cc9bed948d07c"
ANGLE_SHA = "3e5ed641f2833e7544e7bdc0d73b7bd497b96d6c357f8a7562c5b94f53dc36c1"
IPA_SHA = "0709b8ad1ab2cf266a2843f9c6e3f1a7097f86c5c301b551f9f053d200fc1665"
SYMBOLS_SHA = "76d5eba522d0ee3687d35c2ca3fc1128de31fd574eabd17c246e711777789594"
IOS_UUID = "49891F01-C253-3F75-80C1-821FF856DF19"
ART = {
    "en": "5175490b2af0ed4211945a7a722de6081d3405c7c637aad6cec994de91ca9920",
    "zh-Hans": "8d251d699f3dcc61fe7bd4667c0ae904a2ceed76fa13ca55946f817591e71548"
}
STICK = {"default": "original", "initialTenths": 120, "rangeTenths": [0, 400], "buttonStepTenths": 10}


def read_json(path):
    return json.loads(path.read_bytes())


def prior(project, extension):
    old = read_json(DOCS / "R1.0.4.json")["files"]
    name, = [key for key in old if key.endswith(extension)]
    source = project / "work/build/r104" / ("android" if extension == ".apk" else "ios/mac-out")
    return read_verified(source / name, old[name]["sha256"])


def android(project):
    folder = project / "work/build/r105/android"
    data = read_verified(folder / APK, APK_SHA)
    meta = read_json(folder / "package.json")
    require((meta["package"], meta["version"], meta["code"], meta["signer"],
             meta["sha256"], meta["base"]) ==
            ("com.somjs.ds2.android", VERSION, BUILD, ANDROID_CERT, APK_SHA,
             entry(prior(project, ".apk"))["sha256"]), "Android receipt")
    signed = {"AndroidManifest.xml", "META-INF/MANIFEST.MF", "META-INF/DS2.RSA", "META-INF/DS2.SF"}
    lib = "lib/arm64-v8a/libds2.so"
    with ZipFile(BytesIO(data)) as z, ZipFile(BytesIO(prior(project, ".apk"))) as previous:
        verify_crc(z)
        vk = "lib/arm64-v8a/libds2angle.so"
        require(len(z.namelist()) == len(set(z.namelist())) and
                set(z.namelist()) == set(previous.namelist()), "Unexpected APK members")
        changes = {n for n in previous.namelist() if z.read(n) != previous.read(n)}
        require(changes == signed | {lib},
                "Unexpected APK changes")
        angle = z.read(vk)
        require(entry(angle)["sha256"] == ANGLE_SHA and meta["align16k"]
                and angle.startswith(bytes.fromhex("7f454c460201")) and angle[18:20] == bytes([183, 0])
                and b"ds2_angle_proc" in angle, "Private arm64 ANGLE library")
        notices = z.read("assets/Notices.txt")
        old_notices = previous.read("assets/Notices.txt")
        require(notices == old_notices and angle == previous.read(vk), "ANGLE or license mismatch")
        native = checked_entry(z, lib)
        require(entry(native)["sha256"] == LIB_SHA, "Wrong Android native library")
        require(b"ds2DF24(" in native and b"[r094-" not in native, "Unexpected probe or shader")
        settings = z.read("assets/ds2-settings.json")
        verify_settings(settings)
        verify_controls(settings, False)
        require(settings == previous.read("assets/ds2-settings.json"), "Unexpected settings change")
        require(b"[ds2-ring]" not in native, "Audio experiment found")
        dex = z.read("classes.dex")
        require(entry(dex)["sha256"] == "1c77ece433f9e0718f72d158f7c70bfd42e182e018a74344d10fd01b238d1fa5",
                "DEX differs from the tested settings and launcher")
        require(all(t in dex for t in (b"smaa96Notice", b"ds2_first_play", b"Troubleshooting",
                                       b"Sync map", b"Confirm and play", b"Export diagnostics",
                                       b"Vulkan (ANGLE) active", b"Using system GLES", b"nativeBackendState")),
                "Missing Android launcher feature")
        require(all(t in native for t in (b"libds2angle.so", b"programs-angle-vk", b"probe-passed",
                                          b"requested=system-gles active=system-gles reason=default")),
                "Renderer selection and isolated cache")
        require(all(t in dex for t in (b"padRightCustom", b"padRightTenths", b"nativePadReport",
                                       b"Controller right stick dead zone", b"nativeGamepadMotion")),
                "Missing physical controller options")
        require(b"nativeGamepadMotion" in native and b"pad100 rightDeadzoneTenths" in native,
                "Missing controller timing")
        require(b"[buffer-time]" in native and b"[buffer-mode]" in native, "Buffer diagnostics")
    return data, {"packageId": meta["package"], "build": BUILD, "signer": ANDROID_CERT,
                  "nativeSha256": LIB_SHA, "angleSha256": ANGLE_SHA,
                  "defaultBackend": "System GLES", "experimentalBackend": "Vulkan (ANGLE)",
                  "bufferModes": 13, "diagnosticModes": 3,
                  "physicalRightStick": STICK, "gameVibrationDefault": False, "antiAliasing": "SMAA 1x"}


def verify_controls(data, ios):
    spec = json.loads(data)
    base, touch = spec["items"], spec.get("lookItems", [])
    require((len(base), len(touch)) == ((29, 6) if ios else (48, 0)), "Settings ABI")
    rows = {x["id"]: x for x in base + touch}
    require(len(rows) == len(base) + len(touch), "Repeated option")
    defaults = {"kinesisLock": 0, "flightSensitivity": 0, "kinesisSensitivity": 0,
                "directLook": 2, "gyroMode": 0, "gyroSpeed": 100, "fxaa": 2, "mode": 3}
    if not ios:
        defaults.update(rumbleEnabled=0, rumbleMode=0, rumbleStrength=70, bufferCompat=0, stripeProbe=0, renderBackend=0)
        require(rows["bufferCompat"]["values"] == [0, 5, 2, 1, 6, 3, 4, *range(7, 16)]
                and len(rows["bufferCompat"]["labels"]) == 16, "Buffer compatibility modes")
        require(rows["renderBackend"]["values"] == [0, 1], "Backend selection")
    else:
        require("bufferCompat" not in rows, "Android-only upload control")
    for key, value in defaults.items():
        require(rows[key]["default"] == value, "Unexpected default for " + key)
    require(rows["fxaa"]["values"] == [0, 1, 2] and rows["fxaa"]["labels"][2] == "SMAA 1×", "AA choices")


def ios(project):
    folder = project / "work/build/r105/ios/mac-out"
    data = read_verified(folder / IPA, IPA_SHA)
    symbols = read_verified(folder / SYMBOLS, SYMBOLS_SHA)
    receipt = read_json(folder / "RESULT.json")
    aot, host = receipt["objects"]["aot"], receipt["objects"]["host"]
    require(receipt["baselineIpaSha256"] == "92fd0b95d552637552cba37a1de790476622a991efcbe5e7023fe107c4d5e385"
            and receipt["baselineUuid"] == IOS_UUID, "YawFix baseline")
    require(aot["unchanged"] == aot["count"] == 806 and not aot["changed"]
            and host["unchanged"] == host["count"] == 71 and not host["changed"]
            and receipt["strictAdHocValid"] and receipt["uuid"] == IOS_UUID
            and receipt["version"] == VERSION and receipt["build"] == BUILD,
            "Unexpected changes since the iOS YawFix build")
    require({k: v["insertions"] for k, v in receipt["retainedYawFix"].items()}
            == {"functions_0504.c": 3, "functions_0505.c": 14}, "Missing yaw fix")
    for key, log, count in (("firstPlay", "fixture.log", 2), ("macChecks", "mac-checks.log", 18),
                            ("stick", "stick-mac.log", 1)):
        lines = (folder / log).read_text(encoding="utf-8").splitlines()
        require(receipt["fixtures"][key] == {"exitCode": 0, "log": log}
                and sum(line.startswith("PASS ") for line in lines) == count
                and not any(line.startswith("FAIL") for line in lines), "Failed iOS checks")
    with ZipFile(BytesIO(data)) as z, ZipFile(BytesIO(prior(project, ".ipa"))) as previous, \
            ZipFile(BytesIO(symbols)) as syms:
        compare(z, previous, {APP + n for n in ("DS2Game", "Info.plist", "_CodeSignature/CodeResources")})
        old_info = plistlib.loads(previous.read(APP + "Info.plist"))
        old_info.update(CFBundleShortVersionString=VERSION, CFBundleVersion=str(BUILD))
        require(old_info == plistlib.loads(z.read(APP + "Info.plist")), "Unexpected plist change")
        verify_crc(syms)
        require(sorted(syms.namelist()) == sorted(["DS2Game.map", "DS2Game.unstripped", "ios.rsp", "objects.txt"]),
                "Symbols archive contents")
        info = plistlib.loads(z.read(APP + "Info.plist"))
        require((info["CFBundleIdentifier"], info["CFBundleDisplayName"], info["CFBundleShortVersionString"],
                 info["CFBundleVersion"], info["MinimumOSVersion"]) ==
                ("com.somjs.ds2.ios.lc", "DeadSpace2Port", VERSION, str(BUILD), "15.0"), "IPA metadata")
        binary = checked_entry(z, APP + "DS2Game")
        require(all(t in binary for t in (b"padRightCustom", b"padRightTenths", b"[pad100] rightDeadzoneTenths")),
                "Missing iOS stick preferences or log")
        for lang, text in (("en", "Right stick dead zone"), ("zh", "右摇杆死区")):
            help_data = z.read(APP + "ds2-help." + lang + ".txt")
            require(text.encode() in help_data and b"12%" in help_data, "Missing stick controls help")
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
    return data, symbols, {"bundleId": info["CFBundleIdentifier"], "build": BUILD, "uuid": IOS_UUID,
                           "physicalRightStick": STICK, "antiAliasing": "SMAA 1x"}


def kit(platform, installer, data, guides, notes):
    members = {installer: data, **guides, "release-notes.md": notes}
    members["SHA256SUMS.txt"] = checksums(members)
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for name, content in members.items():
            info = ZipInfo(name, (2026, 12, 29, 0, 0, 0))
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
    notes = (DOCS / "r1.0.5-release-notes.md").read_bytes()
    guides = {f"DS2-{TAG}-Guide.{lang}.html": render_guide(lang) for lang in ("en", "zh-Hans")}
    for doc in [notes, *guides.values()]:
        for word in (VERSION, str(BUILD), "12%", "0.1", "0–40%", "SMAA 1×", "DV", "DS2-log-", "DS2-iOS-diagnostics-"):
            require(word.encode() in doc, "Missing guide content " + word)
    for lang, statement in (("zh-Hans", "系统 GLES"), ("en", "System GLES")):
        guide_data = guides[f"DS2-{TAG}-Guide.{lang}.html"]
        require(statement.encode() in notes and statement.encode() in guide_data, "Graphics scope")
        stick_label = "右摇杆死区" if lang == "zh-Hans" else "right stick dead zone"
        require(("水平" if lang == "zh-Hans" else "horizontal").encode() in guide_data and stick_label.encode() in guide_data and stick_label.encode() in notes, "Missing stick guidance")
        for word in ("865", "FXAA", "Latter_Brilliant", "Vulkan", "ANGLE", "active=angle-vulkan"):
            require(word.encode() in guide_data, "Missing control or graphics help")
    guides[GUIDE + ".html"] = offline_page(TAG)
    require(GUIDE == f"DS2-{TAG}-Latter-Brilliant", "Unexpected control guide version")
    files = {APK: apk, IPA: ipa, SYMBOLS: symbols, **guides}
    files.update([kit("Android", APK, apk, guides, notes), kit("iOS", IPA, ipa, guides, notes)])
    for lang, checksum in ART.items():
        name = f"{GUIDE}.{lang}.png"
        files[name] = read_verified(project / "work/build/r105/lb" / name, checksum)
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
