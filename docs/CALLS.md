# Ring 1 on an incoming call

**Scope** · CMF Watch Pro 2, JX402 1.0.0.73, QEMU, Android Netsim and a local Bumble phone. This is a record of a local experiment. No physical phone calls, device connections or watch writes were involved.

## Which file does the watch choose?

The volume control requests Ring 5. Changing that preview alone leaves the incoming-call question open. We connected a virtual companion over BLE and a hands-free phone over Bluetooth Classic. With phone call alerts off, the watch logged an incoming event and suppressed the ringtone. With alerts on and Silent off, the watch displayed the caller and requested `ring1.act`.

| Check | Custom voice | Restored stock |
| --- | ---: | ---: |
| Virtual OTA data frames served | 7,504 | 7,518 |
| Requested bytes served | 1,627,856 | 1,630,836 |
| Compressed resource partition | 307,892 bytes | 310,872 bytes |
| Ring 1 size | 12,424 bytes | 15,556 bytes |
| Decoded duration at 16 kHz | 4.416 s | 5.184 s |
| Resource files different from stock | Ring 1 only | None of 17 |

The watch requested selected ranges of the package. The transfer totals count those ranges. Both virtual runs reported a successful update. The restore started from the installed custom storage. Local recovery checked the received update payload, modeled the pending install, then booted the watch again. The fresh mount matched the directory and file checksums in the original resource partition.

The simulator used an empty 24-byte AGPS trailer for these experiments. The normal editor preserves the original trailer. The simulator package is unsuitable for hardware.

## What we measured

1. The custom call produced one complete 70,656-sample playback followed by a partial repeat. Excluding the earlier Ring 5 preview, the first playback correlated at 0.9999997 with the decoded custom ACT and 0.9939 with the input speech after encoder delay.
2. The restored call requested Ring 1 twice. The restored ACT matched the stock file byte for byte. Windows registered output from that simulator process. A meter reading confirms that samples reached the mixer, but cannot tell us whether they sounded clean.
3. In the earlier Ring 5 [negative control](EMULATOR.md), removing the matching entry from the virtual audio bank produced silence.

| File | SHA-256 |
| --- | --- |
| Custom Ring 1 | `f4fe9850870ca8be3e4d355d556049a3c368f49dabbbfd05bfa7000916e696a9` |
| Restored Ring 1 | `41d59961a4c1cb9b17bce94ebd36d35cb18403d5eed6b6bfe3b7d818828c916c` |
| Restored resource partition | `31e16bf2b4a64d7f79d125d5b9a14086c47187b5531e48703218dd808f53274f` |

## Playback timing and hang-up

The initial Windows playback crackled. A larger streaming buffer still ran dry during tests. The old virtual phone also kept sending ring events after the watch answered or declined. One guest trace showed about 630 ms between the call exit and the audio stop event.

The [playback helper](../act_emu/sim_audio.py) looks for a new guest ringtone request and matches the opening DAC samples against the predecoded simulator bank. It uses that match to estimate volume and queues one complete clip on the Windows audio clock. Unmatched, silent and discontinuous probes fail closed. The [call helper](../act_emu/sim_call.py) cancels the repeat loop and clears queued playback when the alert ends.

This is a **host playback aid**. It cannot serve as independent proof of the full decoded waveform. The earlier full-clip comparison used a separate capture of the virtual DAC, before this playback change.

The local regression run exercised timeout, manual hang-up, watch decline and watch answer with both stock and custom Ring 1. All eight scenarios used a silent output sink. They recorded zero rejected probes, missing probe samples or writes after the stop boundary. A separate Windows test submitted digital silence and cleared the output queue 12 times. Listening to the revised Windows output is still pending. The guest has also reported audio processor initialization and FIFO timeout warnings.

Run the portable logic tests with `python -m pytest tests/test_simulator.py -q` after installing the development requirements. The local call setup, watch firmware, virtual storage, sample banks and phone connection data are excluded from the repository and the editor executable.

[Return to the README](../README.md) · [Hardware status](HARDWARE.md)
