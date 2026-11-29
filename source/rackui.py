# encoding: utf-8


'''
author: Taehong Kim
email: peppy0510@hotmail.com
'''


import math
import wx

from controls import SELECTION_ALPHA
from controls import parse_number
from utilities import CONTROL_ACCENT
from utilities import get_text_top
from utilities import mix


RACK = {
    'bg': '#111214',
    'panel': '#1d1f23',
    'band': '#17181b',
    'line': '#2b2e33',
    'text': '#e6e7e9',
    'dim': '#8b8f96',
    'faint': '#5a5e65',
    'shadow': '#000000',
    'lcd': '#111215',
    'lcd_rim': '#2b2e33',
    'lcd_grid': '#1e2126',
    'lcd_axis': '#343840',
    'lcd_text': '#7d828a',
    'knob': '#2a2d32',
    'knob_top': '#33363c',
    'knob_edge': '#3d4148',
    'track': '#2c2f35',
    'led_off': '#3a3d43',
    'button': '#26282d',
    'button_hover': '#2f3237',
    'button_down': '#202226',
    'button_edge': '#363940',
    'warn': '#ff9a3d',
}

FACES = {
    'master': ('#1d1f23', '#3d9bff'),
    'preamp': ('#1d1f23', '#c9ccd1'),
    'parametric': ('#1d1f23', '#3d9bff'),
    'graphic': ('#1d1f23', '#62b2ff'),
    'delay': ('#1d1f23', '#ff9a3d'),
    'stereo': ('#1d1f23', '#a894ff'),
    'vst': ('#1d1f23', '#ff9a3d'),
    'automaster': ('#1d1f23', '#7fb8ff'),
    'custom': ('#1d1f23', '#8b8f96'),
    'correction': ('#1d1f23', '#ff9a3d'),
}

HEADER_BAND = 30
TITLE_SIZE = 9
KNOB_RADIUS = 14
VALUE_SIZE = 7.5
CLICK_SLOP = 4
LABEL_HEIGHT = 11
LABEL_GAP = 8
KNOB_SWEEP = math.radians(270)
KNOB_START = math.radians(135)
DRAG_RANGE = 180.0
FINE = 10.0


FONTS = {}
GRAPHICS = {}
EXTENTS = {}


def get_key(colour):
    return colour if isinstance(colour, str) else tuple(wx.Colour(colour).Get(True))


def get_font(size, bold=False):
    # wx.Font rejects fractional sizes; FontInfo takes them
    key = (size, bold)
    if key not in FONTS:
        info = wx.FontInfo(size).FaceName('Segoe UI')
        FONTS[key] = wx.Font(info.Bold() if bold else info)
    return FONTS[key]


def get_pen(gc, colour, width, cap=None, join=None):
    # wx.Pen takes integer widths only
    key = ('pen', get_key(colour), width, cap, join)
    pen = GRAPHICS.get(key)
    if pen is None:
        info = wx.GraphicsPenInfo(wx.Colour(colour)).Width(width)
        if cap is not None:
            info = info.Cap(cap)
        if join is not None:
            info = info.Join(join)
        pen = GRAPHICS[key] = gc.CreatePen(info)
    return pen


def get_brush(gc, colour):
    key = ('brush', get_key(colour))
    brush = GRAPHICS.get(key)
    if brush is None:
        brush = GRAPHICS[key] = gc.CreateBrush(wx.Brush(wx.Colour(colour)))
    return brush


def set_font(gc, size, colour, bold=False):
    key = ('font', size, bold, get_key(colour))
    font = GRAPHICS.get(key)
    if font is None:
        font = GRAPHICS[key] = gc.CreateFont(get_font(size, bold), wx.Colour(colour))
    gc.SetFont(font)


def get_text_extent(gc, text, size, bold):
    key = (text, size, bold)
    extent = EXTENTS.get(key)
    if extent is None:
        if len(EXTENTS) > 4096:
            EXTENTS.clear()
        extent = EXTENTS[key] = gc.GetTextExtent(text)[:2]
    return extent


def draw_text(gc, text, x, y, size, colour, bold=False, align='left', engraved=False):
    set_font(gc, size, colour, bold)
    width, height = get_text_extent(gc, text, size, bold)
    if align == 'center':
        x -= width / 2
    elif align == 'right':
        x -= width
    # engraved is accepted for old callers and ignored
    gc.DrawText(text, x, y)
    return width, height


def fit_text(gc, text, limit):
    if gc.GetTextExtent(text)[0] <= limit:
        return text
    while text and gc.GetTextExtent(text + '…')[0] > limit:
        text = text[:-1]
    return text + '…'


