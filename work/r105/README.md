# R1.0.5 · Horizontal camera movement

A horizontal right-stick input can have a nonzero yaw and zero pitch. In the normal chase camera, a control-flow change in the touch mixer sent that combination through the zero-input handler. Both templates now explicitly continue to the camera update when yaw is nonzero. Zero input still reaches the mixer so touch and gyro can supply movement.

The fix applies to 17 generated sites. Only two game objects change on each platform compared with R1.0.4. The launcher, dead zone settings, graphics and audio paths remain unchanged. The Android test build was confirmed by the player in [issue #2](https://github.com/SomJsA/DeadSpace2-PC2ARM64/issues/2#issuecomment-8164924459). The release builds were checked offline.

## Reproduce the template change

Use a working copy of the pre-fix look-control templates with LF line endings. The Android input is `stage.py` and the iOS input is `ios/delta/apply_to_clone.py`. The commands check file hashes, apply the patch to a temporary copy, then reverse it and verify the original bytes.

```
python work/r105/verify.py android <template-directory>
python work/r105/verify.py ios <template-directory>
```

Apply each platform patch once before generating the camera code. Regenerate and rebuild the two affected objects. Use version.json for the app version and build number. The offline packager in `tools/package_r105.py` checks the signed builds, receipts and prior release, then builds the installation kits and checksums.

## Controller check

Stand still in a location with free camera movement. With your weapon lowered, turn left and right, release the stick, then ease it from a diagonal into a purely horizontal turn. Repeat while walking. Check vertical movement and aiming separately. Keep the existing dead zone for the comparison.
