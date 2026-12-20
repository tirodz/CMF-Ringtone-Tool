"""Playback of the WP2 emulator's rolling PCM output. No hardware transport."""
from collections import deque
from array import array
import math
import numpy as np
from contextlib import contextmanager
import ctypes as c
import os
import struct
import threading
import time
import traceback

RATE = 16000
PROBE = 4096                       # first 256 ms of guest audio
MAX_BACKLOG = RATE * 3 // 4         # the QEMU stream's retention bound
HEADER = struct.Struct('<III')


class Header(c.Structure):
    _fields_ = [('data', c.c_void_p), ('length', c.c_uint32), ('recorded', c.c_uint32),
                ('user', c.c_size_t), ('flags', c.c_uint32), ('loops', c.c_uint32),
                ('next', c.c_void_p), ('reserved', c.c_size_t)]


class WindowsSpeaker:
    """Own the headers and their PCM buffers until WinMM releases them."""
    def __init__(self):
        self.dll = c.WinDLL('winmm')
        self.device = c.c_void_p()
        self.queue = deque()
        fmt = c.create_string_buffer(struct.pack('<HHIIHHH', 1, 1, RATE, RATE*2, 2, 16, 0))
        self.call('Open', c.c_uint32(0xffffffff), fmt, c.c_size_t(), c.c_size_t(), 0)

    def call(self, name, *args):
        handle = c.byref(self.device) if name == 'Open' else self.device
        code = getattr(self.dll, 'waveOut'+name)(handle, *args)
        if code:
            raise OSError(f'waveOut{name} returned {code}')

    def send(self, pcm):
        buf = c.create_string_buffer(pcm)
        hdr = Header(c.addressof(buf), len(pcm))
        self.call('PrepareHeader', c.byref(hdr), c.sizeof(hdr))
        try:
            self.call('Write', c.byref(hdr), c.sizeof(hdr))
        except Exception:
            self.call('UnprepareHeader', c.byref(hdr), c.sizeof(hdr))
            raise
        self.queue.append((hdr, buf))

    def reap(self):
        while self.queue and self.queue[0][0].flags & 1:
            hdr, buf = self.queue[0]
            self.call('UnprepareHeader', c.byref(hdr), c.sizeof(hdr))
            self.queue.popleft()

    def reset(self):
        self.call('Reset')
        self.reap()

    def close(self):
        self.reset()
        self.call('Close')


def bank_clips(path):
    """Read only the two mapped entries in this lab's WP2ACT bank."""
    data = path.read_bytes()
    if data[:12] != b'WP2ACT\x01\0' + struct.pack('<I', 11):
        raise ValueError('Unknown simulator sound bank')
    clips = {}
    pos = 12
    for name in ('call', 'preview'):
        length, count = struct.unpack_from('<II', data, pos)
        pos += 8 + length
        if not 0 < count <= RATE*6 or pos+2*count > len(data):
            raise ValueError('Invalid simulator audio entry')
        clips[name] = array('h', data[pos:pos+2*count])
        pos += 2*count
    return clips


def match(samples, clip):
    # The virtual DAC may finish a previous DMA block at the next ring.
    # Locate the new onset, then validate the whole overlap, including silence.
    gain = aligned_gain(samples, clip)
    if gain is not None:
        return gain
    y = np.asarray(samples, dtype=float)
    x = np.asarray(clip[:len(samples)+2048], dtype=float)
    if len(y)<2048 or not np.any(y):
        return None
    cross = np.correlate(y, x, 'full')
    center = len(x)-1
    offsets = np.arange(-2048, min(len(y)-2047, 3073))
    lo = np.maximum(0, offsets)
    start = lo-offsets
    n = np.minimum(len(x)-start, len(y)-lo)
    xx = np.r_[0., np.cumsum(x*x)]
    yy = np.r_[0., np.cumsum(y*y)]
    power = (xx[start+n]-xx[start]) * (yy[lo+n]-yy[lo])
    scores = cross[center+offsets] / np.sqrt(np.maximum(1, power))
    i = int(np.argmax(scores))
    if scores[i] < .999 or yy[lo[i]+n[i]]-yy[lo[i]] < .9*yy[-1]:
        return None
    return aligned_gain(samples[lo[i]:lo[i]+n[i]], clip[start[i]:start[i]+n[i]])


def aligned_gain(samples, clip):
    """Return measured DAC gain only for an aligned, non-silent match."""
    x = clip[:len(samples)]
    power = sum(a*a for a in x)
    observed = sum(a*a for a in samples)
    if not power or not observed:
        return None
    dot = sum(a*b for a,b in zip(x, samples))
    gain = dot/power
    if not 0 < gain <= 1.001 or dot/math.sqrt(power*observed) < .999:
        return None
    return min(gain, 1.0)


