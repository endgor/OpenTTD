# This file is part of OpenTTD. Licensed under the GNU General Public License version 2.
"""Writes 32bpp sprites into a GRF (container version 2) that OpenTTD can load."""
import ctypes
import os
import struct
import subprocess
import tempfile

import numpy as np

_lib = None


def _compress(data):
    global _lib
    if _lib is None:
        here = os.path.dirname(os.path.abspath(__file__))
        so = os.path.join(tempfile.gettempdir(), f"reborn_lz77_{os.getuid()}.so")
        src = os.path.join(here, "lz77.c")
        if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
            subprocess.check_call(["gcc", "-O2", "-shared", "-fPIC", "-o", so, src])
        _lib = ctypes.CDLL(so)
    out = ctypes.create_string_buffer(len(data) + len(data) // 64 + 64)
    n = _lib.grf_compress(data, len(data), out)
    return out.raw[:n]


def crop(img, xofs, yofs):
    """Cut away fully transparent borders and adjust the offsets to match."""
    alpha = img[:, :, 3]
    rows = np.flatnonzero(alpha.any(axis=1))
    cols = np.flatnonzero(alpha.any(axis=0))
    if len(rows) == 0:
        return np.zeros((1, 1, img.shape[2]), np.uint8), 0, 0
    y0, y1, x0, x1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    return img[y0:y1, x0:x1], xofs + int(x0), yofs + int(y0)


class GrfWriter:
    """Collects sprites in order; the position in the file is the sprite's index."""

    def __init__(self):
        self.sprites = []

    def add(self, img, xofs, yofs, zoom=1):
        """
        Add a sprite, and return its index.
        img: height x width x 4 (RGBA) or x 5 (RGBA plus company colour mask), 8 bits per channel.
        zoom: 1 for four times normal size, 0 for normal size.
        """
        img, xofs, yofs = crop(img, xofs, yofs)
        img = img.copy()
        img[img[:, :, 3] == 0] = 0
        kind = 0x03
        if img.shape[2] == 5:
            if img[:, :, 4].any():
                kind = 0x07
            else:
                img = img[:, :, :4]
        h, w = img.shape[:2]
        body = struct.pack("<BBHHhh", kind, zoom, h, w, xofs, yofs) + _compress(img.tobytes())
        self.sprites.append(body)
        return len(self.sprites) - 1

    def write(self, filename):
        n = len(self.sprites)
        data = bytearray()
        # The loader treats every entry as a sprite, so there is no leading counter entry.
        for i in range(n):
            data += struct.pack("<IBI", 4, 0xFD, i + 1)
        data += struct.pack("<I", 0)
        with open(filename, "wb") as f:
            f.write(b"\x00\x00GRF\x82\x0d\x0a\x1a\x0a")
            f.write(struct.pack("<I", len(data) + 1))
            f.write(b"\x00")
            f.write(data)
            for i, body in enumerate(self.sprites):
                f.write(struct.pack("<II", i + 1, len(body)))
                f.write(body)
            f.write(struct.pack("<I", 0))
