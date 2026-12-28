"""Verify and assemble the Android and iOS 1.0.0 release with first-play tips and diagnostics."""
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

RELEASE = json.loads((ROOT / "work/r100/version.json").read_bytes())
VERSION, BUILD = RELEASE["version"], RELEASE["build"]
TAG = "R" + VERSION
require((TAG, BUILD) == ("R1.0.0", 95), "Release coordinates")
GUIDE = f"DS2-{TAG}-Latter-Brilliant"
DOCS = ROOT / "docs/versions"
APK = f"SomJs-DS2-Android-arm64-{VERSION}.apk"
IPA = f"SomJs-DS2-arm64-iOS-{VERSION}-{TAG}-LC.ipa"
SYMBOLS = f"SomJs-DS2-iOS-{TAG}-LC-symbols.zip"
APK_SHA = "8ff4d3605e95ad7aab3ef20b43ca9f8d6edb5c18ca5abbffecaa6376a5da0ed5"
LIB_SHA = "b79dd01d1afe0ed25327334ff2d8575ad00d56685b63f21b2f9d7ccf79a45805"
IPA_SHA = "4782ece710bd2800fcdfed61fd83c63562c22444aa5f2565e68d2afff78b6d41"
SYMBOLS_SHA = "58de8e09b157c9cdaf2e603b654c432813efa1f051c82903e283af69ab7a741a"
IOS_UUID = "79A74521-EB02-30A7-A371-B9FFAB8CFC68"
ART = {
    "en": "31e4abd1d45de06eb3abb5a567fd8821a262e3f1a6baaa0dab08a4e70aff9edc",
    "zh-Hans": "6d0531018dadc4ddbba8b6fe111b0f0bcc3cf789fbd1ca6ba0e9c0ea5430ad17"
}


def read_json(path):
    return json.loads(path.read_bytes())


def prior(project, extension):
    old = read_json(DOCS / "R0.9.6.json")["files"]
    name, = [key for key in old if key.endswith(extension)]
    source = project / "work/build/r096" / ("android" if extension == ".apk" else "ios/mac-out")
    return read_verified(source / name, old[name]["sha256"])


def android(project):
    folder = project / "work/build/r100/android"
    data = read_verified(folder / APK, APK_SHA)
    meta = read_json(folder / "package.json")
    require((meta["application_id"], meta["version"], meta["code"], meta["signer"],
             meta["sha256"], meta["fixture"]) ==
            ("com.somjs.ds2.android", VERSION, BUILD, ANDROID_CERT, APK_SHA, False), "Android receipt")
    signed = {"AndroidManifest.xml", "META-INF/MANIFEST.MF", "META-INF/DS2.RSA", "META-INF/DS2.SF"}
    lib = "lib/arm64-v8a/libds2.so"
    with ZipFile(BytesIO(data)) as z, ZipFile(BytesIO(prior(project, ".apk"))) as previous:
        compare(z, previous, signed | {lib, "classes.dex", "assets/ds2-settings.json"})
        native = checked_entry(z, lib)
        require(entry(native)["sha256"] == LIB_SHA, "Wrong Android renderer")
        require(b"ds2DF24(" in native and b"[r094-" not in native, "Unexpected probe or shader")
        settings = z.read("assets/ds2-settings.json")
        verify_settings(settings)
        verify_controls(settings, False)
        dex = z.read("classes.dex")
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
    folder = project / "work/build/r100/ios/mac-out"
    data = read_verified(folder / IPA, IPA_SHA)
    symbols = read_verified(folder / SYMBOLS, SYMBOLS_SHA)
    receipt = read_json(folder / "RESULT.json")
    aot, host = receipt["objects"]["aot"], receipt["objects"]["host"]
    require(aot["unchanged"] == aot["count"] == 806 and not aot["changed"] and
            host["unchanged"] == 70 and host["count"] == 71 and set(host["changed"]) == {"ios_main.m"}
            and receipt["strictAdHocValid"] and receipt["uuid"] == IOS_UUID
            and receipt["version"] == VERSION and receipt["build"] == BUILD
            and receipt["startupLog"]["renderedVersion"] == f"{TAG} ({BUILD})"
            and len(receipt["fixture"]) == 2 and len(receipt["macChecks"]) == 12
            and all(v.startswith("PASS ") for v in receipt["fixture"] + receipt["macChecks"]),
            "Unexpected changes from build 94 or failed iOS checks")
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
    notes = (DOCS / "r1.0.0-release-notes.md").read_bytes()
    guides = {f"DS2-{TAG}-Guide.{lang}.html": render_guide(lang) for lang in ("en", "zh-Hans")}
    for doc in [notes, *guides.values()]:
        for word in (VERSION, str(BUILD), "865", "4", "SMAA 1×", "Latter_Brilliant", "DS2-log-", "DS2-iOS-diagnostics-", "FXAA"):
            require(word.encode() in doc, "Missing guide content " + word)
    guides[GUIDE + ".html"] = offline_page(TAG)
    require(GUIDE == f"DS2-{TAG}-Latter-Brilliant", "Unexpected control guide version")
    files = {APK: apk, IPA: ipa, SYMBOLS: symbols, **guides}
    files.update([kit("Android", APK, apk, guides, notes), kit("iOS", IPA, ipa, guides, notes)])
    for lang, checksum in ART.items():
        name = f"{GUIDE}.{lang}.png"
        files[name] = read_verified(project / "work/build/r100/lb" / name, checksum)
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
