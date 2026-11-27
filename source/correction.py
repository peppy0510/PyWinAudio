# encoding: utf-8


'''
author: Taehong Kim
email: peppy0510@hotmail.com
'''


import math
import os
import re
import time

import numpy

import dsp
import eapo

from mixer import MULTIMEDIA
from mixer import RENDER


MAX_BANDS = 10
MAX_PROFILES = 4
MAX_POINTS = 400
GRID_COUNT = 256
CUT_LIMIT = -15.0
STOP_ERROR = 0.75
REFERENCE = (500.0, 2000.0)
TAPER_OCTAVES = 0.5
SHELF_FREQ = 120.0
DEVICE_ACTIVE = 1
CACHE_SECONDS = 1.0

# bass lift of the target in dB
TARGETS = (('flat', 'Flat', 0.0), ('room', 'Room', 3.0), ('warm', 'Warm', 6.0))

DEFAULT_PROFILE = {'name': 'Profile 1', 'source': '', 'file': '', 'measured': None,
                   'bands': [], 'freqs': [], 'gains': [], 'target': 'room', 'tilt': -0.8,
                   'limit': 300.0, 'max_boost': 0.0, 'amount': 1.0}

DEFAULT_DEVICE = {'at': 0.0, 'id': None, 'enumerator': None}

COMMAND = re.compile(r'^\s*(filter\s*\d*|preamp|graphiceq)\s*:', re.IGNORECASE)


def make_profile(name):
    profile = dict(DEFAULT_PROFILE, name=name)
    profile['bands'] = []
    return profile


def make_unit():
    return {'kind': 'correction', 'on': True, 'device': None, 'profile': 0,
            'headroom': True, 'bypass': False, 'profiles': [make_profile('Profile 1')]}


def get_profile(unit):
    profiles = unit['profiles']
    index = min(max(unit.get('profile', 0), 0), len(profiles) - 1)
    unit['profile'] = index
    return profiles[index]


def get_grid(count=GRID_COUNT):
    return numpy.asarray(dsp.get_frequencies(count))


def get_band_curve(band, freqs):
    (b0, b1, b2), (a0, a1, a2) = dsp.get_coefficients(band)
    z = numpy.exp(-1j * 2 * math.pi * numpy.asarray(freqs) / dsp.SAMPLE_RATE)
    value = numpy.abs((b0 + b1 * z + b2 * z * z) / (a0 + a1 * z + a2 * z * z))
    return 20 * numpy.log10(numpy.maximum(value, 1e-9))


def get_bands_curve(bands, freqs):
    total = numpy.zeros(len(freqs))
    for band in bands:
        if band.get('on', True):
            total += get_band_curve(band, freqs)
    return total


def parse_text(text, name=''):
    lines = text.splitlines()
    if any(COMMAND.match(line) for line in lines):
        return parse_filters(text, name)
    return parse_measurement(lines, name)


def parse_filters(text, name):
    units = eapo.parse(text)
    bands = [dict(band) for unit in units if unit['kind'] == 'parametric'
             for band in unit['bands'] if band.get('on', True)]
    if bands:
        return {'source': 'filters', 'file': name, 'bands': bands[:20]}
    for unit in units:
        if unit['kind'] == 'graphic':
            return {'source': 'graphic', 'file': name, 'freqs': list(unit['freqs']),
                    'gains': list(unit['gains'])}
    raise ValueError('No filters found in the file')


def parse_measurement(lines, name):
    points = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped[0] in '*#;':
            continue
        values = re.split(r'[,;\t ]+', stripped)
        try:
            freq, level = float(values[0]), float(values[1])
        except (ValueError, IndexError):
            continue
        if freq > 0 and math.isfinite(level):
            points.append((freq, level))
    points.sort()
    if len(points) < 16 or points[-1][0] < 200 or points[0][0] > 200:
        raise ValueError('Not a measurement: expected frequency and level columns')
    return {'source': 'measured', 'file': name, 'measured': thin(points)}


def thin(points):
    freqs = numpy.array([freq for freq, level in points])
    levels = numpy.array([level for freq, level in points])
    if len(points) > MAX_POINTS:
        target = numpy.exp(numpy.linspace(math.log(freqs[0]), math.log(freqs[-1]), MAX_POINTS))
        edges = numpy.sqrt(target[1:] * target[:-1])
        slots = numpy.searchsorted(edges, freqs)
        sums = numpy.bincount(slots, levels, MAX_POINTS)
        counts = numpy.bincount(slots, None, MAX_POINTS)
        keep = counts > 0
        freqs, levels = target[keep], sums[keep] / counts[keep]
    return [[round(float(freq), 2), round(float(level), 2)] for freq, level in zip(freqs, levels)]