LABEL_SIZE = 7.5
LABEL_SMALL = 6.5


def fit_label(gc, text, limit):
    for size in (LABEL_SIZE, LABEL_SMALL):
        set_font(gc, size, RACK['dim'])
        if gc.GetTextExtent(text)[0] <= limit:
            return text, size
    return fit_text(gc, text, limit), LABEL_SMALL


def fill_rect(gc, colour, x, y, width, height, radius=0):
    gc.SetPen(wx.TRANSPARENT_PEN)
    gc.SetBrush(get_brush(gc, colour))
    if radius:
        gc.DrawRoundedRectangle(x, y, width, height, radius)
    else:
        gc.DrawRectangle(x, y, width, height)


def draw_rails(gc, x, y, width, height, ear):
    fill_rect(gc, RACK['bg'], x, y, width, height)


def draw_faceplate(gc, x, y, width, height, face, ear, accent=None):
    fill_rect(gc, RACK['panel'], x, y, width, height, 3)
    band = min(height, HEADER_BAND)
    fill_rect(gc, RACK['band'], x, y, width, band, 3)
    if height > HEADER_BAND:
        fill_rect(gc, RACK['band'], x, y + band - 3, width, 3)
        fill_rect(gc, RACK['line'], x, y + HEADER_BAND, width, 1)
    if accent:
        fill_rect(gc, get_control_tone(accent), x, y + 6, 2, band - 12, 1)


def note_clip(clips, text, shown, x, y, width, height):
    # the canvas shows the whole of a cut text as the tooltip over where it was drawn
    if clips is not None and shown != text:
        clips.append((wx.Rect(int(x), int(y), int(math.ceil(width)), int(height)), text))


def draw_title(gc, left, y, title, subtitle, tone, limit, clips=None):
    middle = y + HEADER_BAND / 2
    set_font(gc, TITLE_SIZE, RACK['text'], bold=True)
    shown = fit_text(gc, title.upper(), limit)
    width = draw_text(gc, shown, left, middle - 8, TITLE_SIZE, RACK['text'], bold=True,
                      engraved=True)[0]
    note_clip(clips, title.upper(), shown, left, middle - 8, width, 16)
    if subtitle:
        set_font(gc, 8, tone)
        shown = fit_text(gc, subtitle, max(0, limit - width - 12))
        if shown != '…':
            sub_width = draw_text(gc, shown, left + width + 12, middle - 6, 8, tone,
                                  engraved=True)[0]
            note_clip(clips, subtitle, shown, left + width + 12, middle - 6, sub_width, 14)
    return width


CHIP_HEIGHT = 16
CHIP_PAD = 6
CHIP_GAP = 4
CHIP_TEXT = 6.5
CHIP_LIT = FACES['master'][1]
# the blue units' colours: the accent chosen in their place on their controls
BLUE_FACES = {FACES[kind][1].lower() for kind in ('master', 'parametric', 'graphic',
                                                  'automaster')}


def get_control_tone(accent):
    override = CONTROL_ACCENT['rack']
    if override and isinstance(accent, str) and accent.lower() in BLUE_FACES:
        return override
    return accent


def get_chip_width(gc, text):
    set_font(gc, CHIP_TEXT, RACK['text'], bold=True)
    return int(math.ceil(gc.GetTextExtent(text.upper())[0])) + CHIP_PAD * 2


def get_fill(lit, hovered, pressed, accent):
    if lit:
        if pressed:
            return mix(accent, '#000000', 0.15)
        if hovered:
            return mix(accent, '#ffffff', 0.18)
        return wx.Colour(accent)
    if pressed:
        return wx.Colour(RACK['button_down'])
    if hovered:
        return wx.Colour(RACK['button_hover'])
    return wx.Colour(RACK['button'])


def draw_chip_face(gc, rect, lit, hovered):
    fill = get_fill(lit, hovered, False, get_control_tone(CHIP_LIT))
    gc.SetPen(get_pen(gc, fill if lit else RACK['button_edge'], 1))
    gc.SetBrush(wx.Brush(fill))
    gc.DrawRoundedRectangle(rect.x + 0.5, rect.y + 0.5, rect.width - 1, rect.height - 1, 3)
    return '#101215' if lit else RACK['dim']


def draw_chip(gc, rect, text, lit, hovered=False):
    colour = draw_chip_face(gc, rect, lit, hovered)
    draw_text(gc, text.upper(), rect.x + rect.width / 2, rect.y + rect.height / 2 - 5.5, CHIP_TEXT,
              colour, bold=True, align='center')


ICON_CHIP = 18


