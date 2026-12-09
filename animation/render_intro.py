#!/usr/bin/env python3
"""
Render the NEST Lab logo intro animation from the geometry of nestlogo.svg.

Sequence:
  1. Nine white squares appear scattered across the whole frame, drifting.
  2. They fly into the 3x3 grid, centred on screen.
  3. The top-right square turns orange and flips to its logo angle.
  4. The blue background appears as a square behind the grid.
  5. The background extends to the right (grid stays on the left) while the
     camera pulls back so the full logo ends up centred.
  6. "NEST Lab" appears, then "Novel Engineering for Swarm Technologies".
  7. Hold on the final logo.

Variants (see TIMELINES):
  full   ~9 s   the complete animation
  sting  ~3 s   fast version for the start of a video
  outro  ~14 s  full animation + a caption line and a long hold for end screens
  flip   ~3 s   starts on the full logo with a white grid; only the orange flip
  grid   ~3 s   same as flip, but only the grid on its blue square (no text)

Usage:
  python3 render_intro.py                # all variants and formats into ./out
  python3 render_intro.py --variant sting --only portrait
  python3 render_intro.py --variant outro --caption "nestlab.example.org"
  python3 render_intro.py --fps 30 --bg 000000
  python3 render_intro.py --still 7.5    # write a PNG of one frame per format

Requires: pycairo, ffmpeg, and the "Arial Rounded MT Bold" font.
"""
import argparse
import math
import os
import random
import subprocess
import sys

import cairo

# ---------------------------------------------------------------------------
# Logo geometry, taken from nestlogo.svg (viewBox 0 0 1024 220.36503)
# ---------------------------------------------------------------------------
LOGO_W = 1024.0001
LOGO_H = 220.36503
BLUE = (0x00 / 255, 0x71 / 255, 0xA9 / 255)
ORANGE = (0xFF / 255, 0x99 / 255, 0x55 / 255)
WHITE = (1.0, 1.0, 1.0)
FONT = "Arial Rounded MT Bold"

# Layer transform and the "pictext" group transform
LAYER_T = (-69.350454, -140.10607)
PIC_S = 1.9686349
PIC_T = (-67.175269, -349.1766)
SQ_T = (-10.038775, -3.7419891)            # "allsquares" group translate
TEXT_M = (1.0, 0.9008003, 5.1461148, 34.561482)  # "nesttext" sx, sy, tx, ty
ORANGE_ANGLE = -31.861888                    # degrees, from the SVG
# Background: top-right corner is an elliptical arc (rx, ry) in logo units
BG_RX = 60.9635
BG_RY = 53.095


def pic_to_logo(x, y):
    """Map 'pictext' group coordinates to logo viewBox coordinates."""
    return (PIC_S * x + PIC_T[0] + LAYER_T[0], PIC_S * y + PIC_T[1] + LAYER_T[1])


SQ = 20 * PIC_S  # square side in logo units
# Grid cell centres in logo units, row-major (index 2 = top-right = orange)
CELLS = []
for r in range(3):
    for c in range(3):
        cx = 95.131882 + 30 * c + SQ_T[0] + 10
        cy = 270.12994 + 30 * r + SQ_T[1] + 10
        CELLS.append(pic_to_logo(cx, cy))
ORANGE_IDX = 2


# ---------------------------------------------------------------------------
# Easing helpers
# ---------------------------------------------------------------------------
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def seg(t, t0, t1):
    """Normalised progress of t within [t0, t1]."""
    return clamp((t - t0) / (t1 - t0)) if t1 > t0 else float(t >= t1)


def ease_in_out_cubic(x):
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_out_cubic(x):
    return 1 - (1 - x) ** 3


def ease_in_out_quint(x):
    return 16 * x ** 5 if x < 0.5 else 1 - (-2 * x + 2) ** 5 / 2


def ease_out_back(x, s=1.70158):
    c3 = s + 1
    return 1 + c3 * (x - 1) ** 3 + s * (x - 1) ** 2


