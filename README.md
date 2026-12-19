# CMF Ringtone Tool

A Windows editor and Python CLI for **CMF Watch Pro 2 (JX402)**. Open your audio, choose a ringtone slot, preview the encoded clip, and save a Watch Pro 2 ACT file or a separate offline update package.

![Project progress — 5 of 8 milestones verified](docs/progress.svg)

**Latest result** — The Watch Pro 2 emulator requested Ring 5 twice and its virtual speaker played a custom voice clip both times. A control with the same virtual storage and no matching audio entry stayed silent. The [emulator test](docs/EMULATOR.md) explains how the predecoded audio lookup works.

<details>
<summary>View all eight milestones</summary>

- [x] Read and verify the stock 1.0.0.73 update.
- [x] Unwrap and decode all 11 ACT sounds.
- [x] Encode custom clips and preview the exported audio in the Windows editor.
- [x] Rebuild and verify offline copies for all five ringtone slots.
- [x] Trigger a custom Ring 5 preview from the emulator's Sounds menu.
- [ ] Transfer a replacement through the watch's update service.
- [ ] Hear the replacement on a real incoming call.
- [ ] Restore the original ringtone and verify it on the watch.

</details>

**Hardware status** — The tool does not connect to a watch. Physical installation, incoming-call playback and restoration have not been tested. Keep your original update. An interrupted or incompatible update can leave a watch unusable.

## Windows editor