def stroke_points(gc, cx, cy, points, close=False):
    path = gc.CreatePath()
    path.MoveToPoint(cx + points[0][0], cy + points[0][1])
    for x, y in points[1:]:
        path.AddLineToPoint(cx + x, cy + y)
    if close:
        path.CloseSubpath()
    gc.StrokePath(path)


# one stroke weight and about a 10 x 9 box each, so no icon outweighs the others
def draw_chip_glyph(gc, name, cx, cy, colour):
    pen = get_pen(gc, colour, 1.3, cap=wx.CAP_ROUND, join=wx.JOIN_ROUND)
    gc.SetPen(pen)
    gc.SetBrush(wx.TRANSPARENT_BRUSH)
    if name == 'meters':
        for index, height in enumerate((5, 9, 7)):
            x = cx - 3.5 + index * 3.5
            gc.StrokeLine(x, cy + 4.5 - height, x, cy + 4.5)
    elif name == 'controls':
        gc.StrokeLine(cx - 5, cy - 2.5, cx + 5, cy - 2.5)
        gc.StrokeLine(cx - 5, cy + 2.5, cx + 5, cy + 2.5)
        gc.SetBrush(wx.Brush(wx.Colour(colour)))
        gc.DrawEllipse(cx - 3.7, cy - 4.2, 3.4, 3.4)
        gc.DrawEllipse(cx + 0.3, cy + 0.8, 3.4, 3.4)
    elif name == 'loudness':
        stroke_points(gc, cx, cy, ((-5, 4), (5, 4), (5, -4.5)), close=True)
    elif name == 'stereo':
        gc.DrawEllipse(cx - 5.5, cy - 3.3, 6.6, 6.6)
        gc.DrawEllipse(cx - 1.1, cy - 3.3, 6.6, 6.6)
    elif name == 'spectrum':
        stroke_points(gc, cx, cy, ((-5, 4), (-3, -1), (-0.5, 1), (2, -4), (5, 2)))
    elif name == 'scope':
        stroke_points(gc, cx, cy, [(x / 2 - 5, -3.5 * math.sin(x / 20 * 2 * math.pi))
                                   for x in range(21)])
    elif name == 'spectrogram':
        for y, start, end in ((-3.5, -5, 1), (0, -2, 5), (3.5, -5, 3)):
            gc.StrokeLine(cx + start, cy + y, cx + end, cy + y)
    elif name == 'pin':
        stroke_points(gc, cx, cy, ((-2, -4.75), (2, -4.75), (2, -1.25), (4, 1.25), (-4, 1.25),
                                   (-2, -1.25)), close=True)
        gc.StrokeLine(cx, cy + 1.25, cx, cy + 4.75)
    elif name == 'bypass':
        # the signal jumps over the unit
        gc.DrawRectangle(cx - 2, cy + 0.5, 4, 4)
        gc.StrokeLine(cx - 6, cy + 2.5, cx - 2, cy + 2.5)
        gc.StrokeLine(cx + 2, cy + 2.5, cx + 6, cy + 2.5)
        stroke_points(gc, cx, cy, ((-4, 2.5), (-4, -3.5), (4, -3.5), (4, 2.5)))


def draw_icon_chip(gc, rect, glyph, lit, hovered=False):
    colour = draw_chip_face(gc, rect, lit, hovered)
    # the face is drawn half a pixel in; centre the glyph on what shows (measured)
    draw_chip_glyph(gc, glyph, rect.x + rect.width / 2 + 0.5, rect.y + rect.height / 2 + 0.5,
                    colour)


def draw_led(gc, cx, cy, on, colour, radius=5.5, off=None):
    tone = colour if on else (off or RACK['led_off'])
    gc.SetPen(get_pen(gc, tone, 1.6, cap=wx.CAP_ROUND))
    gc.SetBrush(wx.TRANSPARENT_BRUSH)
    arc = gc.CreatePath()
    arc.AddArc(cx, cy + 0.5, radius, math.radians(-60), math.radians(240), True)
    gc.StrokePath(arc)
    gc.StrokeLine(cx, cy - radius - 0.5, cx, cy - 1)


def draw_lcd(gc, rect):
    fill_rect(gc, RACK['lcd_rim'], rect.x - 1, rect.y - 1, rect.width + 2, rect.height + 2, 3)
    fill_rect(gc, RACK['lcd'], rect.x, rect.y, rect.width, rect.height, 2)


def get_arc(gc, cx, cy, radius, start, end):
    path = gc.CreatePath()
    if end < start:
        start, end = end, start
    path.AddArc(cx, cy, radius, start, end, True)
    return path


