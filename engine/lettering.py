"""Flat lettering inside a scene, shaped by HarfBuzz so Burmese and other complex scripts come out right.

The caption font has Latin letters only. This is for text that belongs to the picture: a phone screen, a sign, a title.
"""

import os
import sys
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from .core import eye3, sat

LATIN = Path(__file__).resolve().parent / "fonts" / "Fredoka.ttf"
BURMESE = (0x1000, 0x109F), (0xA9E0, 0xA9FF), (0xAA60, 0xAA7F)
# Unicode Burmese fonts, best match for the rounded bold look first. None is bundled.
FONTS = (
    "mmrtextb.ttf",
    "Pyidaungsu*Bold*.ttf",
    "NotoSansMyanmar*Bold*.*tf",
    "NotoSansMyanmar*.tt*",
    "NotoSansMyanmar*.otf",
    "Padauk*Bold*.ttf",
    "Padauk*.ttf",
    "Pyidaungsu*.ttf",
    "mmrtext.ttf",
    "Myanmar*MN.ttc",
)
EM = 1000
ROWS = 110


def _folders():
    home = Path.home()
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        return [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"] + (
            [Path(local) / "Microsoft/Windows/Fonts"] if local else []
        )
    if sys.platform == "darwin":
        return [home / "Library/Fonts", Path("/Library/Fonts"), Path("/System/Library/Fonts")]
    return [home / ".local/share/fonts", home / ".fonts", Path("/usr/local/share/fonts"), Path("/usr/share/fonts")]


@lru_cache(None)
def burmese_font():
    """The first Unicode Burmese font installed on this computer, or None."""
    folders = [f for f in _folders() if f.is_dir()]
    for pattern in FONTS:
        for folder in folders:
            for path in sorted(folder.rglob(pattern)):
                return path
    return None


def _is_burmese(ch):
    return any(a <= ord(ch) <= b for a, b in BURMESE)


def _pieces(text, font):
    """Split into (start, string, font path). Spaces and punctuation stay with the script before them."""
    if font:
        return [(0, text, Path(font))]
    script = None
    kinds = []
    for ch in text:
        if _is_burmese(ch):
            script = True
        elif ch.isalnum():
            script = False
        kinds.append(script)
    first = next((k for k in kinds if k is not None), False)
    kinds = [first if k is None else k for k in kinds]
    pieces = []
    start = 0
    for i in range(1, len(text) + 1):
        if i == len(text) or kinds[i] != kinds[start]:
            path = burmese_font() if kinds[start] else LATIN
            if path is None:
                raise RuntimeError(
                    "No Burmese font found. Install Noto Sans Myanmar, Padauk or Pyidaungsu, or pass font='path/to/font.ttf'."
                )
            pieces.append((start, text[start:i], path))
            start = i
    return pieces


@lru_cache(None)
def _face(path):
    try:
        import uharfbuzz as hb
    except ImportError as e:
        raise RuntimeError("Lettering needs uharfbuzz: python -m pip install -r requirements.txt") from e
    font = hb.Font(hb.Face(hb.Blob.from_file_path(str(path))))
    font.scale = (EM, EM)
    font.set_variations({"wght": 700})  # ignored by fonts without a weight axis
    return hb, font


class _Pen:
    """Collects a glyph outline as straight edges."""

    def __init__(self, dx, dy):
        self.at = np.array([dx, dy], float)
        self.edges = []

    def moveTo(self, p):
        self.first = self.last = np.array(p, float)

    def lineTo(self, p):
        p = np.array(p, float)
        self.edges.append((*(self.last + self.at), *(p + self.at)))
        self.last = p

    def qCurveTo(self, c, p):
        a, c, p = self.last, np.array(c, float), np.array(p, float)
        for t in np.linspace(0, 1, 8)[1:]:
            self.lineTo((1 - t) ** 2 * a + 2 * t * (1 - t) * c + t * t * p)

    def curveTo(self, b, c, p):
        a, b, c, p = self.last, *(np.array(q, float) for q in (b, c, p))
        for t in np.linspace(0, 1, 10)[1:]:
            self.lineTo((1 - t) ** 3 * a + 3 * t * (1 - t) ** 2 * b + 3 * t * t * (1 - t) * c + t**3 * p)

    def closePath(self):
        if np.any(self.first != self.last):
            self.lineTo(self.first)

    endPath = closePath


def _fill(edges):
    """Horizontal strips (left, right, row) inside an outline, by the nonzero winding rule."""
    e = np.array(edges)
    step = EM / ROWS
    strips = []
    low, high = e[:, [1, 3]].min(), e[:, [1, 3]].max()
    for row in range(int(np.floor(low / step)), int(np.ceil(high / step))):
        y = (row + 0.5) * step
        hit = e[(e[:, 1] <= y) != (e[:, 3] <= y)]
        if not len(hit):
            continue
        x = hit[:, 0] + (y - hit[:, 1]) / (hit[:, 3] - hit[:, 1]) * (hit[:, 2] - hit[:, 0])
        order = np.argsort(x)
        wind = np.cumsum(np.where(hit[:, 3] > hit[:, 1], 1, -1)[order])
        x = x[order]
        begin = None
        for j, w in enumerate(wind):
            if w and begin is None:
                begin = x[j]
            elif not w and begin is not None:
                strips.append((begin, x[j], row))
                begin = None
    return strips


