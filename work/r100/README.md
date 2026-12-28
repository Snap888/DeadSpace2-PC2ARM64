# R1.0.0 · DeadSpace2Port 1.0.0 (95)

Android 与 iOS 共用 [version.json](version.json)。本目录提供从 R0.9.6 到正式构建 95 的启动器和宿主增量。[版本记录](../../docs/versions/R1.0.0.json) 列出 11 个附件及 SHA-256。[更新说明](../../docs/versions/r1.0.0-release-notes.md) 包含两端的操作路径与已知问题。

两端仅在提示可见且拥有前台焦点时累计 5 秒，确认成功后写入一次性标记。Android 的缓冲设置按界面顺序使用持久值 `0, 5, 2, 1, 6, 3, 4`。旧值 1 仍使用有序上传。诊断项默认收起，导出入口保留。iOS 沿用原有渲染路径。

## Reproduction

The patches cover the launcher and host changes since R0.9.6. The manifest records the expected bytes, including any text normalization. Use Python 3.10+ and Git. Run the commands below from the repository root on matching R0.9.6 sources. The checker works in a temporary directory and verifies both directions.

```sh
python work/r100/verify.py android /path/to/android-build-root
python work/r100/verify.py ios /path/to/ios-build-root
```

The Android input contains the host files at its root and the launcher sources under `src/`. The iOS input contains `ios/`. Use the version and build in `version.json` when generating the Android manifest. Confirm the same values in the packaged iOS Info.plist. The pairing check uses 1.0.0 and build 95, including upgrades from the earlier build 94. The release packager `tools/package_r100.py` expects signed local builds, their verification records and the prior signed pair. The patches contain no signing material, game data or generated game functions.

## Android diagnostics

Only partial NOOVERWRITE uploads use the selectable paths. Full writes and discards keep their previous behavior. The four numbered choices use the original path, synchronized mapping, a staging buffer and ordered uploads respectively. On detected upload failures the experimental paths can switch to `ordered-fallback`. Timing only preserves the original path. Index only and Vertex only isolate one buffer type at a time.

Use `python tools/compare_buffers.py ordered.zip sync.zip staged.zip` on privately collected diagnostics. Each session is reported separately. Keep the same scene and quality settings. The tool reports the worst observed window's P95. CPU intervals and upload durations alone cannot establish GPU time or the cause of a stall.

## Verification scope

- Tested the five-second boundary, loss of focus, cancellation, repeated confirmation and persistence. Exercised old and current update prompts, both languages, control preferences and the buffer choices offline.
- Checked the Android signing identity, 16 KiB APK alignment, paired iOS UUIDs, package contents, checksums and the forward and reverse source patches.
- The Android host path was exercised with desktop GLES backends. Neither phone platform was retested on hardware for this release. The alternative modes still need a comparison on the affected Snapdragon 865 device.