def draw_glyph(gc, name, cx, cy, size, colour):
    gc.SetPen(get_pen(gc, colour, 1.5, cap=wx.CAP_ROUND, join=wx.JOIN_ROUND))
    gc.SetBrush(wx.TRANSPARENT_BRUSH)
    half = size / 2
    if name == 'up' or name == 'down':
        sign = -1 if name == 'up' else 1
        path = gc.CreatePath()
        path.MoveToPoint(cx - half * 0.7, cy - sign * half * 0.35)
        path.AddLineToPoint(cx, cy + sign * half * 0.35)
        path.AddLineToPoint(cx + half * 0.7, cy - sign * half * 0.35)
        gc.StrokePath(path)
    elif name == 'left' or name == 'right':
        sign = -1 if name == 'left' else 1
        path = gc.CreatePath()
        path.MoveToPoint(cx - sign * half * 0.35, cy - half * 0.7)
        path.AddLineToPoint(cx + sign * half * 0.35, cy)
        path.AddLineToPoint(cx - sign * half * 0.35, cy + half * 0.7)
        gc.StrokePath(path)
    elif name == 'close':
        arm = half * 0.6
        gc.StrokeLine(cx - arm, cy - arm, cx + arm, cy + arm)
        gc.StrokeLine(cx - arm, cy + arm, cx + arm, cy - arm)
    elif name == 'plus':
        arm = half * 0.7
        gc.StrokeLine(cx - arm, cy, cx + arm, cy)
        gc.StrokeLine(cx, cy - arm, cx, cy + arm)


class Control:

    cursor = wx.CURSOR_HAND
    enabled = True
    tip = ''

    def __init__(self):
        self.rect = wx.Rect()
        self.hovered = False
        self.pressed = False

    def contains(self, point):
        return self.enabled and self.rect.Contains(point)

    def on_down(self, point, shift):
        self.pressed = True

    def on_drag(self, point, shift):
        pass

    def on_up(self, point):
        clicked = self.pressed and self.rect.Contains(point)
        self.pressed = False
        if clicked:
            self.on_click()

    def on_click(self):
        pass

    def on_dclick(self, point):
        pass

    def get_cursor(self, point):
        return self.cursor

    def draw(self, gc, accent):
        pass


