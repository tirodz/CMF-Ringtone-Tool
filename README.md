<p align="center">
  <img src="docs/banner.png" alt="CMF Ringtone Tool — custom ringtones for the CMF Watch Pro 2" width="100%"/>
</p>

<h1 align="center">🎵 CMF Ringtone Tool</h1>

<p align="center">
  <strong>Five ringtone slots. What would you put in Ring 1?</strong><br/>
  Turn a clip into a CMF Watch Pro 2 ringtone, hear the encoded result on Windows,<br/>
  and see how we tested a custom incoming call in the emulator.
</p>

<p align="center">
  <a href="https://github.com/tirodz/CMF-Ringtone-Tool/stargazers"><img src="https://img.shields.io/github/stars/tirodz/CMF-Ringtone-Tool?color=ff5500" alt="GitHub stars"/></a>
  <a href="https://github.com/tirodz/CMF-Ringtone-Tool/issues"><img src="https://img.shields.io/github/issues/tirodz/CMF-Ringtone-Tool?color=ff5500" alt="GitHub issues"/></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white" alt="Python 3.12+"/>
  <img src="https://img.shields.io/badge/device-CMF%20Watch%20Pro%202-ff5500" alt="CMF Watch Pro 2"/>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0-ff5500" alt="License: GPL-3.0"/></a>
</p>

<p align="center">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&weight=600&size=20&duration=2500&pause=800&color=FF5500&center=true&vCenter=true&width=700&lines=Decode+11+watch+sounds+%E2%86%92+WAV;Encode+audio+%E2%86%92+16+kHz+AAC;Test+Ring+1+on+a+virtual+call;Restore+the+original+over+simulated+BLE" alt="Decode 11 sounds, encode custom clips, test Ring 1 and restore it in the simulator"/>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/decoder-%E2%9C%85%20working-brightgreen" alt="Decoder: working"/>
  <img src="https://img.shields.io/badge/encoder-%E2%9C%85%20working-brightgreen" alt="Encoder: working"/>
  <a href="https://github.com/tirodz/CMF-Ringtone-Tool/actions/workflows/ci.yml"><img src="https://github.com/tirodz/CMF-Ringtone-Tool/actions/workflows/ci.yml/badge.svg" alt="Windows editor build"/></a>
  <img src="https://img.shields.io/badge/BLE%20install-%F0%9F%A7%AA%20untested%20on%20hardware-yellow" alt="BLE install: untested on hardware"/>
</p>

<p align="center">
  <img src="https://skillicons.dev/icons?i=python,rust,js,html,css,git,github,tauri&theme=dark" alt="Tech stack: Python, Rust, JavaScript, HTML, CSS, Git, GitHub, Tauri"/><br/>
  <sub><em>Python + Tk on Windows · FFmpeg for audio · QEMU for watch tests · Tauri prototype archived</em></sub>
</p>

<p align="center">
  <a href="#overview">Overview</a> •
  <a href="#milestones">Progress</a> •
  <a href="#windows">Windows</a> •
  <a href="#toolbox">Toolbox</a> •
  <a href="#format">ACT format</a> •
  <a href="#calls">Call tests</a> •
  <a href="#safety">Safety</a> •
  <a href="#credits">Credits</a>
</p>

---

<a id="overview"></a>

## 🎧 What is this?

The CMF Watch Pro 2 stores its ringtones as `.act` files. The Windows editor lets you choose a clip, encode it for one of the five slots, and preview the exact bytes you’ll save. You can do this without a watch. With a verified stock update, you can also check the slot limits and build a separate offline test image.

> [!WARNING]
> **Offline editor only.** The Windows app has no watch installer. Do not flash exported images. We have not tested installation, incoming calls or recovery on a physical watch. The sync graphic in the banner represents the project goal.

<a id="milestones"></a>

## 📈 Project progress

<p align="center">
  <img src="docs/progress.svg" alt="Eight checks complete across the editor and emulator. Three tests remain on physical hardware." width="100%"/>
</p>

