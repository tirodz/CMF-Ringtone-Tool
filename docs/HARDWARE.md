# Physical watch status

**No hardware installation is supported. Do not flash the exported images.** The editor works offline and the simulator uses disposable virtual storage. No physical watch was connected for these tests.

## What the editor verifies

- The SHA-256 of the original JX402 1.0.0.73 update must match the reference image.
- The ringtone must decode and fit both the slot's size and AAC frame limits.
- The builder checks the resource directory, partition checksums, image CRCs and manifest. It compares the other files, offsets, partitions and the external AGPS trailer against the original.
- Each export is written to a temporary file, flushed and checked before it appears at the chosen destination. An existing destination is never replaced.

These checks cannot establish that a device accepts the update, can boot it or can recover after interruption. A stock firmware package is not a backup of personal data or device-specific state.

## What still needs evidence

| Question | Current evidence |
| --- | --- |
| Can Windows identify the intended watch and its update service? | The emulator uses a virtual phone and isolated simulated radio. Physical Windows discovery, authorization and reconnect behavior are untested. |
| Will the device accept a modified resource partition? | An emulated update succeeded with an emulator-specific trailer and a modeled reboot. Hardware validation remains open. |
| Does the physical audio processor handle the new clip? | The virtual audio implementation relies on predecoded samples. No physical decoder result is available. |
| Can the original be restored after a failed update? | A completed virtual update was reversed successfully. Interrupted installation, low power and recovery on hardware remain unverified. |

A hardware installer would need a verified model and firmware match, explicit device selection, a recoverable backup, independent read-back checks and a tested recovery route. The current project makes no claim that those conditions have been met.

## Retired tools

The old shell, pairing probe, raw flash planner and fixed-size speech splicer have been retired. Those paths used assumptions that have not been validated on the watch. Their former implementations remain in Git history. The legacy transport tests use an in-memory model only. Historical files in `artifacts/` are research outputs and must never be sent to a device.

[Back to the project](../README.md) · [Virtual call tests](CALLS.md)