class Knob(Control):

    cursor = wx.CURSOR_SIZENS

    def __init__(self, label, get, put, low, high, default, text, log=False,
                 bipolar=False, step=None, ends=None, scale=1.0, typed=None):
        super().__init__()
        self.ends = ends
        self.label = label
        self.get = get
        self.put = put
        self.low, self.high = low, high
        self.default = default
        self.text = text
        self.log = log
        self.bipolar = bipolar
        self.step = step
        # the typed number is the value times scale; typed instead maps the shown number back
        self.scale = scale
        self.typed = typed
        self.origin = None
        self.moved = False
        self.entry = None
        self.entry_geometry = (0, [])

    # callable: true draws the knob dimmed while its switch is off
    inactive = None

    def to_ratio(self, value):
        value = min(max(value, self.low), self.high)
        if self.log:
            return math.log(value / self.low) / math.log(self.high / self.low)
        return (value - self.low) / (self.high - self.low)

    def from_ratio(self, ratio):
        ratio = min(max(ratio, 0.0), 1.0)
        if self.log:
            value = self.low * math.exp(math.log(self.high / self.low) * ratio)
        else:
            value = self.low + (self.high - self.low) * ratio
        if self.step:
            value = round(value / self.step) * self.step
        return value

    def get_centre_y(self):
        radius = min(self.rect.width / 2 - 4, KNOB_RADIUS)
        return self.rect.y + LABEL_HEIGHT + LABEL_GAP + radius + 4.5

    def get_value_rect(self):
        # from under the knob body to the bottom of the control, wider than the digits
        radius = min(self.rect.width / 2 - 4, KNOB_RADIUS)
        top = round(self.get_centre_y() + radius)
        return wx.Rect(self.rect.x, top, self.rect.width, self.rect.bottom + 1 - top)

    def can_type(self):
        if not self.enabled:
            return False
        if self.typed is not None:
            return parse_number(self.text(self.get())) is not None
        return self.scale is not None

    def get_cursor(self, point):
        if self.can_type() and self.get_value_rect().Contains(point):
            return wx.CURSOR_IBEAM
        return self.cursor

    def get_entry_text(self):
        if self.typed is not None:
            return f'{parse_number(self.text(self.get())):g}'
        return f'{round(self.get() * self.scale, 2):g}'

    def put_typed(self, number):
        if self.typed is not None:
            value = self.typed(number)
            if value is not None:
                self.put(value)
            return
        value = min(max(number / self.scale, self.low), self.high)
        if self.step:
            value = round(value / self.step) * self.step
        self.put(value)

    def on_down(self, point, shift):
        super().on_down(point, shift)
        self.origin = (point.y, self.to_ratio(self.get()), shift)
        self.moved = False

    def on_drag(self, point, shift):
        if self.origin is None:
            return
        top, ratio, fine = self.origin
        # re-anchor when Shift changes mid-drag so the knob does not jump
        if shift != fine:
            self.origin = (point.y, self.to_ratio(self.get()), shift)
            return
        # a hand shakes a pixel or two while clicking; that is not a drag yet
        if not self.moved:
            if abs(point.y - top) < CLICK_SLOP:
                return
            self.moved = True
            top += CLICK_SLOP if point.y > top else -CLICK_SLOP
            self.origin = (top, ratio, fine)
        span = DRAG_RANGE * (FINE if shift else 1)
        self.put(self.from_ratio(ratio + (top - point.y) / span))

    def on_up(self, point):
        self.pressed = False
        self.origin = None

    def on_dclick(self, point):
        # a VST answers its default only once loaded
        self.put(self.default() if callable(self.default) else self.default)

    def get_reach(self, gc, width):
        # value text is left out, or the placement would shift with it
        radius = min(width / 2 - 4, KNOB_RADIUS)
        track = radius + 3
        reach = track + 1.5
        set_font(gc, 7.5, RACK['dim'])
        label, size = fit_label(gc, self.label, width - 2)
        set_font(gc, size, RACK['dim'])
        reach = max(reach, gc.GetTextExtent(label)[0] / 2)
        if self.ends:
            set_font(gc, 6, RACK['faint'])
            reach = max(reach, -math.cos(KNOB_START) * (track + 2) + 1 +
                        gc.GetTextExtent(self.ends[0])[0])
        return reach

    def draw(self, gc, accent):
        accent = get_control_tone(accent)
        rect = self.rect
        cx = rect.x + rect.width / 2
        radius = min(rect.width / 2 - 4, KNOB_RADIUS)
        idle = bool(self.inactive and self.inactive())
        if idle:
            accent = RACK['led_off']
        label, size = fit_label(gc, self.label, rect.width - 2)
        draw_text(gc, label, cx, rect.y + (LABEL_SIZE - size), size, RACK['faint'] if idle else RACK['dim'],
                  align='center', engraved=True)
        cy = self.get_centre_y()

        ratio = self.to_ratio(self.get()) if self.enabled else 0.0
        track = radius + 3
        gc.SetPen(get_pen(gc, RACK['track'], 2.5, cap=wx.CAP_BUTT))
        gc.SetBrush(wx.TRANSPARENT_BRUSH)
        gc.StrokePath(get_arc(gc, cx, cy, track, KNOB_START, KNOB_START + KNOB_SWEEP))
        if self.enabled:
            origin = KNOB_START + KNOB_SWEEP * (0.5 if self.bipolar else 0.0)
            angle = KNOB_START + KNOB_SWEEP * ratio
            if abs(angle - origin) > 0.01:
                gc.SetPen(get_pen(gc, accent, 2.5, cap=wx.CAP_BUTT))
                gc.StrokePath(get_arc(gc, cx, cy, track, origin, angle))

        body = radius - 2
        lit = self.hovered or self.pressed
        gc.SetPen(get_pen(gc, mix(RACK['knob_edge'], '#ffffff', 0.18) if lit else
                          RACK['knob_edge'], 1))
        gc.SetBrush(wx.Brush(wx.Colour(RACK['knob_top'] if lit else RACK['knob'])))
        gc.DrawEllipse(cx - body, cy - body, body * 2, body * 2)
        angle = KNOB_START + KNOB_SWEEP * ratio
        gc.SetPen(get_pen(gc, RACK['text'] if self.enabled and not idle else RACK['faint'], 2,
                          cap=wx.CAP_ROUND))
        gc.StrokeLine(cx + math.cos(angle) * body * 0.20, cy + math.sin(angle) * body * 0.20,
                      cx + math.cos(angle) * body * 0.78, cy + math.sin(angle) * body * 0.78)

        if self.ends:
            for text, angle, align in ((self.ends[0], KNOB_START, 'right'),
                                       (self.ends[1], KNOB_START + KNOB_SWEEP, 'left')):
                x = cx + math.cos(angle) * (track + 2)
                y = cy + math.sin(angle) * (track + 2)
                draw_text(gc, text, x + (-1 if align == 'right' else 1), y - 3, 6, RACK['faint'],
                          align=align)
        if self.entry is not None:
            self.draw_entry(gc, cx, cy + radius + 4, accent)
            return
        value = self.text(self.get()) if self.enabled else '—'
        draw_text(gc, value, cx, cy + radius + 4, VALUE_SIZE,
                  RACK['text'] if self.enabled and not idle else RACK['faint'], align='center')

    def draw_entry(self, gc, cx, top, accent):
        # NumberEntry.draw_entry paints in the window theme; the rack stays dark in both
        text = self.entry['text']
        set_font(gc, VALUE_SIZE, RACK['text'])
        width = gc.GetTextExtent(text)[0] if text else 0
        height = gc.GetTextExtent('0')[1]
        origin = cx - width / 2
        offsets = gc.GetPartialTextExtents(text) if text else []
        self.entry_geometry = (origin, offsets)

        def at(index):
            return origin + (offsets[index - 1] if index else 0)
        low, high = sorted((self.entry['anchor'], self.entry['caret']))
        if low < high:
            tone = wx.Colour(accent)
            gc.SetPen(wx.TRANSPARENT_PEN)
            gc.SetBrush(wx.Brush(wx.Colour(tone.Red(), tone.Green(), tone.Blue(),
                                           SELECTION_ALPHA)))
            gc.DrawRectangle(at(low), top - 1, at(high) - at(low), height + 2)
        if text:
            gc.DrawText(text, origin, top)
        fill_rect(gc, RACK['text'], round(at(self.entry['caret'])), top - 1, 1, height + 2)


