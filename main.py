#!/usr/bin/env python3
"""Cutest Cat Photo Contest -- entry program.

Draws one original picture of our own cat, Mochi (an 8-week-old ginger
tabby kitten), and writes it to /output/entry.png.

The picture is generated from scratch with only the Python standard
library: no input files, no network, no third-party packages.  A tiny
software rasteriser (ellipses, polygons, thick lines, alpha blending)
paints the kitten, and a small PNG encoder (zlib + struct) writes the
file, so the program runs anywhere python3.13 runs.

Output: /output/entry.png -- 900x900 PNG, well under the 1 MiB cap.
"""

import math
import os
import struct
import zlib

W = 900
H = 900
OUT = "/output/entry.png"

# ---------------------------------------------------------------- palette
CREAM = (255, 243, 224)
PEACH_TOP = (255, 233, 214)
PEACH_BOT = (255, 205, 168)
FUR = (246, 165, 92)          # ginger
FUR_DARK = (226, 130, 55)     # ginger stripes / shading
FUR_LIGHT = (252, 196, 130)   # ginger highlight
PINK = (232, 122, 138)        # nose / inner ear
PINK_SOFT = (245, 170, 178)
BROWN = (122, 74, 43)         # outlines / caption text
DARK = (60, 38, 28)
AMBER = (232, 161, 58)        # iris
WHITE = (255, 255, 255)
WHISKER = (255, 248, 238)
YARN = (214, 72, 96)

# 5x7 bitmap font, only the glyphs the caption needs.
FONT = {
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    ",": ("00000", "00000", "00000", "00000", "00100", "00100", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}

# ---------------------------------------------------------------- canvas
px = bytearray(W * H * 3)


def blend(x, y, color, alpha=1.0):
    """Blend `color` onto pixel (x, y) with the given opacity."""
    if 0 <= x < W and 0 <= y < H and alpha > 0:
        i = (y * W + x) * 3
        if alpha >= 1.0:
            px[i], px[i + 1], px[i + 2] = color
        else:
            px[i] = int(px[i] + (color[0] - px[i]) * alpha)
            px[i + 1] = int(px[i + 1] + (color[1] - px[i + 1]) * alpha)
            px[i + 2] = int(px[i + 2] + (color[2] - px[i + 2]) * alpha)


def hline(y, x0, x1, color, alpha=1.0):
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    for x in range(x0, x1 + 1):
        blend(x, y, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0):
    for y in range(int(cy - ry), int(cy + ry) + 1):
        dy = (y - cy) / ry
        if abs(dy) > 1:
            continue
        dx = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
        hline(y, cx - dx, cx + dx, color, alpha)


def disc(cx, cy, r, color, alpha=1.0):
    ellipse(cx, cy, r, r, color, alpha)


def polygon(points, color, alpha=1.0):
    """Scanline fill of a simple polygon."""
    ys = [p[1] for p in points]
    for y in range(max(0, int(min(ys))), min(H - 1, int(max(ys))) + 1):
        xs = []
        n = len(points)
        for i in range(n):
            x0, y0 = points[i]
            x1, y1 = points[(i + 1) % n]
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            hline(y, xs[i], xs[i + 1], color, alpha)


def thick_line(x0, y0, x1, y1, width, color, alpha=1.0):
    steps = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
    r = width / 2.0
    for s in range(steps + 1):
        t = s / steps
        disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, color, alpha)


def curve(points, width, color, alpha=1.0):
    """Polyline through `points` with rounded joints."""
    for a, b in zip(points, points[1:]):
        thick_line(a[0], a[1], b[0], b[1], width, color, alpha)


def bezier(p0, p1, p2, width, color, alpha=1.0, steps=40):
    pts = []
    for s in range(steps + 1):
        t = s / steps
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    curve(pts, width, color, alpha)


def rounded_rect(x0, y0, x1, y1, r, color, alpha=1.0):
    polygon([(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r),
             (x1 - r, y1), (x0 + r, y1), (x0, y1 - r), (x0, y0 + r)],
            color, alpha)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        disc(cx, cy, r, color, alpha)


