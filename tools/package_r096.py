"""Verify the camera, touch and anti-aliasing update and assemble the Android and iOS R0.9.6 release."""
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

TAG, VERSION = "R0.9.6", "0.85.6"
GUIDE = f"DS2-{TAG}-Latter-Brilliant"
DOCS = ROOT / "docs/versions"
APK = f"SomJs-DS2-Android-arm64-{VERSION}.apk"
IPA = f"SomJs-DS2-arm64-iOS-{VERSION}-{TAG}-LC.ipa"
SYMBOLS = f"SomJs-DS2-iOS-{TAG}-LC-symbols.zip"
APK_SHA = "9726a0accb2b456de974b0edf8824e87740d598ef4bf58de600dfb123c6f6289"
LIB_SHA = "3e6bec373f5c58302f1b250d021c113c41243590775c1b161e72776d7ce4651f"
IPA_SHA = "232292ae7fa5b4cff763ccc4af308035eba9b02c439472462b43a1e1e1ad269d"
SYMBOLS_SHA = "cabac6a9b603f652e43272a7986e3b7c5b02543580bf2eb931ee3a0a94461ecb"
IOS_UUID = "EF36E8A8-3B09-3505-8F67-0801A129C5BC"
ART = {
    "en": "2171d22d4f2a5804184af225820ee7a753d435539e0d364b3150a55784959ae8",
    "zh-Hans": "54283809a46716290b39955c56dedef9a7f6f9cc7b491a8675ced9e7049f2730"
}


def read_json(path):
    return json.loads(path.read_bytes())


def prior(project, extension):
    old = read_json(DOCS / "R0.9.5.json")["files"]
    name, = [key for key in old if key.endswith(extension)]
    source = project / "work/build/r095" / ("android" if extension == ".apk" else "ios/mac-out")
    return read_verified(source / name, old[name]["sha256"])


def android(project):
    folder = project / "work/build/r096/android"
    data = read_verified(folder / APK, APK_SHA)
    meta = read_json(folder / "package.json")
    require((meta["application_id"], meta["version"], meta["code"], meta["signer"],
             meta["sha256"], meta["fixture"]) ==
            ("com.somjs.ds2.android", VERSION, 92, ANDROID_CERT, APK_SHA, False), "Android receipt")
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
        require(b"smaa96Notice" in z.read("classes.dex"), "Android migration notice")
    return data, {"packageId": meta["application_id"], "build": 92, "signer": ANDROID_CERT,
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
    for key, value in defaults.items():
        require(rows[key]["default"] == value, "Unexpected default for " + key)
    require(rows["fxaa"]["values"] == [0, 1, 2] and rows["fxaa"]["labels"][2] == "SMAA 1×", "AA choices")


def ios(project):
    folder = project / "work/build/r096/ios/mac-out"
    data = read_verified(folder / IPA, IPA_SHA)
    symbols = read_verified(folder / SYMBOLS, SYMBOLS_SHA)
    receipt = read_json(folder / "RESULT.json")
    aot, host = receipt["objects"]["aot"], receipt["objects"]["host"]
    require(aot["unchanged"] == 800 and host["unchanged"] == 64 and
            set(aot["changed"]) == {f"functions_{n:04}" for n in (272, 366, 369, 441, 504, 505)} and
            set(host["changed"]) == {"DS2CompactPad.m", "DS2Preferences.m", "d3d9_gl.c", "files.c",
                                     "input.c", "postfx.c", "ios_main.m"} and
            receipt["strictAdHocValid"] and receipt["coreMotion"] and receipt["uuid"] == IOS_UUID and
            len(receipt["fixture"]) == 9 and all(v.startswith("PASS ") for v in receipt["fixture"]),
            "Unexpected changes from iOS build 39 or failed checks")
    with ZipFile(BytesIO(data)) as z, ZipFile(BytesIO(prior(project, ".ipa"))) as previous, \
            ZipFile(BytesIO(symbols)) as syms:
        compare(z, previous, {APP + n for n in ("DS2Game", "Info.plist", "_CodeSignature/CodeResources",
                "Notices.txt", "ds2-help.en.txt", "ds2-help.zh.txt", "ds2-settings.en.json", "ds2-settings.json")})
        verify_crc(syms)
        require(sorted(syms.namelist()) == sorted(["DS2Game.map", "DS2Game.unstripped", "ios.rsp", "objects.txt"]),
                "Symbols archive contents")
        info = plistlib.loads(z.read(APP + "Info.plist"))
        require((info["CFBundleIdentifier"], info["CFBundleDisplayName"], info["CFBundleShortVersionString"],
                 info["CFBundleVersion"], info["MinimumOSVersion"]) ==
                ("com.somjs.ds2.ios.lc", "DeadSpace2Port", VERSION, "40", "15.0"), "IPA metadata")
        binary = checked_entry(z, APP + "DS2Game")
        require(macho_uuid(binary) == macho_uuid(syms.read("DS2Game.unstripped")) == IOS_UUID, "Symbol UUID")
        require(b"R0.9.6 LC\0" in binary and b"R0.9.6 0.85.6 launch" in binary and
                b"[ios-depth]" in binary and b"[r094-" not in binary and b"ch1-live-" not in binary, "iOS content")
        for name in ("ds2-settings.json", "ds2-settings.en.json"):
            verify_settings(z.read(APP + name))
            verify_controls(z.read(APP + name), True)
        require(b"[smaa] pipeline" in binary and b"[look91]" in binary and
                b"SMAA" in z.read(APP + "Notices.txt"), "Missing SMAA or motion support")
    return data, symbols, {"bundleId": info["CFBundleIdentifier"], "build": 40, "uuid": IOS_UUID, "antiAliasing": "SMAA 1x"}


def kit(platform, installer, data, guides, notes):
    members = {installer: data, **guides, "release-notes.md": notes}
    members["SHA256SUMS.txt"] = checksums(members)
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for name, content in members.items():
            info = ZipInfo(name, (2026, 12, 26, 0, 0, 0))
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
    project = parser.parse_args().project.resolve()
    apk, android_info = android(project)
    ipa, symbols, ios_info = ios(project)
    print("PASS Android and iOS payloads, metadata and paired symbols")
    index = read_json(ROOT / "community-controls/index.json")
    for platform, name in (("android", APK), ("ios", IPA)):
        item = index[platform]
        require((item["tag"], item["version"], item["asset"]) == (TAG, VERSION, name)
                and item["url"].endswith("/releases/tag/" + TAG) and item["notesZh"]
                and item["notesEn"] and item["notes"] == " ".join(item["notesEn"]), platform + " update index")
    notes = (DOCS / "r0.9.6-release-notes.md").read_bytes()
    guides = {f"DS2-{TAG}-Guide.{lang}.html": render_guide(lang) for lang in ("en", "zh-Hans")}
    for doc in [notes, *guides.values()]:
        for word in (VERSION, "92", "40", "SMAA 1×", "Latter_Brilliant", "DS2-log-", "DS2-iOS-diagnostics-", "FXAA"):
            require(word.encode() in doc, "Missing guide content " + word)
    guides[GUIDE + ".html"] = offline_page(TAG)
    files = {APK: apk, IPA: ipa, SYMBOLS: symbols, **guides}
    files.update([kit("Android", APK, apk, guides, notes), kit("iOS", IPA, ipa, guides, notes)])
    for lang, checksum in ART.items():
        name = f"{GUIDE}.{lang}.png"
        files[name] = read_verified(project / "work/build/r096/lb" / name, checksum)
    files["SHA256SUMS.txt"] = checksums(files)
    dist = project / "deliverables" / TAG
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
