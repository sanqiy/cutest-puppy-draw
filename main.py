#!/usr/bin/env python3
"""Draw the Cutest Puppy — a program that draws one cute puppy, entirely
with code, and writes it as a 1024x1024 PNG to /output/entry.png.

Pure Python standard library only (no Pillow, no network, no image files):
shapes are rasterised into an RGB buffer by hand and the PNG is encoded
with zlib. Output path may be overridden with the MAKEFUN_OUTPUT env var
(for local testing).
"""

import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024
MAX_BYTES = 1_048_576
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

# ---------------------------------------------------------------- palette
CREAM = (255, 243, 214)   # puppy face
CREAM_DARK = (238, 205, 154)  # face outline / shading
BROWN = (169, 116, 79)    # floppy ears
BROWN_DARK = (139, 90, 58)  # ear outline / inner ear
BROWN_LIGHT = (198, 148, 106)  # inner ear
TAN_PATCH = (214, 164, 110)  # eye patch
EYE = (58, 38, 28)        # big eyes
NOSE = (43, 30, 24)       # nose
TONGUE = (255, 150, 172)  # tongue
TONGUE_DARK = (240, 120, 145)
BLUSH = (255, 150, 170)
WHITE = (255, 255, 255)
INK = (90, 60, 40)        # whiskers / mouth lines
GOLD = (244, 196, 90)     # stars
PINK_FLOWER = (255, 183, 197)
SHADOW = (214, 164, 130)


