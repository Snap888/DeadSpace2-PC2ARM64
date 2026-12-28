# DeadSpace2Port R1.0.4 · 1.0.4 (100)

[Release notes](../../docs/versions/r1.0.4-release-notes.md) · [Checksums](../../docs/versions/R1.0.4.json) · [R1.0.3 baseline](../r103/README.md)

The optional physical right stick setting is stored separately from the game settings schema. Both launchers default to the original response. The first custom radius is 12%. Values run from 0 to 400 in tenths of a percent. A disabled switch preserves the last valid choice.

The custom path maps the inner edge to the game's existing radial threshold of 8689 XInput units, then rejoins the existing response at 70% travel. The original path handles the rest. Neither path introduces a smoothing queue. Android falls back to its original mapping for unsupported axis ranges. The controls do not modify the touch or gyro paths.

## Verify the changes

Use the matching R1.0.3 files you already have. The Android directory contains `src/`, `ds2-settings.json` and the host `input.c` at its root. The iOS directory contains `ios/`. The verifier copies only the required files into a temporary directory and checks both forward and reverse application against `source-sha256.json`.

```
python work/r104/verify.py android <android-input-directory>
python work/r104/verify.py ios <ios-input-directory>
```

The Android launcher and input patches are separate. The iOS patch covers the controller path, preferences, help text and the bundle version. The patches contain the host changes only. The release packaging check in `tools/package_r104.py` expects local signed builds, their build receipts and matching R1.0.3 artifacts.

## Regression coverage

- Each platform exercised 401 settings × 16 directions × 1,001 travel positions. Checks include center, boundaries, full travel and restoration of the original response.
- Android replay also covered rapid reversal, held input, release, disconnection, independent triggers and buttons. Only the native input object changed. The optional diagnostic overlay records aggregate input timings.
- iOS retained all 806 AOT objects and 69 of 71 host objects. Only `ios_main.m` and `DS2Preferences.m` produced different host objects. Update checks, first-play confirmation, SMAA migration and 192 kinesis combinations passed.
- These checks are offline. Physical controller latency and drift depend on the device and connection. No renderer change is included.

## Reading the Android timing report

Enable **State diagnostic overlay** for one run and look for `pad100` in the locally exported log. A negative `rightDeadzoneTenths` denotes the original mapping. `deliverySumMs` covers Android event time to app processing. `waitSumUs` covers publication to the first game poll of that state. Use the matching counts and check `invalid`, `replaced`, `cancelled` and `pending` separately. Multiple events may arrive between game polls. These figures cannot establish the complete delay to a displayed frame.