def lerp(a, b, t):
    return a + (b - a) * t


# ---------------------------------------------------------------------------
# Timelines (seconds). Each variant runs the same sequence at its own pace.
#   stagger: scales the random per-square delays (1 = leisurely, small = snappy)
#   caption: when the optional caption line under the logo fades in (outro)
#   lift:    how far (in logo heights) the logo sits above centre, to leave
#            room for the caption
# ---------------------------------------------------------------------------
TIMELINES = {
    # Full version, ~9 s: the original pacing.
    "full": dict(appear=(0.0, 0.6), gather=(1.1, 2.4), orange=(2.6, 3.2),
                 bg=(3.4, 4.0), extend=(4.2, 5.5), title=(5.6, 6.3),
                 sub=(6.5, 7.2), caption=None, lift=0.0, stagger=1.0,
                 duration=9.0),
    # Sting, ~3 s: for the start of a video, after the hook.
    "sting": dict(appear=(0.0, 0.25), gather=(0.25, 0.95), orange=(0.95, 1.25),
                  bg=(1.1, 1.4), extend=(1.35, 1.95), title=(1.9, 2.25),
                  sub=(2.1, 2.45), caption=None, lift=0.0, stagger=0.35,
                  duration=3.0),
    # Outro, ~14 s: full pacing, then a caption line (URL / handle) and a
    # long hold, long enough for YouTube end-screen elements (min 5 s).
    "outro": dict(appear=(0.0, 0.6), gather=(1.1, 2.4), orange=(2.6, 3.2),
                  bg=(3.4, 4.0), extend=(4.2, 5.5), title=(5.6, 6.3),
                  sub=(6.5, 7.2), caption=(7.5, 8.2), lift=0.35, stagger=1.0,
                  duration=14.0),
    # Flip, ~3 s: opens on the full logo with an all-white aligned grid; only
    # the top-right square turns orange and flips. The earlier steps are
    # placed before t=0, so they are already complete on the first frame.
    "flip": dict(appear=(-10.0, -9.5), gather=(-9.0, -8.0), orange=(0.8, 1.5),
                 bg=(-7.0, -6.5), extend=(-6.0, -5.0), title=(-4.0, -3.5),
                 sub=(-3.0, -2.5), caption=None, lift=0.0, stagger=1.0,
                 duration=3.0),
    # Grid, ~3 s: like "flip", but only the grid on its blue square. The
    # extension and the text are scheduled after the end of the clip, so the
    # background stays square and the camera stays on it.
    "grid": dict(appear=(-10.0, -9.5), gather=(-9.0, -8.0), orange=(0.8, 1.5),
                 bg=(-7.0, -6.5), extend=(100.0, 101.0), title=(100.0, 101.0),
                 sub=(100.0, 101.0), caption=None, lift=0.0, stagger=1.0,
                 duration=3.0),
}
CAPTION_SIZE = 40.0   # logo units (the subtitle is ~33)
CAPTION_GAP = 0.55    # caption baseline, in logo heights below the logo