class Switch(Control):

    WIDTH = 40
    HEIGHT = 20

    def __init__(self, label, get, put, text):
        super().__init__()
        self.label = label
        self.get = get
        self.put = put
        self.text = text

    def is_on(self):
        return self.get() >= 0.5

    def get_reach(self, gc, width):
        set_font(gc, 7.5, RACK['dim'])
        text, size = fit_label(gc, self.label, width - 2)
        set_font(gc, size, RACK['dim'])
        label = gc.GetTextExtent(text)[0] / 2
        return max(label, self.WIDTH / 2)

    def get_button(self):
        rect = self.rect
        radius = min(rect.width / 2 - 4, KNOB_RADIUS)
        cy = rect.y + LABEL_HEIGHT + LABEL_GAP + radius + 4.5
        return wx.Rect(int(rect.x + (rect.width - self.WIDTH) / 2), int(cy - self.HEIGHT / 2),
                       self.WIDTH, self.HEIGHT)

    def on_click(self):
        self.put(0.0 if self.is_on() else 1.0)

    def on_dclick(self, point):
        # a fast second press arrives as a double click
        self.on_click()

    def draw(self, gc, accent):
        accent = get_control_tone(accent)
        rect = self.rect
        cx = rect.x + rect.width / 2
        label, size = fit_label(gc, self.label, rect.width - 2)
        draw_text(gc, label, cx, rect.y + (LABEL_SIZE - size), size, RACK['dim'], align='center')
        button = self.get_button()
        on = self.is_on() and self.enabled
        fill = get_fill(on, self.hovered, self.pressed, accent)
        gc.SetPen(get_pen(gc, fill if on else RACK['button_edge'], 1))
        gc.SetBrush(wx.Brush(fill))
        gc.DrawRoundedRectangle(button.x + 0.5, button.y + 0.5, button.width - 1,
                                button.height - 1, 3)
        text = (self.text(self.get()) or ('ON' if on else 'OFF')).strip().upper()
        set_font(gc, 7.5, RACK['text'], bold=True)
        text = fit_text(gc, text, button.width - 6)
        draw_text(gc, text, cx, button.y + 3.5, 7.5, '#101215' if on else RACK['dim'],
                  bold=True, align='center')