class Player:
    """Start one clip per guest request. Never drive Windows timing from QEMU ticks."""
    def __init__(self, device, clips):
        self.device = device
        self.clips = clips
        self.lock = threading.RLock()
        self.pending = bytearray()
        self.expected = 'preview'
        self.allowed = self.started = self.muted = self.closed = False
        self.epoch = None
        self.offset = 0
        self.gaps = self.rejected = self.sent = self.resets = 0
        self.matches = 0

    def _flush(self):
        self.allowed = self.started = False
        self.pending.clear()
        self.device.reset()
        self.resets += 1

    def boundary(self, incoming):
        with self.lock:
            if not self.closed:
                self.expected = 'call' if incoming else 'preview'
                self._flush()

    def mute(self, on):
        with self.lock:
            if not self.closed and self.muted != on:
                self.muted = on
                self._flush()

    def event(self, line):
        with self.lock:
            if self.closed:
                return
            if b'hfp call exit' in line or b'AT+CHUP' in line or line.strip() == b'ATA':
                self.boundary(False)
            elif b'tts_event_nodify ev:stop' in line:
                if self.allowed or self.started:
                    self._flush()
            elif not self.muted and b'tts_item ' in line:
                self._flush()
                name = b'ring1.act' if self.expected == 'call' else b'ring5.act'
                self.allowed = b'tts_item '+name+b' tts_path /NAND:K/' in line

    def tick(self, data):
        with self.lock:
            if self.closed:
                return
            self.device.reap()
            if not self.device.queue:
                self.started = False
            if data is None or len(data) < HEADER.size or len(data) % 2:
                return
            rate, end, seq = HEADER.unpack_from(data)
            count = (len(data)-HEADER.size)//2
            if count > end or count > MAX_BACKLOG:
                return
            if seq != self.epoch or end < self.offset or rate != RATE:
                if self.pending or self.started:
                    self._flush()
                self.epoch, self.offset = seq, 0
            if rate != RATE or end <= self.offset:
                return
            first = end-count
            start, self.offset = self.offset, end
            if not self.allowed or self.muted:
                return
            if first > start:
                self.gaps += first-start
                self._flush()
                return
            self.pending.extend(data[HEADER.size + 2*(start-first):])
            clip = self.clips[self.expected]
            n = min(PROBE, len(clip))
            if len(self.pending) < 2*n:
                return
            samples = array('h', self.pending[:2*len(clip)])
            if max(map(abs, samples)) < 5 and len(samples) < len(clip):
                return
            gain = match(samples, clip)
            if gain is None and len(samples) < min(len(clip), PROBE+3072):
                return
            self.allowed = False
            self.pending.clear()
            if gain is None:
                self.rejected += 1
                return
            pcm = array('h', (int(a*gain) for a in clip))
            self.device.send(pcm.tobytes())
            self.started = True
            self.sent += len(clip)
            self.matches += 1

    def close(self):
        with self.lock:
            if not self.closed:
                self.closed = True
                self.pending.clear()
                self.device.close()


def pump(vm, player, stop, log):
    pcm = vm.out/'speaker.pcm'
    previous = None
    partial = b''
    counters = None
    with (vm.out/'uart0.log').open('rb') as serial:
        serial.seek(0, 2)
        while not stop.wait(.006):
            with player.lock:
                if player.closed:
                    return
                lines = (partial+serial.read(65536)).split(b'\n')
                partial = lines.pop()[-1024:]
                for line in lines:
                    player.event(line)
                data = None
                try:
                    info = pcm.stat()
                    key = (info.st_mtime_ns, info.st_size)
                    if key != previous:
                        data = pcm.read_bytes()
                        previous = key
                except OSError:
                    pass
                player.tick(data)
                current = (player.resets, player.gaps, player.rejected, player.started)
                if current != counters:
                    print('%.3f reset=%d missing=%d rejected=%d playing=%d sent=%d' %
                          (time.monotonic(), *current, player.sent), file=log, flush=True)
                    counters = current


@contextmanager
def buffered(vm, device=None):
    clips = bank_clips(vm.sound_bank)
    player = Player(device if device is not None else WindowsSpeaker(), clips)
    vm.audio = player
    vm.speaker_pid = os.getpid()
    stop = threading.Event()

    def worker():
        with (vm.out/'playback.log').open('w', buffering=1) as log:
            try:
                pump(vm, player, stop, log)
            except Exception:
                traceback.print_exc(file=log)
                player.close()

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    try:
        yield player
    finally:
        stop.set()
        thread.join()
        player.close()
