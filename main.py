#!/usr/bin/env python3
"""Caught Red-Handed: The Guilty Cat.

Pure-stdlib procedural illustration: a hand-rolled raster canvas (ellipses,
polygons, thick strokes, a tiny stroke-letter font) rendered at 2x and
box-downsampled to 1024x1024, encoded with a hand-written PNG writer.
No Pillow, no system fonts -- runs in a bare python3.13 sandbox.
"""
import math
import os
import struct
import zlib

SS = 2                 # supersampling factor
W = H = 1024
CW = W * SS            # canvas width/height in device pixels

# palette (r, g, b)
INK = (58, 36, 24)          # warm dark-brown outline
WALL_TOP = (253, 238, 205)
WALL_BOT = (247, 214, 166)
FLOOR = (176, 116, 72)
FLOOR_DARK = (150, 94, 56)
RUG = (196, 84, 74)
RUG_RING = (232, 178, 128)
CAT = (244, 145, 52)        # orange tabby
CAT_DARK = (205, 102, 30)   # stripes
CAT_LIGHT = (255, 190, 110)
CREAM = (255, 240, 214)     # muzzle / belly / paws
PINK = (244, 130, 140)
COFFEE = (92, 52, 28)
COFFEE_LIGHT = (140, 88, 48)
MUG = (46, 128, 150)        # teal mug pops against the orange cat
MUG_DARK = (32, 98, 118)
WHITE = (255, 252, 245)
EYE_WHITE = (255, 255, 255)


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CW * 3)

    # -- low level -----------------------------------------------------
    def _span(self, y, x0, x1, color):
        if y < 0 or y >= CW:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        i = (y * CW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(color) * n

    def fill_all(self, color):
        self.px[:] = bytes(color) * (CW * CW)

    def vgradient(self, y0, y1, top, bot):
        y0i, y1i = int(y0 * SS), int(y1 * SS)
        for y in range(max(0, y0i), min(CW, y1i)):
            t = (y - y0i) / max(1, (y1i - y0i))
            c = tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
            self._span(y, 0, CW - 1, c)

    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self._span(y, int(x0 * SS), int(x1 * SS) - 1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry)
        for y in range(y0, y1 + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(y, int(cx - dx), int(cx + dx), color)

    def polygon(self, pts, color):
        """Scanline even-odd fill. pts in image coords."""
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    nodes.append(x1 + (yc - yy1) / (yy2 - yy1) * (x2 - x1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, int(nodes[i]), int(nodes[i + 1]), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def line(self, x1, y1, x2, y2, width, color):
        """Thick round-capped segment, stamped circles along its length."""
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist * SS / max(1.0, width * SS * 0.35)))
        r = width / 2
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color)

    def polyline(self, pts, width, color, close=False):
        seq = list(pts) + ([pts[0]] if close else [])
        for a, b in zip(seq, seq[1:]):
            self.line(a[0], a[1], b[0], b[1], width, color)

    def curve(self, pts, width, color):
        """Catmull-Rom spline through pts, drawn as a thick polyline."""
        p = [pts[0]] + list(pts) + [pts[-1]]
        out = []
        for i in range(1, len(p) - 2):
            p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
            for j in range(16):
                t = j / 16
                t2, t3 = t * t, t * t * t
                out.append(tuple(
                    0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t
                           + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                           + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                    for k in (0, 1)))
        out.append(pts[-1])
        self.polyline(out, width, color)

    def ellipse_outline(self, cx, cy, rx, ry, width, color,
                        a0=0.0, a1=2 * math.pi):
        pts = []
        steps = 72
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color)

    def blob(self, cx, cy, rx, ry, wobble, seed, color):
        """Organic puddle shape: ellipse with sinusoidal radius wobble."""
        pts = []
        for i in range(90):
            a = 2 * math.pi * i / 90
            w = 1 + wobble * math.sin(3 * a + seed) \
                + wobble * 0.6 * math.sin(5 * a + seed * 2.7)
            pts.append((cx + rx * w * math.cos(a), cy + ry * w * math.sin(a)))
        self.polygon(pts, color)
        return pts

    def rounded_rect(self, x0, y0, x1, y1, r, color):
        self.rect(x0 + r, y0, x1 - r, y1, color)
        self.rect(x0, y0 + r, x1, y1 - r, color)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, color)