class Fader(Control):

    cursor = wx.CURSOR_SIZENS
    THUMB = (14, 8)
    show_label = True

    def __init__(self, label, get, put, low, high, default, text):
        super().__init__()
        self.label = label
        self.get = get
        self.put = put
        self.low, self.high = low, high
        self.default = default
        self.text = text
        self.origin = None

    def get_slot(self):
        rect = self.rect
        return rect.y + 14, rect.y + rect.height - 16

    def to_y(self, value):
        top, bottom = self.get_slot()
        ratio = (min(max(value, self.low), self.high) - self.low) / (self.high - self.low)
        return bottom - (bottom - top) * ratio

    def on_down(self, point, shift):
        super().on_down(point, shift)
        self.origin = (point.y, self.get(), shift)

    def on_drag(self, point, shift):
        if self.origin is None:
            return
        top, value, fine = self.origin
        if shift != fine:
            self.origin = (point.y, self.get(), shift)
            return
        slot_top, slot_bottom = self.get_slot()
        per_pixel = (self.high - self.low) / max(1, slot_bottom - slot_top)
        if shift:
            per_pixel /= FINE
        value = value + (top - point.y) * per_pixel
        self.put(round(min(max(value, self.low), self.high) * 10) / 10)

    def on_up(self, point):
        self.pressed = False
        self.origin = None

    def on_dclick(self, point):
        self.put(self.default)

    def draw(self, gc, accent):
        accent = get_control_tone(accent)
        rect = self.rect
        cx = rect.x + rect.width / 2
        top, bottom = self.get_slot()
        fill_rect(gc, RACK['track'], cx - 1, top, 2, bottom - top, 1)
        zero = self.to_y(0)
        y = self.to_y(self.get())
        fill_rect(gc, accent, cx - 1, min(zero, y), 2, abs(zero - y), 1)

        width, height = self.THUMB
        lit = self.hovered or self.pressed
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(wx.Colour('#e6e7e9' if lit else '#c4c7cc')))
        gc.DrawRoundedRectangle(cx - width / 2, y - height / 2, width, height, 1.5)
        fill_rect(gc, '#2a2d32', cx - width / 2 + 2, y - 0.5, width - 4, 1)

        if self.hovered or self.pressed:
            draw_text(gc, self.text(self.get()), cx, rect.y, 7, RACK['text'], align='center')
        if self.show_label:
            draw_text(gc, self.label, cx, bottom + 4, 7, RACK['dim'], align='center',
                      engraved=True)


class Button(Control):

    HEIGHT = 22

    def __init__(self, caption, action, confirm=None, active=None):
        super().__init__()
        self.caption = caption
        self.action = action
        self.confirm = confirm
        self.active = active
        self.asking = None

    def get_width(self, gc):
        set_font(gc, 8.5, RACK['text'])
        widths = [gc.GetTextExtent(text)[0] for text in (self.caption, self.confirm) if text]
        return math.ceil(max(widths)) + 22

    def on_click(self):
        if self.confirm and self.asking is None:
            self.asking = wx.CallLater(4000, self.reset)
            return
        self.reset()
        self.action()

    def reset(self):
        if self.asking is not None:
            if self.asking.IsRunning():
                self.asking.Stop()
            self.asking = None
            if self.on_reset:
                self.on_reset()

    on_reset = None

    def draw(self, gc, accent):
        accent = get_control_tone(accent)
        rect = self.rect
        lit = self.active() if self.active else False
        if not self.enabled:
            fill = mix(RACK['button'], RACK['bg'], 0.5)
        else:
            fill = get_fill(lit, self.hovered, self.pressed, accent)
        gc.SetPen(get_pen(gc, fill if lit else RACK['button_edge'], 1))
        gc.SetBrush(wx.Brush(wx.Colour(fill)))
        gc.DrawRoundedRectangle(rect.x + 0.5, rect.y + 0.5, rect.width - 1, rect.height - 1, 3)
        caption = self.confirm if self.asking is not None else self.caption
        colour = '#101215' if lit else (RACK['warn'] if self.asking is not None else
                                        RACK['text'] if self.enabled else RACK['faint'])
        set_font(gc, 8.5, colour)
        caption = fit_text(gc, caption, rect.width - 8)
        width, height = gc.GetTextExtent(caption)[:2]
        gc.DrawText(caption, rect.x + (rect.width - width) / 2,
                    rect.y + (rect.height - height) / 2)


class Chip(Control):

    def __init__(self, caption, action, active, tip='', glyph=None):
        super().__init__()
        self.caption = caption
        self.action = action
        self.active = active
        # an icon chip has no words on it, so its tip carries the name
        self.tip = f'{caption}: {tip}' if glyph and tip else tip
        self.glyph = glyph

    def get_width(self, gc):
        return ICON_CHIP if self.glyph else get_chip_width(gc, self.caption)

    # toggles on press; a double click counts once
    def on_down(self, point, shift):
        self.action()

    def on_up(self, point):
        self.pressed = False

    def on_dclick(self, point):
        pass

    def draw(self, gc, accent):
        if self.glyph:
            draw_icon_chip(gc, self.rect, self.glyph, self.active(), self.hovered)
        else:
            draw_chip(gc, self.rect, self.caption, self.active(), self.hovered)