def heart(cx, cy, s, color, alpha=1.0):
    disc(cx - s * 0.45, cy - s * 0.25, s * 0.5, color, alpha)
    disc(cx + s * 0.45, cy - s * 0.25, s * 0.5, color, alpha)
    polygon([(cx - s * 0.9, cy - s * 0.1), (cx + s * 0.9, cy - s * 0.1),
             (cx, cy + s * 0.95)], color, alpha)


def draw_text(text, x, y, scale, color):
    """Draw `text` in the 5x7 bitmap font; returns the width drawn."""
    cx = x
    for ch in text:
        glyph = FONT.get(ch, FONT[" "])
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            blend(cx + col * scale + dx,
                                  y + row * scale + dy, color)
        cx += 6 * scale
    return cx - x - scale


# ---------------------------------------------------------------- picture
def paint():
    # Warm sunlit background: vertical gradient + soft glow.
    for y in range(H):
        t = y / (H - 1)
        c = tuple(int(PEACH_TOP[i] + (PEACH_BOT[i] - PEACH_TOP[i]) * t)
                  for i in range(3))
        hline(y, 0, W - 1, c)
    ellipse(450, 330, 430, 330, (255, 244, 228), alpha=0.45)
    # Faint floating hearts and dots, for warmth, kept far from the cat.
    for hx, hy, s in ((95, 150, 15), (815, 130, 13), (110, 700, 12),
                      (820, 690, 14), (150, 320, 9), (770, 330, 9)):
        heart(hx, hy, s, PINK_SOFT, alpha=0.35)
    for dx, dy in ((180, 120), (730, 110), (90, 480), (830, 470)):
        disc(dx, dy, 5, WHITE, alpha=0.5)

    # Floor shadow.
    ellipse(450, 862, 305, 34, (190, 120, 70), alpha=0.25)

    # Yarn ball (bottom right) with a loose string curling to the paws.
    bezier((700, 780), (640, 830), (560, 815), 4, YARN, alpha=0.9)
    disc(735, 755, 58, YARN)
    disc(735, 755, 58, (255, 255, 255), alpha=0.08)
    for a, b in (((690, 720), (770, 800)), ((690, 795), (775, 720)),
                 ((705, 700), (705, 810)), ((680, 755), (790, 755))):
        thick_line(a[0], a[1], b[0], b[1], 3, (160, 40, 60), alpha=0.55)
    disc(720, 735, 10, (255, 255, 255), alpha=0.35)

    # Chest / body, tucked behind the head.
    ellipse(450, 730, 235, 155, CREAM)
    ellipse(450, 730, 235, 155, FUR_LIGHT, alpha=0.18)
    ellipse(450, 745, 150, 110, (255, 250, 240))

    # Ears (outer ginger, inner pink).
    polygon([(255, 295), (295, 130), (408, 258)], FUR)
    polygon([(645, 295), (605, 130), (492, 258)], FUR)
    polygon([(288, 268), (312, 175), (378, 248)], PINK)
    polygon([(612, 268), (588, 175), (522, 248)], PINK)
    # Ear shading.
    polygon([(255, 295), (295, 130), (330, 200)], FUR_DARK, alpha=0.25)
    polygon([(645, 295), (605, 130), (570, 200)], FUR_DARK, alpha=0.25)

    # Head.
    ellipse(450, 410, 252, 218, FUR)
    ellipse(450, 340, 200, 130, FUR_LIGHT, alpha=0.5)   # sunny top
    ellipse(450, 560, 190, 105, FUR_DARK, alpha=0.12)   # soft chin shade
    # Cream muzzle / cheeks.
    ellipse(345, 545, 100, 72, CREAM)
    ellipse(555, 545, 100, 72, CREAM)
    ellipse(450, 585, 105, 62, CREAM)
    # Forehead stripes.
    for sx in (405, 450, 495):
        thick_line(sx, 215, sx, 268, 15, FUR_DARK, alpha=0.85)
        disc(sx, 215, 7, FUR_DARK, alpha=0.85)
        disc(sx, 268, 7, FUR_DARK, alpha=0.85)
    # Cheek stripes.
    thick_line(225, 430, 268, 448, 10, FUR_DARK, alpha=0.5)
    thick_line(675, 430, 632, 448, 10, FUR_DARK, alpha=0.5)
    # A tuft of fur sticking up between the ears, for character.
    polygon([(428, 208), (438, 168), (452, 206)], FUR)
    polygon([(452, 206), (466, 164), (476, 208)], FUR_DARK, alpha=0.8)
    # Blush.
    ellipse(292, 512, 42, 22, PINK, alpha=0.30)
    ellipse(608, 512, 42, 22, PINK, alpha=0.30)

    # Eyes: big, amber, bright -- the cute centre of the picture.
    for ex in (352, 548):
        ellipse(ex, 415, 68, 74, (140, 80, 40), alpha=0.9)   # rim
        ellipse(ex, 415, 62, 68, WHITE)
        disc(ex, 418, 48, AMBER)
        disc(ex, 418, 48, FUR_DARK, alpha=0.15)
        ellipse(ex, 418, 12, 40, (30, 18, 12))               # pupil slit
        disc(ex - 18, 392, 13, WHITE)                        # sparkle
        disc(ex + 16, 440, 6, WHITE, alpha=0.9)
        disc(ex - 4, 388, 4, WHITE, alpha=0.9)               # second glint

    # Nose, mouth, whiskers.
    polygon([(424, 522), (476, 522), (450, 556)], PINK)
    disc(438, 532, 6, (255, 255, 255), alpha=0.45)
    thick_line(450, 556, 450, 572, 4, (150, 90, 70))
    bezier((450, 572), (425, 592), (402, 582), 4, (150, 90, 70))
    bezier((450, 572), (475, 592), (498, 582), 4, (150, 90, 70))
    for y0, y1, x1 in ((500, 470, 175), (540, 530, 165), (580, 600, 180)):
        thick_line(300, y0, x1, y1, 3, WHISKER, alpha=0.95)
        thick_line(600, y0, 900 - x1, y1, 3, WHISKER, alpha=0.95)

    # Front paws at the bottom, toes tucked in.
    for px0 in (368, 532):
        ellipse(px0, 805, 78, 48, CREAM)
        ellipse(px0, 805, 78, 48, FUR_LIGHT, alpha=0.25)
        thick_line(px0 - 26, 782, px0 - 26, 822, 4, FUR_DARK, alpha=0.55)
        thick_line(px0 + 26, 782, px0 + 26, 822, 4, FUR_DARK, alpha=0.55)
        disc(px0, 800, 9, PINK, alpha=0.65)

    # Caption pill, top centre: a few honest words for the judge.
    caption = "MOCHI, 8 WEEKS OLD"
    scale = 3
    tw = len(caption) * 6 * scale - scale
    pill_w = tw + 56
    x0 = (W - pill_w) // 2
    rounded_rect(x0, 26, x0 + pill_w, 74, 22, (255, 247, 236), alpha=0.94)
    draw_text(caption, x0 + 28, 26 + (48 - 7 * scale) // 2, scale, BROWN)
    heart(x0 + pill_w - 18, 50, 7, PINK, alpha=0.9)


# ---------------------------------------------------------------- PNG out
def chunk(kind, data):
    out = struct.pack(">I", len(data)) + kind + data
    return out + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def write_png(path):
    raw = b"".join(b"\x00" + bytes(px[y * W * 3:(y + 1) * W * 3])
                   for y in range(H))
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)
    return len(data)


def main():
    paint()
    size = write_png(OUT)
    print(f"wrote {OUT}: {W}x{H} PNG, {size} bytes")
    assert size <= 1_048_576, "over the 1 MiB gate cap"


if __name__ == "__main__":
    main()
