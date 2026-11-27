# encoding: utf-8


'''
author: Taehong Kim
email: peppy0510@hotmail.com
'''


import ctypes
import math
import threading
import time
import warnings

import numpy

import correction


RATE = 48000
SWEEP_SECONDS = 4.0
SWEEP_LOW = 15.0
SWEEP_HIGH = 22000.0
FADE_IN = 0.05
FADE_OUT = 0.01
PREROLL = 0.6
TAIL = 1.5
# the engine reloads its file when sound starts; give the rack-off write time to land
SETTLE = 0.5
WINDOW_BEFORE = 0.002
WINDOW_AFTER = 0.5
WINDOW_FADE = 0.1
LOW = 20.0
HIGH = 20000.0
POINTS = 400
MAX_POSITIONS = 5
CLIP_LEVEL = -1.0
QUIET_LEVEL = -40.0
LOW_SNR = 30.0
COINIT_MULTITHREADED = 0x0
LIST_TIMEOUT = 5.0
DEFAULT_SETTINGS = {'input': None, 'input_name': '', 'channel': 0, 'play': 'both',
                    'level': -24.0, 'calibration': None, 'calibration_file': ''}


def make_sweep(level, seconds=SWEEP_SECONDS, rate=RATE):
    # exponential sweep and its inverse (time reversed, falling 6 dB per octave)
    count = int(seconds * rate)
    t = numpy.arange(count) / rate
    ratio = math.log(SWEEP_HIGH / SWEEP_LOW)
    phase = 2 * math.pi * SWEEP_LOW * seconds / ratio * (numpy.exp(t * ratio / seconds) - 1)
    sweep = numpy.sin(phase)
    envelope = numpy.ones(count)
    fade_in, fade_out = int(FADE_IN * rate), int(FADE_OUT * rate)
    envelope[:fade_in] = 0.5 - 0.5 * numpy.cos(numpy.pi * numpy.arange(fade_in) / fade_in)
    envelope[-fade_out:] = 0.5 + 0.5 * numpy.cos(numpy.pi * numpy.arange(fade_out) / fade_out)
    sweep *= envelope
    inverse = sweep[::-1] * numpy.exp(-t * ratio / seconds)
    return sweep * 10 ** (level / 20), inverse


def get_impulse(recorded, inverse):
    size = 1 << int(math.ceil(math.log2(len(recorded) + len(inverse))))
    spectrum = numpy.fft.rfft(recorded, size) * numpy.fft.rfft(inverse, size)
    return numpy.fft.irfft(spectrum, size)


def get_response(impulse, rate=RATE):
    # gate around the direct sound: room modes stay in, the tail of the decay does not
    peak = int(numpy.argmax(numpy.abs(impulse)))
    start = max(0, peak - int(WINDOW_BEFORE * rate))
    stop = min(len(impulse), peak + int(WINDOW_AFTER * rate))
    piece = impulse[start:stop].copy()
    fade = min(int(WINDOW_FADE * rate), len(piece))
    piece[-fade:] *= 0.5 + 0.5 * numpy.cos(numpy.pi * numpy.arange(fade) / fade)
    size = 1 << int(math.ceil(math.log2(max(len(piece), rate))))
    spectrum = numpy.abs(numpy.fft.rfft(piece, size))
    freqs = numpy.fft.rfftfreq(size, 1.0 / rate)
    grid = numpy.exp(numpy.linspace(math.log(LOW), math.log(HIGH), POINTS))
    level = 20 * numpy.log10(numpy.maximum(spectrum, 1e-12))
    return grid, numpy.interp(grid, freqs, level)


def get_levels(recorded, rate=RATE):
    # dBFS; the noise is what came in before the sweep
    noise = recorded[:int(PREROLL * rate * 0.8)]
    peak = float(numpy.max(numpy.abs(recorded))) if len(recorded) else 0.0
    rms = float(numpy.sqrt(numpy.mean(noise ** 2))) if len(noise) else 0.0
    return 20 * math.log10(max(peak, 1e-9)), 20 * math.log10(max(rms, 1e-9))


def check(peak, noise):
    if peak > CLIP_LEVEL:
        return 'The microphone clipped: lower LEVEL or the input gain'
    if peak < QUIET_LEVEL:
        return 'Too quiet: raise LEVEL, the volume or the input gain'
    if peak - noise < LOW_SNR:
        return 'Noisy room or low level: the result may be rough'
    return ''


def calibrate(levels, grid, calibration):
    if not calibration:
        return levels
    source = numpy.array(calibration, dtype=float)
    offset = numpy.interp(numpy.log(grid), numpy.log(source[:, 0]), source[:, 1])
    return levels - offset