@lru_cache(256)
def shape(text, font=None):
    """Return (strips, width, height). Strips are left, right, row centre and letter number, in ems, centred on the ink."""
    if not text.strip():
        raise ValueError("Lettering needs some text")
    x = 0.0
    rows = []
    for start, part, path in _pieces(text, font):
        hb, face = _face(path)
        buf = hb.Buffer()
        buf.add_str(part)
        buf.guess_segment_properties()
        hb.shape(face, buf)
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            if info.codepoint == 0:
                raise ValueError(f"{path.name} has no letter for {part[info.cluster]!r} (U+{ord(part[info.cluster]):04X})")
            pen = _Pen(x + pos.x_offset, pos.y_offset)
            face.draw_glyph_with_pen(info.codepoint, pen)
            if pen.edges:
                rows += [(a, b, r, start + info.cluster) for a, b, r in _fill(pen.edges)]
            x += pos.x_advance
    if not rows:
        raise ValueError(f"Nothing to draw in {text!r}")
    a = np.array(rows, float)
    a[:, :2] /= EM
    a[:, 2] = (a[:, 2] + 0.5) / ROWS
    a[:, 3] = np.unique(a[:, 3], return_inverse=True)[1]  # whole syllables, in reading order
    left, right = a[:, 0].min(), a[:, 1].max()
    low, high = a[:, 2].min(), a[:, 2].max()
    a[:, :2] -= (left + right) / 2
    a[:, 2] -= (low + high) / 2
    a.setflags(write=False)
    return a, right - left, high - low + 1 / ROWS


@lru_cache(256)
def _grown(text, font, shown, edge):
    """The same letters, thicker all round, for an outline."""
    a, width, height = shape(text, font)
    a = a[a[:, 3] < shown]
    pad = int(np.ceil(edge * ROWS)) + 2
    x0, y0 = -width / 2 - pad / ROWS, -height / 2 - pad / ROWS
    mask = np.zeros((int(height * ROWS) + 2 * pad + 1, int(width * ROWS) + 2 * pad + 1), np.uint8)
    for left, right, y, _ in a:
        row = int((y - y0) * ROWS)
        mask[row, int(round((left - x0) * ROWS)) : int(round((right - x0) * ROWS)) + 1] = 1
    r = max(1, round(edge * ROWS))
    mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    out = []
    for i, line in enumerate(mask):
        d = np.diff(np.r_[0, line.astype(int), 0])
        out += [(x0 + p / ROWS, x0 + q / ROWS, y0 + (i + 0.5) / ROWS) for p, q in zip(np.where(d == 1)[0], np.where(d == -1)[0])]
    return np.array(out).reshape(-1, 3)


def _strips(m, a, o, size, k, R, depth):
    if not len(a):
        return
    half = 0.52 / ROWS  # a hair of overlap hides the seams
    p = np.zeros((len(a), 4, 3))
    p[:, 0::2, 0] = a[:, :1]
    p[:, 1::2, 0] = a[:, 1:2]
    p[:, :2, 1] = a[:, 2:3] + half
    p[:, 2:, 1] = a[:, 2:3] - half
    local = p.reshape(-1, 3) * size + [0, 0, depth]
    v = np.zeros((len(local), 11), "f4")
    v[:, :3] = local @ R.T + o
    v[:, 3:6] = R[:, 2]
    v[:, 6:9] = local
    v[:, 9] = k
    m.v.append(v)
    m.i.append((np.arange(len(a))[:, None] * 4 + [0, 2, 1, 1, 2, 3]).ravel().astype("i4") + m.count)
    m.count += len(v)


def lettering(m, text, o, size, k=31, R=eye3, show=1.0, fit=None, left=False, outline=0.0, outline_k=35, font=None):
    """Draw text facing local +Z and return its (width, height) in world units.

    o: centre of the ink, or its left edge with left=True. size: the font size in world units.
    fit: shrink to at most this width. show: 0 to 1 types whole letters or Burmese syllables.
    outline: edge thickness as a share of size, around 0.08 for a sticker look.
    """
    a, width, height = shape(text, str(font) if font else None)
    if fit and width * size > fit:
        size = fit / width
    total = int(a[:, 3].max())
    shown = int(round(sat(show) * (total + 1)))
    if shown:
        at = np.asarray(o, float) + (R @ np.array([width * size / 2, 0, 0]) if left else 0)
        if outline > 0:
            _strips(m, _grown(text, str(font) if font else None, shown, outline), at, size, outline_k, R, -0.02 * size)
        _strips(m, a[a[:, 3] < shown], at, size, k, R, 0.0)
    return width * size, height * size