class Canvas:
    """An RGB buffer with small shape-drawing helpers."""

    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.buf = bytearray(w * h * 3)

    # -- low level -----------------------------------------------------
    def _idx(self, x, y):
        return (y * self.w + x) * 3

    def set_px(self, x, y, color, alpha=255):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = self._idx(x, y)
            if alpha >= 255:
                self.buf[i], self.buf[i + 1], self.buf[i + 2] = color
            else:
                a = alpha
                self.buf[i] = (color[0] * a + self.buf[i] * (255 - a)) // 255
                self.buf[i + 1] = (color[1] * a + self.buf[i + 1] * (255 - a)) // 255
                self.buf[i + 2] = (color[2] * a + self.buf[i + 2] * (255 - a)) // 255

    def _hspan(self, y, x0, x1, color, alpha=255):
        """Fill one horizontal run, clipped."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        i = self._idx(x0, y)
        n = x1 - x0 + 1
        if alpha >= 255:
            row = bytes(color) * n
            self.buf[i:i + n * 3] = row
        else:
            a = alpha
            for x in range(x0, x1 + 1):
                j = self._idx(x, y)
                self.buf[j] = (color[0] * a + self.buf[j] * (255 - a)) // 255
                self.buf[j + 1] = (color[1] * a + self.buf[j + 1] * (255 - a)) // 255
                self.buf[j + 2] = (color[2] * a + self.buf[j + 2] * (255 - a)) // 255

    # -- shapes --------------------------------------------------------
    def fill_ellipse(self, cx, cy, rx, ry, color, alpha=255):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            dy = (y - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self._hspan(y, int(math.ceil(cx - dx)), int(math.floor(cx + dx)),
                        color, alpha)

    def fill_circle(self, cx, cy, r, color, alpha=255):
        self.fill_ellipse(cx, cy, r, r, color, alpha)

    def fill_rotated_ellipse(self, cx, cy, rx, ry, angle_deg, color, alpha=255):
        """Fill an ellipse rotated by angle_deg (clockwise, degrees)."""
        th = math.radians(angle_deg)
        c, s = math.cos(th), math.sin(th)
        ext = int(max(rx, ry)) + 2
        for y in range(int(cy - ext), int(cy + ext) + 1):
            for x in range(int(cx - ext), int(cx + ext) + 1):
                dx, dy = x - cx, y - cy
                # rotate point back by -angle
                px = dx * c + dy * s
                py = -dx * s + dy * c
                if (px / rx) ** 2 + (py / ry) ** 2 <= 1.0:
                    self.set_px(x, y, color, alpha)

    def fill_polygon(self, points, color, alpha=255):
        """Scanline polygon fill (points = list of (x, y))."""
        if len(points) < 3:
            return
        ys = [p[1] for p in points]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(points)
        for y in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x0, y0p = points[i]
                x1, y1p = points[(i + 1) % n]
                if y0p == y1p:
                    continue
                if (y0p <= y < y1p) or (y1p <= y < y0p):
                    xs.append(x0 + (y - y0p) * (x1 - x0) / (y1p - y0p))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self._hspan(y, int(math.ceil(xs[k])), int(math.floor(xs[k + 1])),
                            color, alpha)

    def rounded_polygon(self, points, radius, color, alpha=255):
        """Polygon with a circle of `radius` at each vertex (soft corners)."""
        self.fill_polygon(points, color, alpha)
        for (x, y) in points:
            self.fill_circle(x, y, radius, color, alpha)

    def disc_line(self, x0, y0, x1, y1, width, color, alpha=255):
        """Thick line drawn as a chain of discs."""
        length = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(length / max(1, width // 3)))
        r = width / 2.0
        for i in range(steps + 1):
            t = i / steps
            self.fill_circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                             r, color, alpha)

    def quad_bezier(self, p0, p1, p2, width, color, alpha=255, steps=40):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            pts.append((x, y))
        for a, b in zip(pts, pts[1:]):
            self.disc_line(a[0], a[1], b[0], b[1], width, color, alpha)

    def fill_rounded_rect(self, x0, y0, x1, y1, r, color, alpha=255):
        self.fill_polygon(
            [(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r),
             (x1 - r, y1), (x0 + r, y1), (x0, y1 - r), (x0, y0 + r)],
            color, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x1 - r, y1 - r), (x0 + r, y1 - r)):
            self.fill_circle(cx, cy, r, color, alpha)

    # -- decorations ---------------------------------------------------
    def star4(self, cx, cy, r, color, alpha=255):
        """Four-point sparkle star."""
        pts = []
        for k in range(8):
            ang = math.pi / 2 + k * math.pi / 4
            rr = r if k % 2 == 0 else r * 0.28
            pts.append((cx + rr * math.cos(ang), cy - rr * math.sin(ang)))
        self.fill_polygon(pts, color, alpha)

    def flower(self, cx, cy, r, petal, center, alpha=255):
        for k in range(5):
            ang = -math.pi / 2 + k * 2 * math.pi / 5
            self.fill_circle(cx + r * 0.72 * math.cos(ang),
                             cy + r * 0.72 * math.sin(ang),
                             r * 0.55, petal, alpha)
        self.fill_circle(cx, cy, r * 0.42, center, alpha)

    def heart(self, cx, cy, s, color, alpha=255):
        """Small heart from two circles and a triangle."""
        self.fill_circle(cx - 0.42 * s, cy - 0.25 * s, 0.5 * s, color, alpha)
        self.fill_circle(cx + 0.42 * s, cy - 0.25 * s, 0.5 * s, color, alpha)
        self.fill_polygon([(cx - 0.9 * s, cy - 0.1 * s),
                           (cx + 0.9 * s, cy - 0.1 * s),
                           (cx, cy + 0.95 * s)], color, alpha)

    def bow(self, cx, cy, s, color, dark, alpha=255):
        """A little bow: two loops, a knot and two ribbon tails."""
        # tails first (behind the loops)
        self.fill_polygon([(cx - 8 * s, cy + 14 * s), (cx + 10 * s, cy + 12 * s),
                           (cx + 26 * s, cy + 52 * s), (cx + 6 * s, cy + 46 * s)],
                          dark, alpha)
        self.fill_polygon([(cx + 8 * s, cy + 14 * s), (cx - 10 * s, cy + 12 * s),
                           (cx - 30 * s, cy + 48 * s), (cx - 8 * s, cy + 46 * s)],
                          dark, alpha)
        # loops
        self.rounded_polygon([(cx, cy), (cx - 78 * s, cy - 34 * s),
                              (cx - 78 * s, cy + 34 * s)], 16 * s, dark, alpha)
        self.rounded_polygon([(cx, cy), (cx + 78 * s, cy - 34 * s),
                              (cx + 78 * s, cy + 34 * s)], 16 * s, dark, alpha)
        self.rounded_polygon([(cx, cy), (cx - 66 * s, cy - 26 * s),
                              (cx - 66 * s, cy + 26 * s)], 13 * s, color, alpha)
        self.rounded_polygon([(cx, cy), (cx + 66 * s, cy - 26 * s),
                              (cx + 66 * s, cy + 26 * s)], 13 * s, color, alpha)
        # knot
        self.fill_circle(cx, cy, 20 * s, dark, alpha)
        self.fill_circle(cx, cy, 15 * s, color, alpha)
        self.fill_circle(cx - 5 * s, cy - 5 * s, 5 * s, WHITE, 220)

    def cloud(self, cx, cy, s, alpha=225):
        self.fill_ellipse(cx, cy, 95 * s, 34 * s, WHITE, alpha)
        self.fill_ellipse(cx - 58 * s, cy + 10 * s, 55 * s, 26 * s, WHITE, alpha)
        self.fill_ellipse(cx + 60 * s, cy + 10 * s, 58 * s, 27 * s, WHITE, alpha)
        self.fill_ellipse(cx - 8 * s, cy - 22 * s, 52 * s, 30 * s, WHITE, alpha)


def vertical_gradient(cv, top, bottom):
    for y in range(cv.h):
        t = y / (cv.h - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        cv._hspan(y, 0, cv.w - 1, color)


def draw_puppy(cv):
    # ---- background: soft yellow -> soft pink gradient ----------------
    vertical_gradient(cv, (255, 244, 205), (255, 221, 232))

    # ---- sky decorations ---------------------------------------------
    cv.cloud(180, 150, 1.0)
    cv.cloud(845, 105, 0.8)
    cv.cloud(880, 850, 0.9)
    cv.cloud(120, 830, 0.75)
    for (x, y, r) in [(300, 90, 22), (700, 70, 18), (940, 300, 20),
                      (80, 420, 17), (955, 560, 18), (210, 260, 14),
                      (620, 180, 13), (420, 120, 12)]:
        cv.star4(x, y, r, GOLD, 235)
    cv.flower(90, 640, 22, PINK_FLOWER, GOLD)
    cv.flower(940, 690, 20, WHITE, PINK_FLOWER)
    cv.flower(150, 950, 18, PINK_FLOWER, GOLD)

    # ---- soft ground shadow ------------------------------------------
    cv.fill_ellipse(512, 965, 330, 42, SHADOW, 90)

    # ---- floppy ears (behind the head) -------------------------------
    # left ear
    cv.fill_rotated_ellipse(238, 560, 105, 235, 18, BROWN_DARK)
    cv.fill_rotated_ellipse(238, 560, 92, 218, 18, BROWN)
    cv.fill_rotated_ellipse(245, 590, 55, 165, 18, BROWN_LIGHT, 200)
    # right ear
    cv.fill_rotated_ellipse(786, 560, 105, 235, -18, BROWN_DARK)
    cv.fill_rotated_ellipse(786, 560, 92, 218, -18, BROWN)
    cv.fill_rotated_ellipse(779, 590, 55, 165, -18, BROWN_LIGHT, 200)

    # ---- head ---------------------------------------------------------
    cv.fill_ellipse(512, 480, 305, 288, CREAM_DARK)   # outline
    cv.fill_ellipse(512, 478, 292, 275, CREAM)        # face

    # tan patch over the left eye (a spot of character)
    cv.fill_ellipse(398, 445, 118, 105, TAN_PATCH)

    # ---- muzzle: two soft cheek circles ------------------------------
    cv.fill_circle(462, 628, 78, (255, 250, 238))
    cv.fill_circle(562, 628, 78, (255, 250, 238))

    # ---- nose ---------------------------------------------------------
    cv.rounded_polygon([(468, 562), (556, 562), (512, 612)], 14, NOSE)
    cv.fill_circle(494, 574, 7, WHITE, 200)  # wet-nose shine

    # ---- mouth: a little "w" smile ------------------------------------
    cv.quad_bezier((512, 612), (478, 648), (448, 622), 7, INK)
    cv.quad_bezier((512, 612), (546, 648), (576, 622), 7, INK)

    # ---- tongue peeking out -------------------------------------------
    cv.fill_rounded_rect(470, 640, 554, 742, 40, TONGUE_DARK)
    cv.fill_rounded_rect(476, 640, 548, 736, 36, TONGUE)
    cv.disc_line(512, 668, 512, 726, 5, TONGUE_DARK)

    # ---- eyes: huge, round, with sparkles ----------------------------
    for (ex, ey) in ((398, 452), (626, 452)):
        cv.fill_circle(ex, ey, 62, EYE)
        cv.fill_circle(ex - 18, ey - 20, 20, WHITE)      # big highlight
        cv.fill_circle(ex + 20, ey + 16, 9, WHITE)       # small highlight
    # happy upper eyelid arcs
    cv.quad_bezier((340, 420), (398, 378), (456, 420), 8, CREAM_DARK)
    cv.quad_bezier((568, 420), (626, 378), (684, 420), 8, CREAM_DARK)

    # ---- blush ---------------------------------------------------------
    cv.fill_ellipse(322, 580, 46, 28, BLUSH, 150)
    cv.fill_ellipse(702, 580, 46, 28, BLUSH, 150)

    # ---- whiskers ------------------------------------------------------
    for side in (-1, 1):
        bx = 512 + side * 250
        for dy, tilt in ((-28, -14), (0, 0), (28, 14)):
            cv.disc_line(bx, 600 + dy, bx + side * 95, 600 + dy + tilt,
                         4, INK, 170)

    # ---- freckles on the muzzle ---------------------------------------
    for (fx, fy) in ((430, 660), (452, 676), (594, 660), (572, 676)):
        cv.fill_circle(fx, fy, 5, BROWN_DARK, 160)

    # ---- pink bow on the head + floating hearts -----------------------
    cv.bow(748, 252, 0.62, (255, 143, 171), (229, 107, 140))
    cv.heart(305, 330, 15, (255, 143, 171), 235)
    cv.heart(845, 420, 11, (255, 143, 171), 200)

    # ---- soft shine arc on the top of the head -------------------------
    cv.quad_bezier((330, 330), (420, 240), (540, 225), 10, WHITE, 70)

    # ---- little front paws peeking over the bottom edge ----------------
    for px in (392, 632):
        cv.fill_rounded_rect(px - 78, 920, px + 78, 1024, 46, CREAM_DARK)
        cv.fill_rounded_rect(px - 70, 914, px + 70, 1024, 42, CREAM)
        for dx in (-32, 0, 32):
            cv.disc_line(px + dx, 960, px + dx, 998, 5, CREAM_DARK, 200)


# ---------------------------------------------------------------- PNG
def _chunk(tag, data):
    out = struct.pack(">I", len(data)) + tag + data
    out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return out


def encode_png(cv):
    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = cv.w * 3
    for y in range(cv.h):
        raw.append(0)  # filter: None
        raw += cv.buf[y * stride:(y + 1) * stride]
    idat = zlib.compress(bytes(raw), 9)
    return PNG_MAGIC + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def self_check(png_bytes):
    """Gate: 1024x1024, <= 1 MiB, valid PNG magic + IHDR. Raises on failure."""
    if not png_bytes.startswith(PNG_MAGIC):
        raise ValueError("not a PNG (bad magic)")
    if len(png_bytes) > MAX_BYTES:
        raise ValueError(f"PNG too large: {len(png_bytes)} > {MAX_BYTES} bytes")
    w, h = struct.unpack(">II", png_bytes[16:24])
    if (w, h) != (W, H):
        raise ValueError(f"wrong size: {w}x{h}, expected {W}x{H}")
    if zlib.crc32(png_bytes[8:8 + 4 + 13]) is None:  # pragma: no cover
        raise ValueError("bad IHDR crc")


def main():
    out_path = os.environ.get("MAKEFUN_OUTPUT", "/output/entry.png")
    cv = Canvas(W, H)
    draw_puppy(cv)
    png = encode_png(cv)
    self_check(png)  # refuse to write anything invalid
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(png)
    print(f"wrote {out_path}: {W}x{H}, {len(png)} bytes")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - surface any failure loudly
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