**Ring 1 passed the round trip.** We installed a spoken test clip over a simulated Bluetooth link, placed a virtual call, then restored stock and called again. The watch requested `ring1.act` on both calls. All 17 files in the restored resource partition matched the original.

<details>
<summary><strong>See the full checklist</strong> · five editor and preview checks, three virtual Bluetooth checks and three physical tests</summary>

- [x] Read and verify the stock 1.0.0.73 update.
- [x] Unwrap and decode all 11 ACT sounds.
- [x] Encode custom clips and preview the exported audio in the Windows editor.
- [x] Rebuild and verify offline copies for all five ringtone slots.
- [x] Trigger a custom Ring 5 preview from the emulator's Sounds menu.
- [x] Install a Ring 1 replacement through the emulator’s update service.
- [x] Trigger the incoming-call screen and verify the custom Ring 1 output.
- [x] Restore the original over simulated Bluetooth and verify a second call.
- [ ] Establish a safe Windows connection and validate an update on a physical test watch.
- [ ] Confirm the physical watch decodes and plays the replacement on a real call.
- [ ] Verify restoration and recovery on the physical test watch.

</details>

The original five checks are unchanged. The three new simulator milestones are counted separately from the three hardware checks. [Read the call-test notes](docs/CALLS.md) for measurements and limitations.

<a id="windows"></a>

## 🪟 Windows editor