def read_file(path):
    with open(path, 'rb') as file:
        raw = file.read()
    for encoding in ('utf-8-sig', 'utf-16', 'cp949', 'latin-1'):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if '\x00' not in text:
            break
    return parse_text(text, os.path.basename(path))


def smooth(points, freqs):
    # 1/6 octave in the bass, 1/3 above 500 Hz, on a 1/48 octave grid
    source = numpy.array(points, dtype=float)
    low, high = source[0, 0], source[-1, 0]
    steps = max(2, int(math.log2(high / low) * 48) + 1)
    fine = numpy.exp(numpy.linspace(math.log(low), math.log(high), steps))
    level = numpy.interp(numpy.log(fine), numpy.log(source[:, 0]), source[:, 1])
    total = numpy.concatenate(([0.0], numpy.cumsum(level)))
    half = numpy.where(fine < 500, 4, 8)
    index = numpy.arange(steps)
    start = numpy.maximum(index - half, 0)
    stop = numpy.minimum(index + half + 1, steps)
    smoothed = (total[stop] - total[start]) / (stop - start)
    curve = numpy.interp(numpy.log(freqs), numpy.log(fine), smoothed)
    valid = (freqs >= low) & (freqs <= high)
    return curve, valid


def get_target(profile, freqs):
    lift = dict((key, value) for key, label, value in TARGETS).get(profile.get('target'), 0.0)
    tilt = profile.get('tilt', 0.0) * numpy.log2(freqs / 1000.0)
    return tilt + lift / (1 + (freqs / SHELF_FREQ) ** 2)


def get_weight(profile, freqs, valid):
    limit = profile.get('limit', 300.0)
    octaves = numpy.log2(freqs / limit)
    weight = numpy.where(octaves <= 0, 1.0,
                         numpy.where(octaves >= TAPER_OCTAVES, 0.0,
                                     0.5 + 0.5 * numpy.cos(math.pi * octaves / TAPER_OCTAVES)))
    return weight * valid


def get_aligned(profile, freqs):
    measured, valid = smooth(profile['measured'], freqs)
    target = get_target(profile, freqs)
    window = valid & (freqs >= REFERENCE[0]) & (freqs <= REFERENCE[1])
    if not window.any():
        window = valid
    offset = float(numpy.mean((measured - target)[window]))
    return measured - offset, target, valid


def get_wanted(profile, freqs):
    aligned, target, valid = get_aligned(profile, freqs)
    boost = max(0.0, profile.get('max_boost', 0.0))
    wanted = numpy.clip(target - aligned, CUT_LIMIT, boost)
    return wanted * get_weight(profile, freqs, valid) * profile.get('amount', 1.0)


def get_q(residual, index, freqs):
    # width where the error stays above half its peak, as an octave bandwidth
    peak = residual[index]
    left = right = index
    while left > 0 and residual[left - 1] * peak > 0 and abs(residual[left - 1]) > abs(peak) / 2:
        left -= 1
    while right < len(residual) - 1 and residual[right + 1] * peak > 0 and \
            abs(residual[right + 1]) > abs(peak) / 2:
        right += 1
    width = max(math.log2(freqs[right] / freqs[left]), 0.1)
    ratio = 2 ** width
    return min(max(math.sqrt(ratio) / (ratio - 1), 0.6), 6.0)


def fit(profile, freqs=None):
    freqs = get_grid() if freqs is None else freqs
    wanted = get_wanted(profile, freqs)
    live = numpy.abs(wanted) > 1e-6
    boost = max(0.0, profile.get('max_boost', 0.0))
    bands = []
    for _ in range(MAX_BANDS):
        residual = (wanted - get_bands_curve(bands, freqs)) * live
        index = int(numpy.argmax(numpy.abs(residual)))
        if abs(residual[index]) < STOP_ERROR:
            break
        bands.append({'type': 'PK', 'freq': float(freqs[index]),
                      'gain': float(residual[index]), 'q': get_q(residual, index, freqs),
                      'on': True})
        refine(bands, wanted, live, freqs, boost)
    bands = [band for band in bands if abs(band['gain']) >= 0.3]
    for band in bands:
        band['freq'] = round(band['freq'], 1)
        band['gain'] = round(band['gain'], 1)
        band['q'] = round(band['q'], 2)
    return sorted(bands, key=lambda band: band['freq'])


