"""A tiny sleepy owl barista pouring steamed milk into a ceramic mug,
revealing a hilariously crooked latte-art heart.

Pure-stdlib rasterizer: scanline-filled shapes on a 2048x2048
supersampled canvas (design space 1024x1024), box-downsampled for
anti-aliasing, PNG written with zlib. The heart uses the classic
implicit heart curve, deliberately lopsided: one lobe swollen, the
whole shape tilted, its tip wandering off-centre.
"""

import math
import os
import struct
import zlib

S = 2
W = 1024 * S
px = bytearray(W * W * 3)


def _span(y, x0, x1, color):
    if y < 0 or y >= W:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    row = (y * W + x0) * 3
    px[row:row + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)


def rect(x, y, w, h, color):
    for yy in range(int(y * S), int((y + h) * S)):
        _span(yy, x * S, (x + w) * S - 1, color)


def ellipse(cx, cy, rx, ry, color, rot=0.0):
    if rot == 0.0:
        for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
            dy = (yy / S - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            _span(yy, (cx - dx) * S, (cx + dx) * S, color)
        return
    cos_r, sin_r = math.cos(rot), math.sin(rot)
    reach = math.hypot(rx, ry)
    for yy in range(int((cy - reach) * S), int((cy + reach) * S) + 1):
        for xx in range(int((cx - reach) * S), int((cx + reach) * S) + 1):
            dx, dy = xx / S - cx, yy / S - cy
            u = (dx * cos_r + dy * sin_r) / rx
            v = (-dx * sin_r + dy * cos_r) / ry
            if u * u + v * v <= 1:
                _span(yy, xx, xx, color)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def polygon(points, color):
    ys = [p[1] for p in points]
    for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
        y = yy / S
        nodes = []
        for i in range(len(points)):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % len(points)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _span(yy, nodes[i] * S, nodes[i + 1] * S, color)


def capsule(x1, y1, x2, y2, r, color):
    minx, maxx = min(x1, x2) - r, max(x1, x2) + r
    miny, maxy = min(y1, y2) - r, max(y1, y2) + r
    vx, vy = x2 - x1, y2 - y1
    length2 = vx * vx + vy * vy or 1.0
    for yy in range(int(miny * S), int(maxy * S) + 1):
        y = yy / S
        run_start = None
        for xx in range(int(minx * S), int(maxx * S) + 1):
            x = xx / S
            t = max(0.0, min(1.0, ((x - x1) * vx + (y - y1) * vy) / length2))
            inside = (x - x1 - t * vx) ** 2 + (y - y1 - t * vy) ** 2 <= r * r
            if inside and run_start is None:
                run_start = xx
            elif not inside and run_start is not None:
                _span(yy, run_start, xx - 1, color)
                run_start = None
        if run_start is not None:
            _span(yy, run_start, int(maxx * S), color)


def rrect(x, y, w, h, r, color):
    rect(x + r, y, w - 2 * r, h, color)
    rect(x, y + r, w, h - 2 * r, color)
    for cx, cy in [(x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)]:
        circle(cx, cy, r, color)


def ring(cx, cy, r, thick, color):
    for yy in range(int((cy - r) * S), int((cy + r) * S) + 1):
        dy = yy / S - cy
        if abs(dy) >= r:
            continue
        dx = math.sqrt(r * r - dy * dy)
        inner = r - thick
        if abs(dy) < inner:
            di = math.sqrt(inner * inner - dy * dy)
            _span(yy, (cx - dx) * S, (cx - di) * S, color)
            _span(yy, (cx + di) * S, (cx + dx) * S, color)
        else:
            _span(yy, (cx - dx) * S, (cx + dx) * S, color)


def crooked_heart(cx, cy, size, color, tilt=0.38, squash=1.0):
    """Implicit heart, one lobe fattened and the tip bent sideways."""
    cos_t, sin_t = math.cos(tilt), math.sin(tilt)
    reach = size * 1.5
    for yy in range(int((cy - reach) * S), int((cy + reach) * S) + 1):
        y = yy / S
        run_start = None
        for xx in range(int((cx - reach) * S), int((cx + reach) * S) + 1):
            x = xx / S
            dx, dy = x - cx, (y - cy) / squash
            u = (dx * cos_t + dy * sin_t) / size
            v = (-dx * sin_t + dy * cos_t) / size
            if u > 0:
                u *= 0.72          # right lobe swells wider
            v = -v + 0.16 * u      # tip wanders off-centre
            inside = (u * u + v * v - 1) ** 3 - u * u * v ** 3 <= 0
            if inside and run_start is None:
                run_start = xx
            elif not inside and run_start is not None:
                _span(yy, run_start, xx - 1, color)
                run_start = None
        if run_start is not None:
            _span(yy, run_start, int((cx + reach) * S), color)


def write_png(path):
    out = bytearray()
    half = W // 2
    for y in range(half):
        out.append(0)
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        for x in range(half):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            out.append((px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) >> 2)
            out.append((px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) >> 2)
            out.append((px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) >> 2)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", half, half, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(out), 6))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


# ---------------------------------------------------------------- scene
WALL = (250, 232, 204)
GLOW = (252, 240, 216)
COUNTER = (150, 96, 60)
COUNTER_TOP = (182, 124, 80)
BROWN = (146, 96, 62)
BROWN_DARK = (110, 68, 42)
CREAM = (252, 238, 214)
TEAL = (52, 140, 138)
TEAL_DARK = (36, 104, 104)
CORAL = (240, 110, 92)
COFFEE = (96, 54, 32)
MILK = (255, 250, 238)
STEEL = (176, 188, 196)
STEEL_DARK = (128, 142, 152)
INK = (44, 32, 26)


def draw():
    for y in range(1024):
        t = y / 1024
        color = tuple(int(WALL[i] + (GLOW[i] - WALL[i]) * t) for i in range(3))
        rect(0, y, 1024, 1, color)
    ellipse(430, 460, 380, 420, (246, 218, 178))
    # hanging lamps
    for lx in (170, 850):
        capsule(lx, 0, lx, 96, 6, INK)
        polygon([(lx - 62, 168), (lx + 62, 168), (lx + 30, 96),
                 (lx - 30, 96)], TEAL_DARK)
        circle(lx, 182, 20, (252, 206, 110))
    # shelf with cups, upper right
    rect(700, 300, 260, 16, COUNTER)
    for i, color in enumerate([CORAL, TEAL, (246, 190, 84)]):
        rrect(724 + i * 82, 256, 52, 44, 10, color)
    # counter
    rect(0, 848, 1024, 176, COUNTER)
    rect(0, 832, 1024, 26, COUNTER_TOP)

    # ---- owl body, left of centre, leaning toward the mug
    # ear tufts, one flopped over (ruffled, half asleep)
    polygon([(268, 268), (300, 158), (356, 244)], BROWN_DARK)
    polygon([(520, 240), (596, 196), (566, 300)], BROWN_DARK)
    ellipse(420, 540, 218, 300, BROWN)             # body
    ellipse(420, 620, 150, 196, CREAM)             # belly
    # belly feather scallops
    for row, yy in enumerate((560, 632, 704)):
        for xx in (356, 420, 484):
            ellipse(xx + (row % 2) * 26 - 13, yy, 26, 13, (238, 216, 180))
    # face disc
    ellipse(420, 392, 168, 148, CREAM)
    ellipse(356, 392, 84, 92, (255, 246, 228))
    ellipse(484, 392, 84, 92, (255, 246, 228))
    # left eye: wide and trying hard; right eye: half-shut
    circle(356, 392, 34, INK)
    circle(368, 378, 11, MILK)
    ellipse(484, 404, 34, 20, INK)
    ellipse(484, 388, 38, 22, CREAM)               # heavy eyelid
    capsule(448, 398, 520, 392, 7, BROWN_DARK)     # lid line
    # sleepy raised brows, tiny beak, blush
    capsule(318, 332, 392, 320, 9, BROWN_DARK)
    capsule(448, 322, 518, 336, 9, BROWN_DARK)
    polygon([(396, 442), (444, 442), (420, 482)], (246, 168, 64))
    ellipse(300, 462, 26, 15, CORAL)
    ellipse(540, 462, 26, 15, CORAL)
    # stray ruffled feathers
    capsule(420, 238, 398, 196, 10, BROWN_DARK)
    capsule(448, 244, 462, 202, 10, BROWN_DARK)
    # apron over the belly, with a pocket and a heart pin
    polygon([(322, 560), (518, 560), (548, 842), (292, 842)], TEAL)
    polygon([(322, 560), (518, 560), (526, 624), (314, 624)], TEAL_DARK)
    rrect(382, 706, 76, 66, 12, TEAL_DARK)
    crooked_heart(420, 664, 26, CORAL, tilt=0.15)
    capsule(336, 556, 322, 502, 13, TEAL_DARK)      # apron strap
    # feet peeking under the apron
    ellipse(352, 856, 44, 16, (246, 168, 64))
    ellipse(488, 856, 44, 16, (246, 168, 64))

    # ---- wing stretched out, holding the milk pitcher
    capsule(560, 600, 668, 540, 46, BROWN)
    capsule(560, 600, 668, 540, 30, BROWN_DARK)
    # pitcher, tilted, spout toward the mug
    polygon([(648, 470), (770, 500), (748, 624), (662, 606)], STEEL)
    polygon([(648, 470), (770, 500), (762, 540), (654, 514)], STEEL_DARK)
    polygon([(762, 512), (824, 548), (770, 566)], STEEL)   # spout
    ring(652, 548, 44, 13, STEEL_DARK)                     # handle
    ellipse(700, 492, 52, 16, MILK, rot=0.24)              # milk surface

    # ---- the mug, big in the right foreground
    ellipse(792, 900, 168, 30, (232, 204, 170))    # saucer shadow
    ellipse(792, 888, 160, 28, MILK)               # saucer
    polygon([(648, 668), (936, 668), (904, 884), (680, 884)], CORAL)
    polygon([(648, 668), (936, 668), (928, 726), (656, 726)], (224, 92, 76))
    ring(950, 772, 62, 26, CORAL)                  # handle
    ellipse(792, 668, 144, 40, MILK)               # rim
    ellipse(792, 668, 128, 33, COFFEE)             # coffee surface
    # the crooked heart, squashed flat by the surface ellipse
    crooked_heart(800, 666, 46, MILK, tilt=0.30, squash=0.42)
    circle(872, 656, 9, MILK)                      # stray milk blob
    # milk stream from spout to surface, wobbling
    capsule(812, 556, 796, 640, 9, MILK)
    capsule(796, 640, 788, 664, 7, MILK)
    circle(830, 610, 8, MILK)                      # splash droplet
    circle(756, 624, 6, MILK)
    # steam curls
    for sx, sy in [(884, 580)]:
        capsule(sx, sy, sx - 16, sy - 52, 8, (226, 210, 188))
        capsule(sx - 16, sy - 52, sx + 6, sy - 100, 8, (226, 210, 188))

    # sleepy Zzz drifting from the half-shut eye
    for zx, zy, zs in [(600, 300, 13), (648, 248, 18), (706, 188, 24)]:
        capsule(zx - zs, zy - zs, zx + zs, zy - zs, 7, TEAL_DARK)
        capsule(zx + zs, zy - zs, zx - zs, zy + zs, 7, TEAL_DARK)
        capsule(zx - zs, zy + zs, zx + zs, zy + zs, 7, TEAL_DARK)
    # croissant on a plate, lower left
    ellipse(150, 896, 104, 22, MILK)
    ellipse(150, 872, 78, 34, (214, 140, 70), rot=-0.15)
    ellipse(104, 884, 34, 22, (196, 116, 52), rot=0.5)
    ellipse(198, 858, 34, 22, (196, 116, 52), rot=-0.7)
    capsule(128, 848, 140, 892, 7, (158, 82, 34))
    capsule(168, 844, 178, 888, 7, (158, 82, 34))


def main():
    draw()
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(output_dir, exist_ok=True)
    write_png(os.path.join(output_dir, "entry.png"))


if __name__ == "__main__":
    main()
