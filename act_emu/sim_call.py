"""Lifetime of one incoming-call alert on the simulated hands-free link."""
import asyncio
import threading


class Call:
    def __init__(self, audio):
        self.audio = audio
        self.done = asyncio.Event()
        self.loop = asyncio.get_running_loop()
        self.reason = None
        self.lock = threading.Lock()

    def end(self, reason):
        with self.lock:
            if self.reason is not None:
                return
            self.reason = reason
            try:
                if self.audio:
                    self.audio.boundary(False)
            finally:
                self.loop.call_soon_threadsafe(self.done.set)

    async def wait(self, seconds):
        if self.reason is None:
            try:
                await asyncio.wait_for(self.done.wait(), seconds)
            except asyncio.TimeoutError:
                pass
        return self.reason is not None

    async def run(self, setup, notify, clear, *, delay=.35, interval=2.3, repeats=5):
        try:
            if self.audio:
                self.audio.boundary(True)
            setup()
            if not await self.wait(delay):
                for _ in range(repeats):
                    if self.reason is not None:
                        break
                    notify()
                    if await self.wait(interval):
                        break
        finally:
            try:
                self.end('timeout' if not self.reason else self.reason)
            finally:
                clear()
        return self.reason