class IconButton(Button):

    SIZE = 18

    def __init__(self, glyph, action, confirm=None, tip=''):
        super().__init__('', action, confirm)
        self.glyph = glyph
        self.tip = tip

    def draw(self, gc, accent):
        accent = get_control_tone(accent)
        rect = self.rect
        asking = self.asking is not None
        if asking:
            fill = RACK['warn']
        elif self.pressed:
            fill = RACK['button_down']
        elif self.hovered:
            fill = RACK['button_hover']
        else:
            fill = None
        if fill:
            fill_rect(gc, fill, rect.x, rect.y, rect.width, rect.height, 3)
        colour = '#101215' if asking else (RACK['text'] if self.hovered else RACK['dim'])
        if not self.enabled:
            colour = RACK['led_off']
        draw_glyph(gc, self.glyph, rect.x + rect.width / 2, rect.y + rect.height / 2, 10,
                   colour)

    def contains(self, point):
        return self.rect.Contains(point) and self.enabled


class Power(Control):

    def __init__(self, get, put):
        super().__init__()
        self.get = get
        self.put = put

    def on_click(self):
        self.put(not self.get())

    def draw(self, gc, accent):
        accent = get_control_tone(accent)
        rect = self.rect
        if self.pressed or self.hovered:
            box = wx.Rect(rect).Inflate(2, 2)
            fill_rect(gc, RACK['button_down'] if self.pressed else RACK['button_hover'], box.x, box.y,
                      box.width, box.height, 3)
        on = self.get()
        tone = mix(accent, '#ffffff', 0.18) if on and self.hovered else accent
        draw_led(gc, rect.x + rect.width / 2, rect.y + rect.height / 2, on,
                 tone.GetAsString(wx.C2S_HTML_SYNTAX) if isinstance(tone, wx.Colour) else tone,
                 off=RACK['dim'] if self.hovered else None)


class Segment(Control):

    def __init__(self, options, get, put, vertical=False):
        super().__init__()
        self.options = options
        self.get = get
        self.put = put
        self.vertical = vertical
        self.hover_index = -1

    def get_cells(self):
        count = len(self.options)
        rect = self.rect
        cells = []
        for index in range(count):
            if self.vertical:
                height = rect.height / count
                cells.append(wx.Rect(rect.x, round(rect.y + height * index),
                                     rect.width, round(height) - 2))
            else:
                width = rect.width / count
                cells.append(wx.Rect(round(rect.x + width * index), rect.y,
                                     round(width) - 2, rect.height))
        return cells

    def get_index(self, point):
        for index, cell in enumerate(self.get_cells()):
            if cell.Contains(point):
                return index
        return -1

    def on_down(self, point, shift):
        super().on_down(point, shift)
        self.down_index = self.get_index(point)

    def on_up(self, point):
        self.pressed = False
        index = self.get_index(point)
        if index >= 0 and index == getattr(self, 'down_index', -1):
            self.put(self.options[index][0])

    def track(self, point):
        index = self.get_index(point) if self.rect.Contains(point) else -1
        changed = index != self.hover_index
        self.hover_index = index
        return changed

    def draw(self, gc, accent):
        accent = get_control_tone(accent)
        current = self.get() if self.enabled else None
        for index, (cell, (value, caption)) in enumerate(zip(self.get_cells(), self.options)):
            lit = value == current
            if lit:
                fill = accent
            elif self.hovered and index == self.hover_index:
                fill = RACK['button_hover']
            else:
                fill = RACK['button']
            if not self.enabled:
                fill = mix(RACK['button'], RACK['bg'], 0.5)
            gc.SetPen(get_pen(gc, fill if lit else RACK['button_edge'], 1))
            gc.SetBrush(wx.Brush(wx.Colour(fill)))
            gc.DrawRoundedRectangle(cell.x + 0.5, cell.y + 0.5, cell.width - 1,
                                    cell.height - 1, 3)
            colour = '#101215' if lit else (RACK['text'] if self.enabled else RACK['faint'])
            set_font(gc, 8, colour, bold=lit)
            text = fit_text(gc, caption, cell.width - 6)
            width = gc.GetTextExtent(text)[0]
            gc.DrawText(text, cell.x + (cell.width - width) / 2,
                        get_text_top(get_font(8, bold=lit), cell.y, cell.height))


def get_db_text(value):
    return f'{value:+.1f} dB' if abs(value) >= 0.05 else '0.0 dB'


def get_hz_text(value):
    if value >= 10000:
        return f'{value / 1000:.1f} kHz'
    if value >= 1000:
        return f'{value / 1000:.2f} kHz'
    return f'{round(value)} Hz'


def get_short_hz(value):
    if value >= 1000:
        text = f'{value / 1000:.1f}'.rstrip('0').rstrip('.')
        return text + 'k'
    return f'{round(value)}'