class Scene:
    def __init__(self, W, H, tl, caption=None, seed=7):
        self.W, self.H = W, H
        self.tl = tl
        self.caption = caption if tl["caption"] else None
        st = tl["stagger"]
        rng = random.Random(seed)
        m = 0.08 * min(W, H)
        # Scattered start positions spread over the whole frame: jittered
        # 3x3 strata so squares don't clump, then shuffled between squares.
        slots = []
        for r in range(3):
            for c in range(3):
                x = m + (c + rng.uniform(0.15, 0.85)) * (W - 2 * m) / 3
                y = m + (r + rng.uniform(0.15, 0.85)) * (H - 2 * m) / 3
                slots.append((x, y))
        rng.shuffle(slots)
        self.start = slots
        self.start_rot = [rng.uniform(-60, 60) for _ in range(9)]
        self.drift = [(rng.uniform(0, 2 * math.pi), rng.uniform(0.6, 1.2),
                       rng.uniform(0, 2 * math.pi), rng.uniform(0.6, 1.2))
                      for _ in range(9)]
        self.appear_delay = [rng.uniform(0, 0.25) * st for _ in range(9)]
        self.gather_delay = [rng.uniform(0, 0.35) * st for _ in range(9)]

        # Camera 1: the blue square (LOGO_H x LOGO_H) centred, sized to frame
        side = 0.42 * min(W, H)
        self.s1 = side / LOGO_H
        self.c1 = (LOGO_H / 2, LOGO_H / 2)   # look-at point in logo units
        # Camera 2: whole logo centred, 86% of frame width
        self.s2 = min(0.86 * W / LOGO_W, 0.6 * H / LOGO_H)
        self.c2 = (LOGO_W / 2, LOGO_H / 2 + tl["lift"] * LOGO_H)

        self.sq_px1 = SQ * self.s1  # square size on screen while gathering

    # Camera ---------------------------------------------------------------
    def camera(self, t):
        k = ease_in_out_cubic(seg(t, *self.tl["extend"]))
        # interpolate scale geometrically for a natural zoom
        s = self.s1 * (self.s2 / self.s1) ** k
        cx = lerp(self.c1[0], self.c2[0], k)
        cy = lerp(self.c1[1], self.c2[1], k)
        return s, cx, cy

    def to_screen(self, t, x, y):
        s, cx, cy = self.camera(t)
        return (self.W / 2 + (x - cx) * s, self.H / 2 + (y - cy) * s)

    # Drawing --------------------------------------------------------------
    def draw(self, ctx, t, bg_rgb):
        W, H = self.W, self.H
        if bg_rgb is None:
            ctx.set_operator(cairo.OPERATOR_CLEAR)
            ctx.paint()
            ctx.set_operator(cairo.OPERATOR_OVER)
        else:
            ctx.set_source_rgb(*bg_rgb)
            ctx.paint()

        s, cx, cy = self.camera(t)

        # --- blue background -------------------------------------------
        kb = seg(t, *self.tl["bg"])
        if kb > 0:
            grow = ease_out_back(kb, 1.2)
            ke = ease_in_out_cubic(seg(t, *self.tl["extend"]))
            width = lerp(LOGO_H, LOGO_W, ke)
            ctx.save()
            ctx.translate(W / 2 - cx * s, H / 2 - cy * s)
            ctx.scale(s, s)
            # grow from centre of the square
            ctx.translate(LOGO_H / 2, LOGO_H / 2)
            ctx.scale(grow, grow)
            ctx.translate(-LOGO_H / 2, -LOGO_H / 2)
            self.bg_path(ctx, width)
            ctx.set_source_rgba(*BLUE, clamp(kb * 2.5))
            ctx.fill()
            ctx.restore()

        # --- text ---------------------------------------------------------
        kt = seg(t, *self.tl["title"])
        ks = seg(t, *self.tl["sub"])
        if kt > 0 or ks > 0:
            ctx.save()
            ctx.translate(W / 2 - cx * s, H / 2 - cy * s)
            ctx.scale(s, s)
            # clip to background so text slides out from behind nothing
            self.bg_path(ctx, LOGO_W)
            ctx.clip()
            ctx.translate(*LAYER_T)
            ctx.translate(*PIC_T)
            ctx.scale(PIC_S, PIC_S)
            ctx.translate(TEXT_M[2], TEXT_M[3])
            ctx.scale(TEXT_M[0], TEXT_M[1])
            ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL,
                                 cairo.FONT_WEIGHT_NORMAL)
            if kt > 0:
                self.reveal_text(ctx, "NEST Lab", 177.14285, 320.93365,
                                 79.99984382, kt, 18)
            if ks > 0:
                self.reveal_text(ctx, "Novel Engineering for Swarm Technologies",
                                 182.49751, 341.89832, 18.45388551, ks, 8)
            ctx.restore()

        # --- caption (outro) -------------------------------------------------
        if self.caption:
            kc = seg(t, *self.tl["caption"])
            if kc > 0:
                e = ease_out_cubic(kc)
                ctx.save()
                ctx.translate(W / 2 - cx * s, H / 2 - cy * s)
                ctx.scale(s, s)
                ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL,
                                     cairo.FONT_WEIGHT_NORMAL)
                ctx.set_font_size(CAPTION_SIZE)
                ext = ctx.text_extents(self.caption)
                x = LOGO_W / 2 - (ext.x_bearing + ext.width / 2)
                y = LOGO_H * (1 + CAPTION_GAP) + 12 * (1 - e)
                ctx.move_to(x, y)
                ctx.text_path(self.caption)
                ctx.set_source_rgba(1, 1, 1, e)
                ctx.fill()
                ctx.restore()

        # --- squares --------------------------------------------------------
        for i in range(9):
            self.draw_square(ctx, t, i)

    def reveal_text(self, ctx, text, x, y, size, k, slide):
        """Fade and slide text in from the left, with a soft wipe."""
        e = ease_out_cubic(k)
        ctx.save()
        ctx.set_font_size(size)
        ext = ctx.text_extents(text)
        # wipe: a horizontal gradient mask moving left -> right
        x0 = x - slide * (1 - e)
        span = ext.x_advance + 40
        edge = x0 - 20 + span * e * 1.25
        grad = cairo.LinearGradient(edge - 30, 0, edge, 0)
        grad.add_color_stop_rgba(0, 1, 1, 1, 1)
        grad.add_color_stop_rgba(1, 1, 1, 1, 0)
        ctx.move_to(x0, y)
        ctx.text_path(text)
        ctx.set_source(grad)
        ctx.fill()
        ctx.restore()

    @staticmethod
    def bg_path(ctx, width):
        """Background shape: square corners except an elliptical top-right."""
        rx = min(BG_RX, width / 2)
        ry = BG_RY
        ctx.new_path()
        ctx.move_to(0, 0)
        ctx.line_to(width - rx, 0)
        ctx.save()
        ctx.translate(width - rx, ry)
        ctx.scale(rx, ry)
        ctx.arc(0, 0, 1, -math.pi / 2, 0)
        ctx.restore()
        ctx.line_to(width, LOGO_H)
        ctx.line_to(0, LOGO_H)
        ctx.close_path()

    def draw_square(self, ctx, t, i):
        s, cx, cy = self.camera(t)
        # appear
        a0, a1 = self.tl["appear"]
        ka = seg(t, a0 + self.appear_delay[i], a1 + self.appear_delay[i])
        if ka <= 0:
            return
        pop = ease_out_back(ka, 2.0)

        # scattered position with gentle drift
        sx, sy = self.start[i]
        ph1, f1, ph2, f2 = self.drift[i]
        amp = 0.012 * min(self.W, self.H)
        sx += amp * math.sin(f1 * 2 * math.pi * t * 0.5 + ph1)
        sy += amp * math.sin(f2 * 2 * math.pi * t * 0.5 + ph2)
        srot = self.start_rot[i] + 8 * math.sin(t * 1.3 + ph1)

        # gather into grid
        d = self.gather_delay[i]
        g0, g1 = self.tl["gather"]
        kg = ease_in_out_quint(seg(t, g0 + d, g1 - 0.35 * self.tl["stagger"] + d))
        gx, gy = self.to_screen(t, *CELLS[i])
        x = lerp(sx, gx, kg)
        y = lerp(sy, gy, kg)
        rot = lerp(srot, 0.0, kg)

        # size: scattered squares match the grid square size
        size = SQ * s

        color = WHITE
        if i == ORANGE_IDX:
            ko = seg(t, *self.tl["orange"])
            kc = ease_out_cubic(clamp(ko * 1.6))
            color = tuple(lerp(WHITE[j], ORANGE[j], kc) for j in range(3))
            # flip: overshoot then settle on the logo angle
            kr = ease_out_back(ko, 2.2)
            rot += ORANGE_ANGLE * kr
            # a small "hop" scale while flipping
            size *= 1 + 0.18 * math.sin(math.pi * clamp(ko * 1.3))

        ctx.save()
        ctx.translate(x, y)
        ctx.rotate(math.radians(rot))
        ctx.scale(pop, pop)
        ctx.rectangle(-size / 2, -size / 2, size, size)
        ctx.set_source_rgb(*color)
        ctx.fill()
        ctx.restore()


