# R0.9.6 · Touch controls and anti-aliasing

DeadSpace2Port 0.85.6 uses Android version code 92 and iOS build 40. The [release notes](../../docs/versions/r0.9.6-release-notes.md) cover the new controls, the one-time FXAA migration and known device issues.

The patches cover host-side changes since R0.9.5. They are intended for an existing port build environment. The generated game translation units, PC game data, signing keys and player saves are excluded. The source manifest records hashes for the six iOS generated units to help identify matching builds.

| Patch | Source layout | Changes |
| --- | --- | --- |
| [Android launcher](android-launcher.patch) | `src/*.java` and `ds2-settings.json` | Touch and motion controls, kinesis, workbench, settings migration and diagnostics |
| [Android host](android-host.patch) | Input and D3D host sources at the root | Camera input, buffer upload option and opt-in graphics sampling |
| [iOS host](ios-host.patch) | Build root containing `ios/` | Touch and motion controls, SMAA integration, launcher, settings and notices |

### Checking a patch

Use Python 3.10+ and Git. Place the R0.9.5 Android launcher's files and native host files together in one scratch root. For iOS, use the original R0.9.5 build root. Run these commands from this directory.

```sh
python verify.py android /path/to/android-inputs
python verify.py ios /path/to/ios-inputs
```

[The verifier](verify.py) checks the original source hashes, applies each patch in a temporary directory, checks the result and reverses the changes. For the two Android sources marked `beforeLF` in the [manifest](source-sha256.json), it checks the original CRLF bytes before normalizing to LF in the scratch copy. New files must be absent in the baseline.

Use the Android resource linker with version name 0.85.6 and code 92. The iOS integration reuses the Android SMAA include produced from the same inputs as the [shader translation tool](../r41/shaders.py). Match its digest in the manifest and keep the SMAA license in Notices.txt. The renderer falls back to the unfiltered image if initialization fails.