# ----------------------------------------------------------------------
# tiny stroke-letter font (unit box, y down). Only the glyphs we need.
GLYPHS = {
    'I': [[(0.2, 0), (0.8, 0)], [(0.5, 0), (0.5, 1)], [(0.2, 1), (0.8, 1)]],
    'T': [[(0.05, 0), (0.95, 0)], [(0.5, 0), (0.5, 1)]],
    'W': [[(0, 0), (0.22, 1), (0.5, 0.35), (0.78, 1), (1, 0)]],
    'A': [[(0, 1), (0.5, 0), (1, 1)], [(0.24, 0.66), (0.76, 0.66)]],
    'S': [[(0.85, 0.18), (0.55, 0.0), (0.25, 0.08), (0.12, 0.32),
           (0.35, 0.5), (0.68, 0.58), (0.88, 0.75), (0.72, 0.97),
           (0.38, 1.0), (0.12, 0.85)]],
    'L': [[(0.18, 0), (0.18, 1), (0.92, 1)]],
    'K': [[(0.18, 0), (0.18, 1)], [(0.92, 0), (0.22, 0.52), (0.95, 1)]],
    'E': [[(0.88, 0), (0.15, 0), (0.15, 1), (0.9, 1)],
          [(0.15, 0.5), (0.72, 0.5)]],
    'H': [[(0.15, 0), (0.15, 1)], [(0.85, 0), (0.85, 1)],
          [(0.15, 0.5), (0.85, 0.5)]],
    'N': [[(0.12, 1), (0.12, 0), (0.88, 1), (0.88, 0)]],
    'G': [[(0.9, 0.25), (0.62, 0.02), (0.3, 0.06), (0.08, 0.35),
           (0.08, 0.68), (0.32, 0.96), (0.68, 0.98), (0.92, 0.8),
           (0.92, 0.55), (0.58, 0.55)]],
    'O': 'ellipse',
    'R': [[(0.15, 1), (0.15, 0), (0.62, 0), (0.88, 0.16), (0.85, 0.42),
           (0.6, 0.54), (0.15, 0.54)], [(0.52, 0.54), (0.92, 1)]],
    '.': 'dot',
    ' ': [],
}


def draw_text(cv, text, cx, y_top, size, color, width=None):
    """Centered stroke text. size = cap height in image px."""
    adv = size * 0.80
    total = adv * len(text) - size * 0.18
    x = cx - total / 2
    w = width or max(3.0, size * 0.16)
    for ch in text:
        g = GLYPHS.get(ch, [])
        if g == 'ellipse':
            cv.ellipse_outline(x + size * 0.31, y_top + size * 0.5,
                               size * 0.31, size * 0.5, w, color)
        elif g == 'dot':
            cv.circle(x + size * 0.31, y_top + size * 0.92, w * 0.75, color)
        else:
            for stroke in g:
                pts = [(x + px * size * 0.62, y_top + py * size)
                       for px, py in stroke]
                cv.polyline(pts, w, color)
        x += adv
    return total


def paw_print(cv, cx, cy, s, angle, color):
    """Coffee paw print: one pad + four toes, rotated by angle (radians)."""
    ca, sa = math.cos(angle), math.sin(angle)

    def rot(dx, dy):
        return cx + dx * ca - dy * sa, cy + dx * sa + dy * ca

    px, py = rot(0, s * 0.35)
    cv.ellipse(px, py, s * 0.62, s * 0.5, color)
    for dx, dy in ((-0.85, -0.45), (-0.3, -0.78), (0.3, -0.78), (0.85, -0.45)):
        tx, ty = rot(dx * s, dy * s)
        cv.ellipse(tx, ty, s * 0.30, s * 0.38, color)