def parse_hex(h):
    if h.lower() in ("none", "transparent", "alpha"):
        return None
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def render(name, W, H, fps, bg, outdir, codec, tl, caption, still=None):
    scene = Scene(W, H, tl, caption)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)

    if still is not None:
        scene.draw(ctx, still, bg)
        path = os.path.join(outdir, f"{name}_t{still:.2f}.png")
        surf.write_to_png(path)
        print(path)
        return

    nframes = int(round(tl["duration"] * fps))
    if codec == "prores":
        out = os.path.join(outdir, f"{name}.mov")
        enc = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt",
               "yuva444p10le", "-vendor", "apl0"]
    else:
        out = os.path.join(outdir, f"{name}.mp4")
        enc = ["-c:v", "libx264", "-preset", "slow", "-crf", "14",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo",
           "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
           *enc, "-r", str(fps), out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(nframes):
        scene.draw(ctx, f / fps, bg)
        surf.flush()
        data = surf.get_data()
        if bg is None:
            proc.stdin.write(unpremultiply(bytes(data)))
        else:
            proc.stdin.write(bytes(data))
    proc.stdin.close()
    proc.wait()
    if proc.returncode:
        sys.exit(f"ffmpeg failed for {out}")
    print(out)


def unpremultiply(buf):
    """Cairo stores premultiplied BGRA; ffmpeg's bgra expects straight alpha."""
    try:
        import numpy as np
    except ImportError:
        return buf
    a = np.frombuffer(buf, dtype=np.uint8).reshape(-1, 4).astype(np.float32)
    alpha = a[:, 3:4]
    safe = np.where(alpha > 0, alpha, 1)
    a[:, :3] = np.clip(a[:, :3] * 255.0 / safe, 0, 255)
    return a.astype(np.uint8).tobytes()


FORMATS = {
    "landscape": (1920, 1080),
    "portrait": (1080, 1920),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--bg", default="000000",
                    help="canvas colour for the MP4s (hex)")
    ap.add_argument("--scale", type=float, default=1.0,
                    help="resolution multiplier (2 = 4K)")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(
        os.path.abspath(__file__)), "out"))
    ap.add_argument("--only", choices=list(FORMATS), default=None,
                    help="render only this aspect ratio")
    ap.add_argument("--variant", choices=list(TIMELINES), action="append",
                    help="render only this variant (repeatable); default all")
    ap.add_argument("--caption", default="www.nestlab.com",
                    help="line shown under the logo in the outro")
    ap.add_argument("--no-alpha", action="store_true",
                    help="skip the transparent ProRes 4444 versions")
    ap.add_argument("--still", type=float, default=None,
                    help="render a single PNG at this time (seconds)")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    bg = parse_hex(args.bg)
    variants = args.variant or list(TIMELINES)
    for variant in variants:
        tl = TIMELINES[variant]
        for name, (w, h) in FORMATS.items():
            if args.only and name != args.only:
                continue
            W, H = int(w * args.scale), int(h * args.scale)
            tag = f"nestlogo_{variant}_{name}"
            if args.still is not None:
                render(tag, W, H, args.fps, bg, args.out, "h264", tl,
                       args.caption, args.still)
                continue
            render(tag, W, H, args.fps, bg, args.out, "h264", tl, args.caption)
            if not args.no_alpha:
                render(tag + "_alpha", W, H, args.fps, None, args.out,
                       "prores", tl, args.caption)


if __name__ == "__main__":
    main()