def refine(bands, wanted, live, freqs, boost, rounds=4):
    # a peak filter's dB curve is close to linear in its gain, so solve each gain in turn
    weight = live.astype(float)
    for _ in range(rounds):
        for band in bands:
            others = get_bands_curve([item for item in bands if item is not band], freqs)
            shape = get_band_curve(dict(band, gain=6.0), freqs) / 6.0
            norm = float(numpy.sum(weight * shape * shape))
            if norm <= 1e-9:
                continue
            gain = float(numpy.sum(weight * (wanted - others) * shape)) / norm
            band['gain'] = min(max(gain, CUT_LIMIT), boost)


def update(profile):
    if profile.get('source') == 'measured' and profile.get('measured'):
        profile['bands'] = fit(profile)


def get_applied(profile):
    source = profile.get('source')
    if source == 'filters':
        amount = profile.get('amount', 1.0)
        return [dict(band, gain=round(band.get('gain', 0.0) * amount, 2)) for band in
                profile['bands'] if band.get('on', True)]
    if source == 'measured':
        return [band for band in profile['bands'] if band.get('on', True)]
    return []


def get_graphic(profile):
    amount = profile.get('amount', 1.0)
    return list(profile.get('freqs', ())), [round(gain * amount, 2) for gain in
                                            profile.get('gains', ())]


def get_curve(profile, freqs):
    freqs = numpy.asarray(freqs)
    if profile.get('source') == 'graphic':
        points, gains = get_graphic(profile)
        return numpy.asarray(dsp.get_graphic_curve(points, gains, list(freqs)))
    return get_bands_curve(get_applied(profile), freqs)


def get_headroom(unit):
    if not unit.get('headroom', True):
        return 0.0
    peak = float(numpy.max(get_curve(get_profile(unit), get_grid(240))))
    return math.ceil(peak * 10) / 10 if peak > 0.05 else 0.0


def has_data(profile):
    source = profile.get('source')
    if source == 'graphic':
        return bool(profile.get('freqs'))
    return bool(profile.get('bands'))


def get_unit_curve(unit, freqs, device=None):
    # None when the engine skips the unit for this device
    if not unit.get('on', True) or unit.get('bypass') or not applies(unit, device):
        return None
    profile = get_profile(unit)
    if not has_data(profile):
        return None
    return list(get_curve(profile, freqs) - get_headroom(unit))


def applies(unit, device):
    bound = (unit.get('device') or {}).get('id')
    return not bound or device is None or bound.lower() == device.lower()


def render(unit):
    if unit.get('bypass'):
        return []
    profile = get_profile(unit)
    if not has_data(profile):
        return []
    lines = []
    headroom = get_headroom(unit)
    if headroom:
        lines.append(f'Preamp: {eapo.get_number(-headroom)} dB')
    if profile.get('source') == 'graphic':
        points, gains = get_graphic(profile)
        lines.append('GraphicEQ: ' + '; '.join(f'{eapo.get_number(freq)} {eapo.get_number(gain)}'
                                               for freq, gain in zip(points, gains)))
    else:
        lines += [eapo.render_band(band) for band in get_applied(profile)]
    bound = (unit.get('device') or {}).get('id')
    # the engine matches every word of the pattern against name, connection and GUID
    if bound:
        lines = [f'Device: {bound}'] + lines + ['Device: all']
    return lines


def get_guid(device_id):
    # '{0.0.0.00000000}.{guid}' -> '{guid}'
    return device_id.rsplit('.', 1)[-1] if device_id else None


def get_default_guid():
    cache = DEFAULT_DEVICE
    now = time.perf_counter()
    if now - cache['at'] < CACHE_SECONDS:
        return cache['id']
    cache['at'] = now
    import comtypes
    from pycaw.constants import CLSID_MMDeviceEnumerator
    from pycaw.pycaw import IMMDeviceEnumerator
    try:
        if cache['enumerator'] is None:
            cache['enumerator'] = comtypes.CoCreateInstance(
                CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, comtypes.CLSCTX_INPROC_SERVER)
        device = cache['enumerator'].GetDefaultAudioEndpoint(RENDER, MULTIMEDIA)
        cache['id'] = get_guid(device.GetId())
    except (OSError, comtypes.COMError):
        # no output device at all
        cache['id'] = None
    return cache['id']


def list_outputs():
    import comtypes
    from pycaw.pycaw import AudioUtilities
    try:
        devices = AudioUtilities.GetAllDevices(RENDER, DEVICE_ACTIVE)
    except (OSError, comtypes.COMError):
        return []
    outputs = []
    for device in devices:
        guid = get_guid(device.id)
        if guid:
            outputs.append({'id': guid, 'name': device.FriendlyName or guid})
    return sorted(outputs, key=lambda item: item['name'].lower())
