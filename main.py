#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

A pure-stdlib procedural illustration: a very innocent orange tabby sits
beside a tipped coffee mug, coffee paw-prints trailing straight to its
still-wet paw, halo slightly askew. Writes a 1024x1024 PNG to
/output/entry.png (falling back to ./entry.png where /output is absent).
"""
import math
import os
import struct
import zlib

SS = 2                      # supersampling factor, downsampled at the end
W = H = 1024 * SS


def C(hexcode):
    h = hexcode.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def _span(self, y, x0, x1, col):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0)); x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(col) * n

    def rect(self, x, y, w, h, col):
        x, y, w, h = x * SS, y * SS, w * SS, h * SS
        for yy in range(int(y), int(y + h)):
            self._span(yy, x, x + w - 1, col)

    def vgrad(self, y0, y1, top, bottom):
        for y in range(int(y0 * SS), int(y1 * SS)):
            t = (y / SS - y0) / max(1.0, (y1 - y0))
            col = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self._span(y, 0, W - 1, col)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        if rot == 0.0:
            for yy in range(int(cy - ry), int(cy + ry) + 1):
                t = (yy - cy) / ry
                if abs(t) > 1:
                    continue
                dx = rx * math.sqrt(1 - t * t)
                self._span(yy, cx - dx, cx + dx, col)
            return
        # rotated ellipse: solve the quadratic per scanline
        a, b = math.cos(rot), math.sin(rot)
        ext = math.sqrt((rx * a) ** 2 + (ry * b) ** 2)
        exty = math.sqrt((rx * b) ** 2 + (ry * a) ** 2)
        A = (a / rx) ** 2 + (b / ry) ** 2
        for yy in range(int(cy - exty), int(cy + exty) + 1):
            dy = yy - cy
            B = 2 * dy * a * b * (1 / rx ** 2 - 1 / ry ** 2)
            Cc = dy * dy * ((b / rx) ** 2 + (a / ry) ** 2) - 1
            disc = B * B - 4 * A * Cc
            if disc < 0:
                continue
            s = math.sqrt(disc)
            self._span(yy, cx + (-B - s) / (2 * A), cx + (-B + s) / (2 * A), col)

    def poly(self, pts, col):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, xs[i], xs[i + 1], col)

    def line(self, x1, y1, x2, y2, width, col):
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * SS / max(1.0, width * SS * 0.4)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                          width / 2, width / 2, col)

    def curve(self, pts, width, col):
        """Thick polyline through pts (already dense / hand-sampled)."""
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], width, col)

    def bezier(self, p0, p1, p2, p3, width, col, n=40):
        pts = []
        for i in range(n + 1):
            t = i / n; u = 1 - t
            pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                        u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
        self.curve(pts, width, col)

    def arc(self, cx, cy, rx, ry, a0, a1, width, col, rot=0.0, n=60):
        pts = []
        for i in range(n + 1):
            t = a0 + (a1 - a0) * i / n
            x, y = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + x * math.cos(rot) - y * math.sin(rot),
                        cy + x * math.sin(rot) + y * math.cos(rot)))
        self.curve(pts, width, col)

    def text(self, x, y, s, scale, col):
        font = {
            'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
            'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
            'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
            'M': ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
            'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
            '.': ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
            ' ': ["00000"] * 7,
        }
        cx = x
        for ch in s:
            glyph = font[ch]
            for r, row in enumerate(glyph):
                for c, bit in enumerate(row):
                    if bit == '1':
                        self.rect(cx + c * scale, y + r * scale, scale, scale, col)
            cx += 6 * scale


def paw_print(cv, x, y, s, rot, col):
    cv.ellipse(x, y, 13 * s, 10 * s, col, rot)
    for dx, dy in ((-15, -11), (-5, -16), (6, -16), (15, -10)):
        rx = dx * math.cos(rot) - dy * math.sin(rot)
        ry = dx * math.sin(rot) + dy * math.cos(rot)
        cv.ellipse(x + rx * s, y + ry * s, 5.5 * s, 7 * s, col, rot)


def draw():
    cv = Canvas()
    # ---- room: warm kitchen wall, window light, tiled splashback, counter
    cv.vgrad(0, 700, C('#f7e3c2'), C('#f2cf9e'))
    cv.rect(56, 64, 300, 360, C('#fff6de'))            # window glow
    cv.rect(56, 64, 300, 18, C('#c98d54'))
    cv.rect(56, 406, 300, 18, C('#c98d54'))
    cv.rect(56, 64, 18, 360, C('#c98d54'))
    cv.rect(338, 64, 18, 360, C('#c98d54'))
    cv.rect(197, 64, 14, 360, C('#dca76a'))
    cv.rect(56, 235, 300, 14, C('#dca76a'))
    cv.ellipse(140, 150, 46, 46, C('#ffd66e'))         # morning sun
    for ty in range(520, 700, 60):                     # splashback tiles
        cv.rect(0, ty, 1024, 5, C('#e4b57e'))
    for tx in range(0, 1024, 128):
        cv.rect(tx, 520, 5, 180, C('#e4b57e'))
    cv.vgrad(700, 1024, C('#b5793f'), C('#8a5527'))    # wooden counter
    for i, gy in enumerate(range(742, 1024, 46)):      # wood grain
        cv.rect(0, gy, 1024, 4, C('#9c6530') if i % 2 else C('#a86e36'))
    cv.rect(0, 696, 1024, 10, C('#d99a58'))

    # ---- the spill: glossy coffee pool pouring toward the viewer
    coffee, coffee_hi = C('#4a2410'), C('#7a4520')
    cv.ellipse(790, 872, 238, 96, C('#6e4423'))        # soft shadow under pool
    cv.poly([(700, 790), (860, 760), (985, 820), (960, 915), (800, 968),
             (620, 940), (560, 875), (625, 815)], coffee)
    cv.ellipse(775, 862, 205, 82, coffee)
    cv.ellipse(700, 838, 92, 30, coffee_hi)
    cv.ellipse(872, 905, 64, 18, coffee_hi)
    for x, y, r in ((548, 902, 13), (1002, 782, 10), (612, 968, 9), (946, 962, 12)):
        cv.ellipse(x, y, r, r * 0.62, coffee)
    # ---- evidence: coffee paw-prints across the counter, spill -> cat paw
    for x, y, s, r in ((684, 986, 1.15, -1.2), (602, 990, 1.05, -0.7),
                       (524, 988, 0.95, -1.3)):
        paw_print(cv, x, y, s, r, C('#5a3014'))

    # ---- the cat: large, calm, seated, facing us, eyes anywhere but the mug
    fur, fur_dark, cream = C('#f2993f'), C('#d97a26'), C('#fff1dc')
    cv.ellipse(392, 892, 258, 58, C('#7c4c20'))        # contact shadow
    # haunches and body
    cv.ellipse(252, 790, 118, 150, fur)
    cv.ellipse(528, 790, 118, 150, fur)
    cv.ellipse(390, 700, 196, 238, fur)
    cv.ellipse(390, 742, 118, 178, cream)              # chest bib
    for x, y, r in ((238, 700, 0.5), (224, 786, 0.2), (546, 700, -0.5), (560, 786, -0.2)):
        cv.ellipse(x, y, 15, 44, fur_dark, r)          # flank stripes
    # front legs, paws placed with exaggerated neatness
    for lx in (330, 450):
        cv.rect(lx - 34, 742, 68, 168, fur)
        cv.ellipse(lx, 916, 52, 30, fur)
        cv.ellipse(lx, 924, 48, 22, cream)
        for tx in (-18, 0, 18):
            cv.line(lx + tx, 908, lx + tx, 930, 5, fur_dark)
    # the right paw is dipped in coffee. Pure coincidence, obviously.
    cv.ellipse(468, 928, 34, 17, coffee)
    cv.ellipse(492, 944, 10, 7, coffee)
    cv.line(478, 934, 482, 958, 7, coffee)
    # tail curled neatly round the front, tip pointing at the spill
    tail = [(596, 852), (622, 906), (556, 944), (432, 956), (316, 946), (238, 918)]
    cv.curve([(x, y + 5) for x, y in tail], 50, fur_dark)   # outline shadow
    cv.curve(tail, 44, fur)
    for x, y in ((606, 892), (548, 932), (452, 950), (356, 948)):
        cv.line(x, y - 18, x + 8, y + 18, 12, fur_dark)
    cv.ellipse(246, 920, 22, 18, cream)                # tail tip

    # head
    cv.poly([(238, 398), (262, 236), (368, 332)], fur)         # ears
    cv.poly([(542, 398), (518, 236), (412, 332)], fur)
    cv.poly([(272, 366), (284, 282), (338, 336)], C('#f6a8a0'))
    cv.poly([(508, 366), (496, 282), (442, 336)], C('#f6a8a0'))
    cv.ellipse(390, 452, 188, 158, fur)
    cv.ellipse(390, 520, 128, 92, cream)                       # muzzle field
    for dx in (-52, 0, 52):                                    # forehead stripes
        cv.line(390 + dx, 312, 390 + dx * 0.8, 366, 15, fur_dark)
    # raised brows: the universal sign of a cat with nothing to hide
    cv.arc(316, 404, 52, 30, math.pi * 1.12, math.pi * 1.88, 10, fur_dark)
    cv.arc(464, 404, 52, 30, math.pi * 1.12, math.pi * 1.88, 10, fur_dark)
    # huge innocent eyes, pupils slid firmly AWAY from the mug (to the left)
    for ex in (316, 464):
        cv.ellipse(ex, 452, 50, 58, C('#ffffff'))
        cv.ellipse(ex - 17, 440, 30, 38, C('#3f9e63'))
        cv.ellipse(ex - 19, 438, 15, 27, C('#1c1c22'))
        cv.ellipse(ex - 28, 422, 10, 13, C('#ffffff'))
        cv.ellipse(ex - 6, 456, 5, 7, C('#ffffff'))
        cv.arc(ex, 448, 52, 60, math.pi * 1.05, math.pi * 1.95, 8, fur_dark)  # upper lid line
    cv.ellipse(390, 518, 17, 12, C('#e56b7a'))                 # nose
    cv.arc(372, 532, 19, 15, math.pi * 0.1, math.pi * 0.95, 6, C('#8a4a2b'))   # tiny w mouth
    cv.arc(408, 532, 19, 15, math.pi * 0.05, math.pi * 0.9, 6, C('#8a4a2b'))
    cv.ellipse(272, 522, 30, 17, C('#f7b267'))                 # blush
    cv.ellipse(508, 522, 30, 17, C('#f7b267'))
    for sgn in (-1, 1):                                        # whiskers
        for dy, lift in ((-14, -16), (2, 0), (18, 18)):
            cv.line(390 + sgn * 66, 514 + dy, 390 + sgn * 196, 506 + dy + lift, 5, C('#fff8ec'))
    # a halo, worn at a slightly guilty angle
    cv.arc(390, 238, 104, 30, 0, math.tau, 15, C('#e8a91c'), rot=-0.16)
    cv.arc(390, 238, 104, 30, 0, math.tau, 7, C('#ffd94d'), rot=-0.16)
    # one nervous sweat drop, betraying the whole performance
    cv.poly([(596, 330), (578, 376), (614, 376)], C('#7ec8e8'))
    cv.ellipse(596, 378, 19, 17, C('#7ec8e8'))
    cv.ellipse(588, 372, 6, 9, C('#d8f2fd'))

    # ---- the mug: on its side, mouth toward the spill, handle up
    cv.ellipse(796, 848, 168, 40, C('#7c4c20'))                # shadow
    cv.arc(884, 720, 62, 74, -math.pi * 0.55, math.pi * 0.62, 30, C('#c93b2e'))  # handle
    cv.poly([(668, 688), (858, 656), (892, 812), (700, 846)], C('#e04a38'))     # body
    cv.poly([(700, 846), (892, 812), (884, 838), (706, 870)], C('#b93324'))     # shaded underside
    cv.ellipse(874, 734, 34, 80, C('#f6e7d4'), rot=-0.16)      # rim
    cv.ellipse(874, 734, 24, 66, coffee, rot=-0.16)            # coffee still inside
    cv.ellipse(688, 768, 20, 78, C('#c93b2e'), rot=-0.16)      # base end
    cv.poly([(706, 696), (742, 690), (758, 820), (722, 826)], C('#f0705c'))    # gloss stripe
    cv.text(732, 708, "NOT", 5, C('#fff3da'))                   # the mug's own testimony
    cv.text(748, 756, "ME.", 5, C('#fff3da'))
    # one last drip escaping the rim into the pool
    cv.line(862, 806, 852, 848, 10, coffee)
    cv.ellipse(850, 860, 13, 9, coffee)
    # steam still rising off the fresh spill, in front of the tiles
    for sx in (622, 648):
        cv.bezier((sx, 800), (sx - 24, 738), (sx + 28, 706), (sx - 4, 640), 11, C('#fff3da'))
        cv.bezier((sx, 800), (sx - 24, 738), (sx + 28, 706), (sx - 4, 640), 5, C('#ffffff'))
    return cv


def encode_png(cv):
    # box-downsample SS x SS -> 1024x1024, then zlib-compress scanlines
    out = bytearray()
    src, stride = cv.px, W * 3
    for y in range(1024):
        out.append(0)
        rows = [src[(y * SS + dy) * stride:(y * SS + dy + 1) * stride] for dy in range(SS)]
        for x in range(1024):
            for ch in range(3):
                total = 0
                for dy in range(SS):
                    base = (x * SS) * 3 + ch
                    for dx in range(SS):
                        total += rows[dy][base + dx * 3]
                out.append(total // (SS * SS))
    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data
                + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff))
    ihdr = struct.pack('>IIBBBBB', 1024, 1024, 8, 2, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr)
            + chunk(b'IDAT', zlib.compress(bytes(out), 9)) + chunk(b'IEND', b''))


def main():
    png = encode_png(draw())
    try:
        os.makedirs('/output', exist_ok=True)
        path = '/output/entry.png'
        with open(path, 'wb') as f:
            f.write(png)
    except OSError:
        with open('entry.png', 'wb') as f:
            f.write(png)


if __name__ == '__main__':
    main()