def draw_scene(cv):
    # ---- room ---------------------------------------------------------
    cv.vgradient(0, 712, WALL_TOP, WALL_BOT)
    cv.rect(0, 712, W, H, FLOOR)
    for i, y in enumerate(range(748, H, 56)):       # floor plank seams
        cv.rect(0, y, W, y + 4, FLOOR_DARK)
    for x in (140, 420, 700, 940):                  # staggered joints
        cv.rect(x, 712, x + 4, 804, FLOOR_DARK)
        cv.rect(x - 90, 860, x - 86, 972, FLOOR_DARK)
    cv.rect(0, 690, W, 716, (255, 246, 226))        # skirting board
    cv.rect(0, 712, W, 718, FLOOR_DARK)

    # window, top-left, with a shaft of light
    cv.polygon([(96, 420), (330, 420), (560, 712), (240, 712)],
               (255, 240, 196))
    cv.rounded_rect(64, 60, 324, 434, 16, INK)
    cv.rounded_rect(70, 66, 318, 428, 14, WHITE)
    cv.rounded_rect(86, 82, 302, 412, 8, (186, 224, 238))
    cv.ellipse(140, 150, 34, 34, (255, 214, 92))
    cv.ellipse(238, 150, 52, 24, WHITE)
    cv.ellipse(150, 300, 58, 26, WHITE)
    cv.rect(186, 82, 202, 412, WHITE)
    cv.rect(86, 238, 302, 254, WHITE)

    # rug under the crime scene
    cv.ellipse(512, 884, 478, 118, RUG_RING)
    cv.ellipse(512, 884, 448, 104, RUG)
    cv.ellipse(512, 884, 380, 82, (210, 102, 88))

    # ---- coffee puddle (under everything else) ------------------------
    cv.blob(806, 866, 196, 62, 0.16, 1.3, COFFEE)
    cv.blob(640, 906, 120, 40, 0.20, 4.1, COFFEE)
    cv.blob(792, 852, 120, 34, 0.14, 2.2, COFFEE_LIGHT)
    cv.ellipse(726, 842, 44, 12, (196, 140, 92))    # glossy highlight
    for (x, y, r) in ((612, 838, 12), (566, 872, 9), (972, 806, 11),
                      (934, 928, 13), (700, 952, 10), (520, 918, 8)):
        cv.ellipse(x, y, r, r * 0.55, COFFEE)       # stray splats
    # (paw-print trail is stamped later, on top of the rug, in front
    #  of the cat -- see below, after the head is drawn)

    # ---- tail, wrapped tight around the front -------------------------
    cv.curve([(232, 800), (196, 878), (300, 934), (470, 936), (580, 892)],
             58, INK)
    cv.curve([(232, 800), (196, 878), (300, 934), (470, 936), (580, 892)],
             44, CAT)
    for (x, y) in ((238, 892), (330, 922), (436, 926), (528, 906)):
        cv.line(x - 6, y - 20, x + 8, y + 18, 15, CAT_DARK)
    cv.circle(584, 890, 24, CREAM)                  # tail tip

    # ---- body: sitting pear -------------------------------------------
    body = [(392, 512), (300, 560), (238, 680), (222, 820), (262, 900),
            (360, 926), (500, 926), (586, 884), (600, 760), (566, 620),
            (492, 536)]
    cv.polygon(body, INK)
    inner = [(392, 524), (308, 570), (250, 684), (236, 814), (272, 888),
             (362, 912), (496, 912), (574, 876), (586, 758), (554, 626),
             (486, 548)]
    cv.polygon(inner, CAT)
    cv.ellipse(412, 756, 118, 158, CREAM)           # belly
    for (x, y, a) in ((286, 640, 0.5), (272, 716, 0.4), (548, 648, -0.5),
                      (562, 724, -0.4)):            # flank stripes
        cv.line(x - 34 * math.cos(a), y - 34 * math.sin(a),
                x + 34 * math.cos(a), y + 34 * math.sin(a), 17, CAT_DARK)

    # hind paws splayed at the base
    for cx in (300, 528):
        cv.ellipse(cx, 906, 66, 34, INK)
        cv.ellipse(cx, 902, 58, 28, CREAM)
        for dx in (-24, 0, 24):
            cv.line(cx + dx, 884, cx + dx, 902, 6, INK)

    # front leg planted on the floor (the "innocent" one); the top cap
    # is patched over with belly cream so the leg emerges from the belly
    cv.curve([(400, 688), (394, 800), (396, 884)], 66, INK)
    cv.curve([(400, 688), (394, 800), (396, 884)], 50, CAT)
    cv.ellipse(400, 670, 40, 32, CREAM)
    cv.ellipse(398, 900, 44, 26, INK)
    cv.ellipse(398, 897, 38, 21, CREAM)
    for dx in (-16, 2, 20):
        cv.line(398 + dx, 884, 398 + dx, 898, 5, INK)

    # raised arm, frozen mid-swat toward the mug, coffee on the paw
    cv.curve([(520, 640), (596, 600), (652, 540)], 62, INK)
    cv.curve([(520, 640), (596, 600), (652, 540)], 46, CAT)
    cv.line(566, 596, 592, 634, 14, CAT_DARK)       # arm stripe
    cv.ellipse(664, 524, 46, 52, INK)               # paw
    cv.ellipse(664, 524, 38, 44, CREAM)
    for dx, dy in ((-26, -34), (0, -44), (26, -34)):   # toe beans
        cv.ellipse(664 + dx, 524 + dy, 11, 14, PINK)
    cv.ellipse(664, 532, 19, 15, PINK)              # main pad
    cv.ellipse(640, 556, 15, 11, COFFEE)            # coffee smear on paw
    cv.ellipse(690, 500, 10, 8, COFFEE)
    # drips falling off the guilty paw
    for (x, y) in ((648, 606), (684, 640), (656, 690)):
        cv.polygon([(x, y - 16), (x - 8, y + 4), (x + 8, y + 4)], COFFEE)
        cv.circle(x, y + 6, 8, COFFEE)
    # motion arcs: the swat just happened
    for r in (86, 118):
        cv.ellipse_outline(664, 524, r, r, 8, INK,
                           math.radians(-58), math.radians(28))

    # ---- head ----------------------------------------------------------
    # ears flattened sideways in full airplane mode
    left_ear = [(268, 330), (120, 392), (128, 452), (252, 462)]
    right_ear = [(520, 322), (668, 378), (664, 440), (534, 456)]
    for ear in (left_ear, right_ear):
        cv.polygon(ear, INK)
    cv.polygon([(262, 344), (148, 398), (152, 436), (250, 448)], CAT)
    cv.polygon([(524, 336), (640, 388), (638, 426), (536, 442)], CAT)
    cv.polygon([(252, 358), (168, 400), (174, 432), (248, 440)], PINK)
    cv.polygon([(536, 350), (622, 390), (618, 424), (540, 436)], PINK)

    cv.ellipse(394, 420, 196, 176, INK)             # head
    cv.ellipse(394, 420, 186, 166, CAT)
    # forehead tabby stripes
    for dx, tilt in ((-62, -14), (0, 0), (62, 14)):
        cv.line(394 + dx, 272, 394 + dx + tilt, 330, 17, CAT_DARK)
    for (x, y, a) in ((232, 452, 0.25), (238, 502, 0.45),
                      (556, 452, -0.25), (550, 502, -0.45)):  # cheek stripes
        cv.line(x - 30 * math.cos(a), y - 30 * math.sin(a),
                x + 30 * math.cos(a), y + 30 * math.sin(a), 14, CAT_DARK)
    cv.ellipse(394, 516, 108, 72, CREAM)            # muzzle
    cv.ellipse(300, 500, 30, 18, (250, 170, 150))   # blush
    cv.ellipse(488, 500, 30, 18, (250, 170, 150))

    # HUGE guilty eyes, pupils slid hard away from the mug (to the left)
    for cx in (316, 472):
        cv.ellipse(cx, 420, 62, 74, INK)
        cv.ellipse(cx, 420, 55, 67, EYE_WHITE)
        cv.ellipse(cx - 34, 428, 21, 30, INK)       # pupil at the edge
        cv.circle(cx - 40, 414, 7, WHITE)           # glint
    # worried brows, inner ends up
    cv.line(258, 330, 356, 306, 13, INK)
    cv.line(530, 330, 432, 306, 13, INK)
    # nose + tiny flat wavy "who, me?" mouth
    cv.polygon([(374, 486), (414, 486), (394, 508)], PINK)
    cv.polyline([(374, 486), (414, 486), (394, 508)], 5, INK, close=True)
    cv.curve([(394, 508), (394, 524)], 6, INK)
    cv.curve([(352, 534), (372, 524), (394, 534), (416, 524), (436, 534)],
             7, INK)
    # drooping whiskers
    for (x1, y1, x2, y2) in ((292, 500, 168, 528), (292, 524, 176, 574),
                              (496, 500, 620, 528), (496, 524, 612, 574)):
        cv.curve([(x1, y1), ((x1 + x2) / 2, (y1 + y2) / 2 + 12), (x2, y2)],
                 6, INK)
    # sweat drop of pure panic
    cv.polygon([(646, 282), (626, 326), (666, 326)], (110, 190, 230))
    cv.circle(646, 328, 20, (110, 190, 230))
    cv.circle(638, 320, 6, WHITE)

    # paw-print trail of shame, stamped on the rug from puddle to cat
    paw_print(cv, 706, 952, 24, -0.6, COFFEE)
    paw_print(cv, 596, 970, 22, -1.0, COFFEE)
    paw_print(cv, 478, 974, 20, -0.5, COFFEE)

    # ---- the knocked-over mug -----------------------------------------
    # handle first (behind body), arcing up off the floor
    cv.ellipse_outline(902, 688, 62, 78, 30, INK,
                       math.radians(-95), math.radians(105))
    cv.ellipse_outline(902, 688, 62, 78, 18, MUG,
                       math.radians(-95), math.radians(105))
    # body lying on its side, mouth facing left toward the cat
    mug_body = [(700, 640), (884, 612), (920, 660), (916, 792),
                (872, 836), (712, 828), (676, 780), (678, 688)]
    cv.polygon(mug_body, INK)
    cv.polygon([(706, 652), (876, 626), (906, 666), (902, 784),
                (866, 822), (718, 814), (690, 776), (692, 692)], MUG)
    cv.polygon([(700, 700), (904, 676), (906, 716), (696, 742)],
               (255, 196, 64))                      # sunny stripe
    paw_print(cv, 812, 762, 30, 0.35, WHITE)        # paw emblem
    # open mouth of the mug: dark ellipse, coffee still sloshing out
    cv.ellipse(694, 734, 40, 96, INK)
    cv.ellipse(694, 734, 32, 87, MUG_DARK)
    cv.ellipse(690, 752, 25, 66, COFFEE)
    cv.ellipse(684, 712, 10, 30, COFFEE_LIGHT)
    # coffee glugging out onto the puddle
    cv.curve([(678, 792), (650, 828), (656, 862)], 26, COFFEE)
    cv.curve([(692, 806), (676, 842), (690, 868)], 16, COFFEE_LIGHT)
    # splash droplets still in the air
    for (x, y, r) in ((636, 700, 10), (610, 748, 8), (652, 646, 7),
                      (724, 588, 9), (792, 566, 7), (872, 584, 8),
                      (596, 812, 7), (940, 640, 7)):
        cv.circle(x, y, r, COFFEE)
    # impact starburst where it landed
    for ang in (-2.6, -2.0, -1.4, -0.8, -0.25):
        x1 = 800 + 108 * math.cos(ang)
        y1 = 724 + 108 * math.sin(ang)
        x2 = 800 + 140 * math.cos(ang)
        y2 = 724 + 140 * math.sin(ang)
        cv.line(x1, y1, x2, y2, 9, INK)

    # ---- speech bubble: the defence rests ------------------------------
    cv.polygon([(596, 196), (640, 196), (512, 330)], INK)     # tail outline
    cv.polygon([(602, 192), (632, 192), (524, 316)], WHITE)
    cv.rounded_rect(548, 48, 988, 222, 42, INK)
    cv.rounded_rect(556, 56, 980, 214, 36, WHITE)
    draw_text(cv, "IT WAS LIKE THAT", 768, 88, 32, INK)
    draw_text(cv, "WHEN I GOT HERE.", 768, 146, 32, INK)


def downsample(cv):
    """Box-downsample the 2x canvas to 1024x1024 RGB bytes."""
    src = cv.px
    out = bytearray(W * H * 3)
    row = CW * 3
    for y in range(H):
        base = (2 * y) * row
        obase = y * W * 3
        for x in range(W):
            i = base + x * 6
            j = obase + x * 3
            out[j] = (src[i] + src[i + 3] + src[i + row]
                      + src[i + row + 3] + 2) >> 2
            out[j + 1] = (src[i + 1] + src[i + 4] + src[i + row + 1]
                          + src[i + row + 4] + 2) >> 2
            out[j + 2] = (src[i + 2] + src[i + 5] + src[i + row + 2]
                          + src[i + row + 5] + 2) >> 2
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)                       # filter: none
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    cv = Canvas()
    draw_scene(cv)
    rgb = downsample(cv)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), rgb)


if __name__ == "__main__":
    main()
