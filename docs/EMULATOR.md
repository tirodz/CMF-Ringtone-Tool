# Watch Pro 2 virtual speaker test

This page covers the volume preview. See [the Ring 1 call tests](CALLS.md) for
simulated Bluetooth installation, incoming calls and restoration.

**Verified scope** — The 1.0.0.73 guest opened a replacement `/NAND:K/ring5.act` from virtual storage when Silent mode was turned off and again when the volume slider moved. The emulator produced the replacement speech audio on both requests.

The [CMF Watch Utils emulator](https://github.com/fmctools/cmf-watch-utils/blob/d64b763f226ff96d052d0ef83112d7234d69f875/emulator/README.md) models compressed audio using a [byte match and a predecoded sample bank](https://github.com/fmctools/cmf-watch-utils/blob/d64b763f226ff96d052d0ef83112d7234d69f875/emulator/hw/ats3089c.c#L1930-L1988). FFmpeg decodes the replacement for this bank on the host. The stock guest still has to open the right resource and feed its encoded bytes to the emulated audio device. The control supplies the same samples but deliberately mismatches their lookup key.

This test does not execute the physical audio DSP, trigger an incoming call, perform an OTA update, or prove hardware compatibility. The OS app is unchanged. The test stages the edited resource partition directly in a disposable virtual NAND. No radio or physical watch is involved.

## Reproduce on Windows

Use Python 3.12+, FFmpeg, and the verified stock package from the [editor instructions](../README.md). Use a fresh output directory for each run. Each run stores about 140 MB including a copy of virtual NAND.

- Use the [Windows x64 preview 12 runtime](https://github.com/fmctools/cmf-watch-utils/releases/tag/emulator-v0.1.0-preview.12) with the [MSYS2 UCRT64 runtime dependencies](https://cmf.arnv.dev/emulator/installation/). By default the executable is `local/emulator/runtime/cmf-emulator-windows-x64/qemu-system-arm.exe`. Override with `--qemu PATH`.
- Put the initialized Watch Pro 2 preview fixtures in `local/emulator/fixtures/` or pass `--fixtures DIR`. The test uses `compat.bin`, `app.bin`, `nor.bin`, `nand-id.bin`, `wfc-index.txt` and `nand-defaults.bin.gz` from the [browser preview](https://cmf.arnv.dev/emulator/watch-pro-2/). The tested asset revision was `9e7e07e1750fce4f`. The English clock view must be initialized with Silent on. The script checks the stock application and all 256 resource pages before editing virtual storage.
- Choose a short, distinct voice clip or sound effect you own. Ring 5 allows 320 ms of input plus one AAC priming frame. The automatic test expects non-silent audio. The screen sequence depends on this specific UI layout and timing.

```powershell
python act_emu/studio.py build local/JX402_V1.0.0.73.bin my-clip.wav local/demo.bin --slot 5
python act_emu/emulator_test.py local/demo.bin local/emulator/result --preview --seconds 70
python act_emu/emulator_test.py local/demo.bin local/emulator/control-result --preview --control --seconds 70
```

Compare `evidence.json` in both output directories. Verify equal image, ACT and virtual NAND hashes, and check that the logs show both file requests. The matched run saves `capture-*.wav` from the virtual speaker stream. `expected.wav` is the separate decoder reference. Speaker captures concatenate active audio without intervening wall-clock gaps. The control must produce no samples. A failed test leaves the guest log, input events and panel snapshots for inspection.

## Recorded result

The test replacement was the locally synthesized spoken word “test”, shortened to fit. Its 1,122-byte ACT contained six AAC frames. Each request produced 6,144 samples at 16 kHz. The virtual speaker level was 0x93. Applying QEMU's gain formula and integer truncation to the decoded reference yielded an exact match on both previews. The control emitted zero samples. The guest reported an audio processor initialization error and DAC FIFO timeouts in both conditions. Their effect on physical hardware is unknown.
