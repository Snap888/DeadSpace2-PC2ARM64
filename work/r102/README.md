# R1.0.2 · Android and iOS 1.0.2 (97)

本版本没有额外图形修复。Android 合入 DV 无重力开火键修复。iOS 合入 SomJs 和 DV 交互、切换手柄、右摇杆及移动中陀螺仪修复。两端均使用 [version.json](version.json)。[更新说明](../../docs/versions/r1.0.2-release-notes.md) 记录了操作方法与仍需实机验证的场景。

## Reproduce the changes from R1.0.0

Use Python 3.10+ and Git. Run these checks from the repository root with the original build sources. The Android root contains `src/SomPad.java` and the iOS root contains `ios/`. The checks apply and reverse each patch in scratch space, then verify the hashes in [source-sha256.json](source-sha256.json).

```sh
python work/r102/verify.py android /path/to/android-build-root
python work/r102/verify.py ios /path/to/ios-build-root
```

Generate the Android manifest with the paired version and build. The iOS patch includes the matching Info.plist. The packager at `tools/package_r102.py` expects the signed apps, build verification records, previous signed apps and rendered control guides. The patches do not contain game data, generated game functions or signing material.

## Scope and verification

- Android changes the visibility and hit testing of the shared DV strike control. Zero-G tests cover Fire and Launch, custom positioning, hidden controls, cancellation and layout changes. The signed APK has the same native library as R1.0.0 and the same DEX as the tested build 96.
- iOS changes touch input and physical controller sampling, adds limited diagnostic events and updates the bilingual help. Offline tests exercise the input bridge through XInputGetState. All 806 AOT and 71 host objects match build 96. Compared with R1.0.0, only the compact touch pad and launcher host objects changed.
- This release contains no additional graphics fixes. No on-device regression run was performed for build 97. The first locker and Elite Series 2 reports still need confirmation on the affected hardware.
