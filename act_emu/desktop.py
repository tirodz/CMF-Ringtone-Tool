"""Windows desktop editor. All media and firmware operations stay local."""
from array import array
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox
import winsound

import cmf_act as codec
import jx402

BG, SURFACE, BUTTON = '#101112', '#1b1d1f', '#303336'
FG, MUTED, ACCENT, GREEN = '#faf9f6', '#adb2b8', '#ff6427', '#a2d9b0'
HOME = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[1]


def label(parent, text, size=10, color=FG, bold=False, **kwargs):
    return tk.Label(parent, text=text, fg=color, bg=parent['bg'], anchor='w', bd=0,
                    font=('Segoe UI', size, 'bold' if bold else 'normal'), **kwargs)


def button(parent, text, fn, primary=False):
    return tk.Button(parent, text=text, command=fn, cursor='hand2', relief='flat', bd=0,
                     font=('Segoe UI', 10, 'bold'), padx=14, pady=9,
                     bg=ACCENT if primary else BUTTON, fg=BG if primary else FG,
                     activebackground='#ff854e' if primary else '#44484b',
                     activeforeground=BG if primary else FG, disabledforeground='#818488')


def row(parent, **pack):
    frame = tk.Frame(parent, bg=parent['bg'])
    frame.pack(fill='x', **pack)
    return frame


