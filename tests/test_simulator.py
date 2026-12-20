"""Silent tests of the virtual speaker, its stop boundary and hands-free events."""
import asyncio
from array import array
from pathlib import Path
import random
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'act_emu'))
from sim_audio import HEADER, Player, RATE, PROBE
from sim_call import Call

RING = b'tts_item ring1.act tts_path /NAND:K/'
PREVIEW = b'tts_item ring5.act tts_path /NAND:K/'
PCM = array('h', random.Random(17).randbytes(RATE*2))


class Sink:
    def __init__(self):
        self.queue = []
        self.history = []

    def send(self, pcm):
        self.queue.append(pcm)
        self.history.append(pcm)

    def reap(self):
        pass

    def reset(self):
        self.queue.clear()

    close = reset


def player():
    return Player(Sink(), {'call': PCM, 'preview': PCM[:PROBE]})


def packet(start, end, seq=1, samples=PCM):
    return HEADER.pack(RATE, end, seq)+samples[start:end].tobytes()


def test_rolling_stream_no_replay_or_duplicate():
    p = player()
    p.boundary(True)
    p.event(RING)
    for end in (32, 32, 512, 2048, PROBE, 8192, RATE):
        p.tick(packet(max(0, end-9000), end))
    assert p.device.history == [PCM.tobytes()]
    p.boundary(False)
    assert not p.device.queue
    p.event(RING)
    p.tick(packet(0, PROBE, seq=2))
    assert len(p.device.history) == 1
    p.event(PREVIEW)
    p.tick(packet(0, PROBE, seq=3))
    assert len(p.device.history) == 2


@pytest.mark.parametrize('event', [b'AT+CHUP', b'ATA\r', b'hfp call exit', b'tts_event_nodify ev:stop'])
@pytest.mark.parametrize('cut', [100, PROBE])
def test_stop_before_or_after_submit(event, cut):
    p = player()
    p.boundary(True)
    p.event(RING)
    p.tick(packet(0, cut))
    p.event(event)
    old = len(p.device.history)
    p.tick(packet(0, PROBE+50))
    assert not p.pending and not p.device.queue and len(p.device.history) == old


def test_unrecognized_and_discontinuous_streams_stay_silent():
    p = player()
    p.boundary(True)
    p.event(RING)
    p.tick(packet(0, PROBE+3072, samples=PCM[::-1]))
    assert p.rejected == 1 and not p.device.history
    p.event(RING)
    p.tick(packet(PROBE+3072+30, PROBE+3072+400))
    assert p.gaps == 30 and not p.device.history


def test_repeated_ring_aligns_after_a_partial_guest_block():
    p = player()
    p.boundary(True)
    p.event(RING)
    p.tick(packet(0, PROBE))
    p.event(b'tts_event_nodify ev:stop')
    p.event(RING)
    leading = array('h', [0]) * 1536
    p.tick(packet(0, PROBE + 1536, 2, leading + PCM))
    assert p.device.history == [PCM.tobytes()] * 2


def test_silent_and_wrong_rate_packets_do_not_start_playback():
    p = player()
    p.event(PREVIEW)
    p.tick(HEADER.pack(48000, PROBE, 3)+PCM[:PROBE].tobytes())
    p.tick(packet(0, PROBE, 4, array('h', [0]) * PROBE))
    assert not p.device.history


def test_cancel_task_clears_windows_queue():
    async def check():
        p = player()
        c = Call(p)
        started = asyncio.Event()
        def notify():
            p.event(RING)
            p.tick(packet(0, PROBE))
            started.set()
        task = asyncio.create_task(c.run(lambda: None, notify, lambda: None, delay=.001))
        await asyncio.wait_for(started.wait(), 1)
        assert p.device.queue
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not p.device.queue and not p.pending
    asyncio.run(check())


def test_mute_and_close_discard_old_buffers():
    p = player()
    p.event(PREVIEW)
    p.tick(packet(0, PROBE))
    p.mute(True)
    assert not p.device.queue
    p.event(PREVIEW)
    p.tick(packet(0, PROBE, 2))
    p.mute(False)
    p.tick(packet(0, PROBE, 3))
    p.close()
    p.event(PREVIEW)
    p.tick(packet(0, PROBE, 4))
    assert len(p.device.history) == 1 and not p.device.queue


@pytest.mark.parametrize('reason', ['declined', 'answered', 'hang-up', 'disconnected'])
def test_cancel_wakes_wait_and_clears_once(reason):
    async def check():
        p = player()
        c = Call(p)
        sent = []
        def notify():
            sent.append('ring')
            p.event(RING)
            p.tick(packet(0, PROBE))
            c.end(reason)
            c.end('late event')
        task = c.run(lambda: None, notify, lambda: sent.append('clear'), delay=.001)
        assert await asyncio.wait_for(task, .5) == reason
        assert sent == ['ring', 'clear']
        assert not p.device.queue and not p.pending
    asyncio.run(check())


def test_error_still_cleans_up():
    async def check():
        p = player()
        c = Call(p)
        clear = []
        def fail():
            raise OSError('simulated loss')
        with pytest.raises(OSError):
            await c.run(lambda: None, fail, lambda: clear.append(True), delay=.001)
        assert clear == [True] and p.expected == 'preview'
    asyncio.run(check())