1. Install FFmpeg and make sure `ffmpeg -version` works from a new terminal.
2. Run `python act_emu/desktop.py` with Python 3.12+ and Tk, or [build the Windows executable](#build) and open `dist/CMF-Ringtone-Tool.exe`.
3. For slot limits and offline package export, choose **Open firmware** and select the stock [JX402 1.0.0.73 update](https://cmf.arnv.dev/dumps/). The app also checks beside the executable and in the project's `local/` folder for `JX402_V1.0.0.73.bin`.
4. Choose a slot and open audio you have permission to use. The editor automatically encodes a clip from the start. To choose another section, edit the start and length in seconds and press **Encode clip**. **Preview** plays the audio decoded from those actual ACT bytes.
5. **Save ACT** writes the wrapped ringtone. **Save WAV** saves the decoded preview. **Build offline firmware copy** writes a separate package based on the verified original. Each export goes to a new filename after a read-back check.

Opening a Watch Pro 2 ACT directly decodes it without re-encoding. The app checks whether it fits the selected slot. Without firmware you can still convert and preview your own files. The standalone input limit is 30 seconds.

<a id="toolbox"></a>

## 🛠️ The toolbox

| Tool | What it does |
| --- | --- |
| [Windows editor](act_emu/desktop.py) | Select a segment and a slot, see its waveform and preview the encoded audio. |
| [Command line](act_emu/studio.py) | Inspect, encode, decode and build offline test images. |
| [ACT codec](act_emu/cmf_act.py) | Validate the wrapper and AAC frames, including padding. |
| [Package builder](act_emu/jx402.py) | Change one slot and verify the result against a known original. |
| [Offline verifier](act_emu/verify_full_chain.py) | Rebuild from the same stock image and saved ACT, then compare every byte. |
| [Emulator check](docs/EMULATOR.md) | Test the Ring 5 preview with a silent negative control. |

### 🚀 Command line

Use Python 3.12+ and FFmpeg with AAC support. Run these commands from the repository root with your own input file. Use a fresh output name for each export.

```powershell
python act_emu/studio.py encode input.wav output.act --start 0.5 --duration 3
python act_emu/studio.py decode output.act preview.wav
```

For a package check, use the exact stock version below.

```powershell
python act_emu/studio.py inspect local/JX402_V1.0.0.73.bin
python act_emu/studio.py build local/JX402_V1.0.0.73.bin output.act offline-copy.bin --slot 1
python act_emu/verify_full_chain.py local/JX402_V1.0.0.73.bin offline-copy.bin output.act --slot 1
```

The build command accepts either audio or a complete watch ACT. With audio it limits duration and retries at lower bitrates to fit. It rejects oversized ACT inputs. To try another clip, start again from the same original. Each copy changes one slot.

<a id="format"></a>

## 🧩 What’s inside a Watch Pro 2 ACT?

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

A separate [CMF Watch Utils](https://github.com/fmctools/cmf-watch-utils/tree/d64b763f226ff96d052d0ef83112d7234d69f875/tooling/src/fwkit) check of a local test image verified the outer header, directory entry CRCs and all 17 SDFS files. Only `ring1.act` differed in that test. These are offline checks. See [hardware limits](docs/HARDWARE.md).

<a id="calls"></a>

## 📡 What happened on the virtual call?

| Test | What the watch did |
| --- | --- |
| Change the volume | Requested **Ring 5**, a short preview. |
| Call with call alerts disabled | Received call signaling and suppressed the ringtone. |
| Call with alerts enabled | Showed the caller and requested **Ring 1**. |
| Restore stock and call again | Requested the original 15,556-byte Ring 1. |

The simulator runs the watch application under QEMU. Its audio model matches ACT bytes to predecoded samples. A successful call demonstrates the software path and resource choice. The physical decoder remains untested.

The [call tests](docs/CALLS.md) explain the custom and stock comparisons, the playback bug and the silent regression checks. The interactive call lab is separate from the Windows editor. It requires local firmware, virtual storage and an isolated phone simulator.

<a id="safety"></a>

## 🛡️ Safety & backups

Keep your unmodified firmware and original audio. The stock update does not contain a backup of your watch’s settings. The editor checks the stock hash, verifies the layout and refuses oversized clips. A valid checksum alone cannot prove an update will install or recover safely. [What remains unverified](docs/HARDWARE.md).

<a id="build"></a>

## 🔬 Build and test

```powershell
python -m pip install pytest pyinstaller numpy
python -m pytest tests/test_studio.py tests/test_safety.py tests/test_simulator.py -q
python -m PyInstaller --onefile --windowed --name CMF-Ringtone-Tool --icon app/src-tauri/icons/icon.ico act_emu/desktop.py
```

Stock integration cases require the exact image in `local/`. The UI test also requires Windows. The packaged app supports `--self-test` for a silent startup and conversion check. FFmpeg remains a separate dependency. The build contains no firmware or vendor audio.

For the full research suite, install `requirements-dev.txt` and run `python -m pytest tests -q`. The [old speech codec report](act_emu/REPORT.md), Tauri prototype and historical test artifacts document earlier experiments. The old device scripts are disabled. Never use historical staging files on a watch.

## 🤝 Contributing

Found a problem? [Open an issue](https://github.com/tirodz/CMF-Ringtone-Tool/issues/new) with the tool version, firmware version, what you tried and what you expected. Please leave out firmware files, private audio, pairing details, serial numbers and Bluetooth addresses.

<a id="credits"></a>

## 🙏 Credits

Thanks to [CMF Watch Utils](https://cmf.arnv.dev/), [whatotter](https://github.com/whatotter/cmf-watch-firmware), [Actions SDK](https://github.com/lvgl/lv_port_actions_technology), [Gadgetbridge](https://github.com/Freeyourgadget/Gadgetbridge), [FMC](https://github.com/freethinkel/fmc), [cmfparser](https://github.com/ambraglow/cmfparser), and the [ATS3085S packer](https://github.com/purrrock/ATS3085S_firmware_packer) and [unpacker](https://github.com/Viper7000/ATS3085S_firmware_unpacker) projects.

Virtual Bluetooth testing also uses [Google Bumble](https://github.com/google/bumble) and [Android Netsim](https://android.googlesource.com/platform/tools/netsim/).

## 📄 License

[GPL-3.0](LICENSE). Third-party projects retain their own licenses. The Actions decoder library belongs to Actions Technology. CMF firmware and trademarks belong to their respective owners.

---

<p align="center">
  <em>Not affiliated with, endorsed by, or connected to Nothing Technology or CMF.<br/>
  "CMF", "Nothing" and the watch itself belong to their respective owners.<br/><br/>
  Made with ☕, a disassembler, and an unhealthy amount of curiosity.</em>
</p>