class Studio:
    def __init__(self, root):
        self.root = root
        root.title('CMF Ringtone Tool  /  Watch Pro 2')
        root.configure(bg=BG)
        root.resizable(False, False)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.temp = tempfile.TemporaryDirectory()
        self.preview = Path(self.temp.name) / 'preview.wav'
        self.busy = False
        self.fw = self.source = self.blob = None
        self.slot = 0
        self.pcm = b''
        self.start, self.duration = tk.StringVar(value='0'), tk.StringVar(value='5')
        header = row(root, padx=26, pady=18)
        label(header, 'CMF', 17, ACCENT, True).pack(side='left')
        label(header, '   Ringtone Tool', 16, FG, True).pack(side='left')
        label(header, 'WATCH PRO 2    /    OFFLINE', 9, MUTED, True).pack(side='right')
        body = row(root, padx=26)
        left = tk.Frame(body, bg=SURFACE, padx=18, pady=18)
        left.pack(side='left', fill='y', padx=(0, 20))
        label(left, 'RINGTONE SLOT', 9, MUTED, True).pack(fill='x', pady=(0, 12))
        self.slots = []
        for i in range(5):
            b = button(left, f'Ring {i+1}', lambda i=i: self.choose_slot(i))
            b.configure(width=20, anchor='w', font=('Consolas', 11))
            b.pack(fill='x', pady=3)
            self.slots.append(b)
        self.fw_status = label(left, 'No firmware loaded', 10, MUTED, True)
        self.fw_status.pack(fill='x', pady=(23, 3))
        self.capacity = label(left, 'Open a stock .bin to build', 9, MUTED)
        self.capacity.pack(fill='x', pady=(0, 12))
        button(left, 'Open firmware…', self.open_fw).pack(fill='x', side='bottom')

        right = tk.Frame(body, bg=BG, width=570)
        right.pack(side='left', fill='both', expand=True)
        top = row(right, pady=(0, 10))
        self.title = label(top, 'Choose a sound', 15, FG, True)
        self.title.pack(side='left')
        button(top, 'Open audio…', self.open_source).pack(side='right')
        self.graph = tk.Canvas(right, bg=SURFACE, width=570, height=130,
                               highlightthickness=0)
        self.graph.pack(fill='x')
        self.graph.bind('<Configure>', lambda _: self.draw())
        self.summary = label(right, '', 10, MUTED)
        self.summary.pack(fill='x', pady=(8, 14))
        fields = row(right)
        self.inputs = []
        for caption, var in [('Start (seconds)', self.start), ('Length (seconds)', self.duration)]:
            col = tk.Frame(fields, bg=BG)
            col.pack(side='left', padx=(0, 18))
            label(col, caption, 9, MUTED).pack(fill='x', pady=(0, 4))
            box = tk.Entry(col, textvariable=var, bg=SURFACE, fg=FG, insertbackground=FG,
                           font=('Consolas', 12), relief='flat', width=15)
            box.pack(ipady=6)
            box.bind('<Return>', lambda _: self.render())
            self.inputs.append(box)
            var.trace_add('write', lambda *_: self.invalidate())
        self.convert = button(fields, 'Encode clip', self.render, True)
        self.convert.pack(side='right', anchor='s')
        controls = row(right, pady=(20, 14))
        self.play = button(controls, '▶   Preview', self.listen)
        self.play.pack(side='left')
        self.wav = button(controls, 'Save WAV', lambda: self.export('wav'))
        self.wav.pack(side='right')
        self.act = button(controls, 'Save ACT', lambda: self.export('act'))
        self.act.pack(side='right', padx=10)
        self.build = button(right, 'Build offline firmware copy…', lambda: self.export('bin'))
        self.build.pack(side='bottom', fill='x')
        self.status = label(root, 'Open your own audio or a Watch Pro 2 ACT file.', 10)
        self.status.pack(fill='x', padx=26, pady=(16, 4))
        label(root, 'Offline editor only. Do not flash exported firmware. Physical installation and recovery are untested.',
              9, MUTED).pack(fill='x', padx=26, pady=(0, 16))
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.playing = None
        self.refresh()
        for folder in (HOME, HOME / 'local', HOME.parent / 'local'):
            path = folder / jx402.STOCK_FILE
            if path.is_file():
                self.load_fw(path)
                break

    @property
    def name(self):
        return jx402.SLOTS[self.slot]

    @property
    def imported(self):
        return self.source is not None and self.source.suffix.lower() == '.act'

    def refresh(self):
        for i, b in enumerate(self.slots):
            key = jx402.SLOTS[i]
            length = f'{self.fw.sounds[key].seconds:.3f} s' if self.fw else ''
            b.configure(text=f'Ring {i+1}    {length:>7}', bg='#48261b' if i == self.slot else SURFACE,
                        fg=ACCENT if i == self.slot else FG, state='normal' if self.fw and not self.busy else 'disabled')
        if self.fw:
            self.fw_status.configure(text='✓  1.0.0.73 verified', fg=GREEN)
            self.capacity.configure(text=f'{len(self.fw.sdfs.get(self.name)):,} bytes available')
        for b in self.inputs:
            b.configure(state='disabled' if self.imported or self.busy else 'normal')
        self.convert.configure(state='normal' if self.source and not self.imported and not self.busy else 'disabled')
        for b in (self.play, self.wav, self.act, self.build):
            b.configure(state='normal' if self.blob and not self.busy else 'disabled')
        if not self.fw or not self.blob or len(self.blob) > len(self.fw.sdfs.get(self.name)) or (
                codec.unpack(self.blob).frames > self.fw.sounds[self.name].frames):
            self.build.configure(state='disabled')
        if self.blob:
            text = f'{len(self.pcm)/32000:.3f} s encoded     /     {len(self.blob):,} bytes     /     AAC-LC   16 kHz   mono'
        else:
            text = 'WAV, MP3, FLAC, OGG, M4A, AAC or Watch Pro 2 ACT'
        self.summary.configure(text=text)
        self.draw()

    def draw(self):
        g = self.graph
        g.delete('all')
        width = g.winfo_width()
        if not self.pcm:
            g.create_text(width/2, 65, text='Encoded preview will appear here', fill=MUTED,
                          font=('Segoe UI', 11))
            return
        samples = array('h', self.pcm)
        bands = max(1, (width-32)//4)
        for i in range(bands):
            band = samples[i*len(samples)//bands:(i+1)*len(samples)//bands]
            peak = max(1, max(map(abs, band), default=0)*52/32768)
            g.create_line(16+i*4, 65-peak, 16+i*4, 65+peak, fill=ACCENT, width=2)

    def invalidate(self):
        self.stop()
        self.pcm, self.blob = b'', None
        self.refresh()
        if self.source:
            self.status.configure(text='Encode the clip to preview or export your changes.', fg=MUTED)

    def job(self, text, fn, done):
        if self.busy:
            return
        self.busy = True
        self.status.configure(text=text, fg=MUTED)
        self.refresh()
        future = self.pool.submit(fn)

        def poll():
            if not future.done():
                self.root.after(50, poll)
                return
            self.busy = False
            try:
                done(future.result())
            except Exception as error:
                self.status.configure(text='Could not finish. Check the file and try again.', fg=ACCENT)
                messagebox.showerror('CMF Ringtone Tool', str(error), parent=self.root)
            self.refresh()
        poll()

    def open_fw(self):
        if not self.busy:
            path = filedialog.askopenfilename(filetypes=[('JX402 firmware', '*.bin')])
            if path:
                self.load_fw(Path(path))

    def load_fw(self, path):
        if self.busy:
            return
        self.fw = None
        self.fw_status.configure(text='No firmware loaded', fg=MUTED)
        self.capacity.configure(text='Open a stock .bin to build')
        self.invalidate()
        def ready(fw):
            self.fw = fw
            self.choose_slot(self.slot)
            self.status.configure(text=f'Stock firmware verified. Found {len(fw.sounds)} sounds in {fw.sdfs.count} resources.', fg=GREEN)
        self.job('Checking firmware and resource checksums…', lambda: jx402.Firmware.open(path), ready)

    def choose_slot(self, index):
        if self.busy or not self.fw:
            return
        self.slot = index
        if not self.imported:
            seconds = (self.fw.sounds[self.name].frames - 1)*codec.FRAME_TIME
            self.duration.set(f'{seconds:.3f}')
        self.refresh()
        if self.imported and self.blob:
            fits = str(self.build['state']) == 'normal'
            self.status.configure(text='ACT fits this slot.' if fits else 'ACT is too long or too large for this slot.',
                                  fg=GREEN if fits else ACCENT)

    def open_source(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(filetypes=[
            ('Audio', '*.wav *.mp3 *.flac *.ogg *.m4a *.aac *.act'), ('All files', '*.*')])
        if path:
            self.select(Path(path))

    def select(self, path):
        self.source = path
        self.title.configure(text=path.name if len(path.name) <= 28 else path.name[:21]+'…'+path.suffix)
        self.start.set('0')
        if self.fw:
            self.choose_slot(self.slot)
        self.render()

    def render(self):
        if self.busy or not self.source:
            return
        self.invalidate()
        source, start, seconds = self.source, self.start.get(), self.duration.get()

        def convert():
            if self.imported:
                if source.stat().st_size > 4_000_000:
                    raise ValueError('This ACT file is too large.')
                blob = source.read_bytes()
            elif self.fw:
                blob = self.fw.encode_clip(self.name, source, float(start), float(seconds))
            else:
                blob = codec.encode(codec.read_clip(source, float(start), float(seconds)))
            return blob, codec.decode(blob)

        def ready(result):
            self.blob, self.pcm = result
            self.status.configure(text='Decoded successfully. Preview plays the exported ACT audio.', fg=GREEN)
            if self.imported:
                self.choose_slot(self.slot)
        self.job('Processing audio locally…', convert, ready)

    def listen(self):
        if self.playing:
            self.stop()
            return
        if not self.pcm or self.busy:
            return
        try:
            self.preview.write_bytes(codec.wav_bytes(self.pcm))
            winsound.PlaySound(str(self.preview), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except (OSError, RuntimeError) as exc:
            self.status.configure(text=f'Preview unavailable. {exc}', fg=ACCENT)
            return
        self.play.configure(text='■   Stop')
        self.playing = self.root.after(round(len(self.pcm)/32) + 80, self.stop)

    def stop(self):
        if self.playing:
            self.root.after_cancel(self.playing)
            self.playing = None
            self.play.configure(text='▶   Preview')
            try:
                winsound.PlaySound(None, 0)
            except RuntimeError:
                self.status.configure(text='The audio device is unavailable.', fg=ACCENT)

    def export(self, kind):
        if self.busy or not self.blob or kind not in ('bin', 'act', 'wav'):
            return
        if kind == 'bin' and (not self.fw or str(self.build['state']) != 'normal'):
            return
        self.stop()
        stem = f'JX402-ring{self.slot+1}-offline-DO-NOT-FLASH' if kind == 'bin' else self.source.stem+'-converted'
        path = filedialog.asksaveasfilename(initialfile=f'{stem}.{kind}', defaultextension='.'+kind,
                                             filetypes=[(kind.upper(), '*.'+kind)], confirmoverwrite=False)
        if not path:
            return
        if Path(path).exists():
            messagebox.showerror('File exists', 'Choose a new filename. Existing files are kept unchanged.')
            return

        def write():
            if kind == 'bin':
                data = self.fw.build(self.name, self.blob)
            else:
                data = self.blob if kind == 'act' else codec.wav_bytes(self.pcm)
            codec.save_new(path, data)
        self.job('Building and checking output…', write, lambda _: self.status.configure(
            text='Saved and checked  /  '+Path(path).name[:64], fg=GREEN))

    def close(self):
        self.stop()
        self.pool.shutdown(wait=False)
        self.temp.cleanup()
        self.root.destroy()


if __name__ == '__main__':
    window = tk.Tk()
    testing = sys.argv[1:] == ['--self-test']
    if testing:
        window.withdraw()
        def fail_test(*args, **kwargs):
            raise SystemExit(1)
        messagebox.showerror = fail_test
        window.report_callback_exception = fail_test
    app = Studio(window)
    if testing:
        # Exercise the packaged GUI, FFmpeg subprocess and codec without playback.
        def check_startup():
            if app.busy:
                window.after(50, check_startup)
            elif not app.source:
                source = Path(app.temp.name) / 'silence.wav'
                source.write_bytes(codec.wav_bytes(bytes(4096)))
                app.select(source)
                window.after(50, check_startup)
            else:
                if not app.blob or len(app.pcm) != 6144:
                    raise SystemExit(1)
                app.close()
        window.after(50, check_startup)
    window.mainloop()