1. Install FFmpeg and make sure `ffmpeg -version` works from a new terminal.
2. Run `python act_emu/desktop.py` with Python 3.12+ and Tk, or [build the Windows executable](#build-and-test) and open `dist/CMF-Ringtone-Tool.exe`.
3. For slot limits and offline package export, choose **Open firmware** and select the stock [JX402 1.0.0.73 update](https://cmf.arnv.dev/dumps/). The app also checks beside the executable and in the project's `local/` folder for `JX402_V1.0.0.73.bin`.
4. Choose a slot and open audio you have permission to use. The editor automatically encodes a clip from the start. To choose another section, edit the start and length in seconds and press **Encode clip**. **Preview** plays the audio decoded from those actual ACT bytes.
5. **Save ACT** writes the wrapped ringtone. **Save WAV** saves the decoded preview. **Build offline firmware copy** writes a separate package based on the verified original. Existing files are never overwritten.

Opening a Watch Pro 2 ACT directly decodes it without re-encoding. The app checks whether it fits the selected slot. Without firmware you can still convert and preview your own files. The standalone input limit is 30 seconds.

## CLI

The new path uses the Python standard library and a local FFmpeg with AAC support. No Bluetooth, SDK image, Unicorn or network connection is required.

```powershell
python act_emu/studio.py inspect local/JX402_V1.0.0.73.bin
python act_emu/studio.py encode input.wav output.act --start 0.5 --duration 3
python act_emu/studio.py decode output.act preview.wav
python act_emu/studio.py build local/JX402_V1.0.0.73.bin input.wav offline-copy.bin --slot 1
```

The build command accepts either audio or a complete watch ACT. With audio it limits duration and retries at lower bitrates to fit. It rejects oversized ACT inputs. To try another clip, start again from the same original. Each copy changes one slot.

## What the firmware contains

The [community reference image](https://cmf.arnv.dev/dumps/) is a 56,903,752-byte OTA package. It is not a full backup of a particular watch. The required SHA-256 is
`30903fc8ce6db4f8860bb554366635db3d2bcbb2d43827b3b50fbbac22b59353`.

The resource partition `sdfs_k.bin` contains 17 files, including 11 wrapped AAC streams. In addition to the five rings there are six system sounds. The unwrapped ADTS headers specify AAC-LC, mono, 16 kHz, one 1,024-sample block per frame. Each frame represents 64 ms and its byte length comes from its header.

| Slot | ACT bytes | Frames | Stored duration | New clip limit |
| --- | ---: | ---: | ---: | ---: |
| Ring 1 | 15,556 | 81 | 5.184 s | 5.120 s |
| Ring 2 | 5,164 | 34 | 2.176 s | 2.112 s |
| Ring 3 | 5,694 | 38 | 2.432 s | 2.368 s |
| Ring 4 | 3,520 | 24 | 1.536 s | 1.472 s |
| Ring 5 | 1,162 | 6 | 0.384 s | 0.320 s |

The editor reserves one frame for FFmpeg AAC encoder delay. These limits keep replacements inside the original allocation and duration. They do not establish the hardware's maximum playback length.

### Decoder correction

Skip the two-byte `B6 F9` prefix. For every stored pair `a b`, emit `b XOR 08` then `a XOR 14`. The first four audio bytes `E5 F7 54 68` become `FF F1 60 40`. Parse each complete ADTS frame in sequence. A frame can start at an odd offset. Preserve any one unused byte at the very end for exact reconstruction.

The earlier method guessed an SDK speech codec by forcing the prefix to match its magic bytes. It split data into 20-byte pieces and accepted unrelated PCM as success. The earlier reference WAVs came from that same path. They are unsuitable as independent evidence for Watch Pro 2 audio.

### Offline verification

`inspect` checks the original SHA-256, board, AOTA CRCs, resource manifest, SDFS sums, byte-exact ACT unpack/repack and strict FFmpeg decoding of every sound to a null output. The builder preserves file offsets and the original partition length. It regenerates the changed checksums, updates the XML and preserves the 1,242,696-byte AGPS trailer. It reopens the result and compares unrelated files and partitions with the original.

A separate [CMF Watch Utils](https://github.com/fmctools/cmf-watch-utils/tree/d64b763f226ff96d052d0ef83112d7234d69f875/tooling/src/fwkit) check of a local test image verified the outer header, directory entry CRCs and all 17 SDFS files. Only `ring1.act` differed in that test. These are offline checks. See the [community update guide](https://cmf.arnv.dev/devices/cmf-watch-pro-2/guides/ota-flash/) for hardware and recovery limitations.

## Build and test

```powershell
python -m pip install pytest pyinstaller
python -m pytest tests/test_studio.py -q
python -m PyInstaller --onefile --windowed --name CMF-Ringtone-Tool --icon app/src-tauri/icons/icon.ico act_emu/desktop.py
```

Stock integration cases require the exact image in `local/`. The UI test also requires Windows. The packaged app supports `--self-test` for a silent startup and conversion check. FFmpeg remains a separate dependency. The build contains no firmware or vendor audio.

## Emulator check

The Watch Pro 2 volume slider requests **Ring 5**. [The virtual speaker test](docs/EMULATOR.md) boots the stock watch application with a replacement in emulated storage and checks the audio against a silent control. It requires the separate QEMU runtime and prepared virtual storage. It does not install firmware or test incoming calls.

## Historical work

The Tauri mockup in `app/`, raw device access experiments, old WAVs, SDK speech codec, old report and artifacts are retained for research. Do not use the historic device scripts or artifacts to modify a watch. The release workflow builds the Python editor. `act_emu/cmf_act.py` and `act_emu/jx402.py` are the watch codec and package APIs. The Python `act_encode.Encoder` class and its oracle remain specific to legacy speech experiments.

## Credits and license

GPL-3.0. See [LICENSE](LICENSE). Unaffiliated with CMF or Nothing. Third-party firmware, SDKs and trademarks belong to their respective owners. Firmware and local exports stay outside Git.

Thanks to [CMF Watch Utils](https://cmf.arnv.dev/), [whatotter](https://github.com/whatotter/cmf-watch-firmware), [Actions SDK](https://github.com/lvgl/lv_port_actions_technology), [Gadgetbridge](https://github.com/Freeyourgadget/Gadgetbridge), [FMC](https://github.com/freethinkel/fmc), [cmfparser](https://github.com/ambraglow/cmfparser), and the [ATS3085S packer](https://github.com/purrrock/ATS3085S_firmware_packer) and [unpacker](https://github.com/Viper7000/ATS3085S_firmware_unpacker) projects.