def average(takes):
    # each take is lined up on its 500 Hz-2 kHz level first; positions differ in distance
    grid = takes[0][0]
    window = (grid >= correction.REFERENCE[0]) & (grid <= correction.REFERENCE[1])
    lined = [levels - numpy.mean(levels[window]) for _, levels in takes]
    return grid, numpy.mean(lined, axis=0)


def to_points(grid, levels):
    return [[round(float(freq), 2), round(float(level), 2)] for freq, level in zip(grid, levels)]


def list_inputs():
    # soundcard needs a thread of its own; the UI thread already holds COM
    found = {}

    def read():
        try:
            import soundcard
        except ImportError as error:
            found['error'] = f'Could not load soundcard ({error})'
            return
        result = ctypes.windll.ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        try:
            found['inputs'] = [{'id': microphone.id, 'name': microphone.name}
                               for microphone in soundcard.all_microphones()]
        except (RuntimeError, OSError) as error:
            found['error'] = str(error) or type(error).__name__
        finally:
            if result >= 0:
                ctypes.windll.ole32.CoUninitialize()

    thread = threading.Thread(target=read, name='measure-inputs', daemon=True)
    thread.start()
    thread.join(LIST_TIMEOUT)
    if 'error' in found:
        raise RuntimeError(found['error'])
    return found.get('inputs', [])


class Sweep(threading.Thread):

    def __init__(self, speaker, microphone, channel, play, level, calibration, done):
        super().__init__(name='measure-sweep', daemon=True)
        self.speaker = speaker
        self.microphone = microphone
        self.channel = channel
        self.play = play
        self.level = level
        self.calibration = calibration
        self.done = done
        self.error = ''

    def run(self):
        warnings.simplefilter('ignore')
        # import first: soundcard fails when COM is already open, and a new thread needs its own
        try:
            import soundcard
        except ImportError as error:
            self.done(None, f'Could not load soundcard ({error})')
            return
        result = ctypes.windll.ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        import comtypes
        try:
            take = self.measure(soundcard)
        except (RuntimeError, IndexError, OSError, comtypes.COMError) as error:
            # soundcard raises RuntimeError for a busy device, IndexError for a missing one
            self.done(None, str(error) or type(error).__name__)
            return
        finally:
            if result >= 0:
                ctypes.windll.ole32.CoUninitialize()
        self.done(take, '')

    def find_speaker(self, soundcard):
        if self.speaker:
            for speaker in soundcard.all_speakers():
                if correction.get_guid(speaker.id).lower() == self.speaker.lower():
                    return speaker
            raise RuntimeError('The output device is not connected')
        return soundcard.default_speaker()

    def measure(self, soundcard):
        speaker = self.find_speaker(soundcard)
        if self.microphone:
            microphone = soundcard.get_microphone(self.microphone)
        else:
            microphone = soundcard.default_microphone()
        sweep, inverse = make_sweep(self.level)
        signal = numpy.zeros((len(sweep), 2), dtype='float32')
        if self.play in ('both', 'left'):
            signal[:, 0] = sweep
        if self.play in ('both', 'right'):
            signal[:, 1] = sweep
        total = int((PREROLL + SWEEP_SECONDS + TAIL) * RATE)
        channels = min(2, microphone.channels)
        player = threading.Thread(target=self.play_sweep, args=(speaker, signal),
                                  name='measure-play', daemon=True)
        time.sleep(SETTLE)
        with microphone.recorder(samplerate=RATE, channels=channels) as recorder:
            recorder.record(numframes=None)
            player.start()
            recorded = recorder.record(numframes=total)
        player.join()
        if self.error:
            raise RuntimeError(self.error)
        column = min(self.channel, recorded.shape[1] - 1)
        recorded = recorded[:, column].astype('float64')
        peak, noise = get_levels(recorded)
        grid, levels = get_response(get_impulse(recorded, inverse))
        levels = calibrate(levels, grid, self.calibration)
        return {'grid': grid, 'levels': levels, 'peak': peak, 'noise': noise,
                'warning': check(peak, noise)}

    def play_sweep(self, speaker, signal):
        result = ctypes.windll.ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        try:
            time.sleep(PREROLL)
            with speaker.player(samplerate=RATE, channels=2) as player:
                player.play(signal)
        except (RuntimeError, OSError) as error:
            self.error = str(error) or type(error).__name__
        finally:
            if result >= 0:
                ctypes.windll.ole32.CoUninitialize()
