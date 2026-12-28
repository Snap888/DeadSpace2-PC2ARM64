# R1.0.3 · Android and iOS 1.0.3 (99)

本次以 R1.0.2（97）为基线。Android 增加可选的 Vulkan 后端与 5–13 档缓冲测试，默认仍使用系统 GLES。iOS 仅同步版本。使用方法见[中文指南](../../docs/versions/r1.0.3-guide.zh-Hans.md)和 [English guide](../../docs/versions/r1.0.3-guide.en.md)。

## Verify the patch set

Use Python 3.10+ and Git from the repository root with the R1.0.2 build inputs. The Android root has `src/`, `ds2-settings.json` and the renderer sources at top level. The iOS root has `ios/`. Each command applies and reverses the patches in scratch space and checks the hashes in [source-sha256.json](source-sha256.json).

```sh
python work/r103/verify.py android /path/to/android-build-root
python work/r103/verify.py ios /path/to/ios-build-root
```

Generate the Android manifest using [version.json](version.json). The iOS patch updates the same two version fields. The paired packager in [tools/package_r103.py](../../tools/package_r103.py) verifies both signed apps, the previous release, symbol pairing, settings and guides before creating the tester bundles. No game data or signing credentials are included.

## Optional Android backend

System GLES keeps the existing EGL startup order. The linker routes 136 EGL and GLES entries through the app's dispatch table. Selecting Vulkan loads the private ANGLE library. It checks an offscreen draw and readback before creating the game window. A recoverable startup failure releases the private context and tries System GLES. A crash during gameplay can still require a manual switch in the launcher. The ANGLE program cache is separate.

To build the private arm64 library, copy the four files in the [angle build directory](angle/buildangle.py) to a short, empty folder outside the repository. Set `ANDROID_NDK_HOME` to Windows NDK 29.0.14206865. Run the following from that folder with Python 3.10+ and network access for the pinned upstream downloads.

```sh
python -B fetch.py
python -B buildangle.py --gen --compile --link
```

The helper builds the Vulkan renderer from [AOSP ANGLE](https://android.googlesource.com/platform/external/angle/+/8b39631d6ab5a2efa21629c6fa94a80381720950/). Copy `libds2angle.so` to the arm64 library directory, compile `ds2_dispatch.c` with the other host sources and pass `@wrap.rsp` to the host link. Keep the [third-party notices](ANGLE-NOTICES.txt) with the app. Do not add a link dependency on the private library. The System GLES choice must run without loading it.

## Verification scope

- The Android package preserves the certificate, manifest permissions and existing defaults. The launcher checks cover both languages, two backends, 16 buffer choices, the sampling switch, saved settings and invalid input.
- The Windows host harness exercised the production C dispatch and startup selection. It covered 21 forced startup failures, 136 missing symbols, GLES 3.1 extension paths and 3.2, plus a desktop ANGLE Vulkan draw test across all 16 choices. The desktop driver and library differ from the packaged Android build.
- The iOS build retained all 806 AOT and 71 host objects. Its main binary changed only in the signature region. No Android or iOS device performance claim follows from these offline checks.

For private analysis, run `python tools/compare_buffers.py run-A.zip run-B.zip --last 4`. Use `--min-draws 1500` for a separate comparison of busy windows. Match the active backend, save, resolution and scene. A saved Vulkan preference alone does not prove that Vulkan ran. CPU upload timings do not measure GPU execution.
