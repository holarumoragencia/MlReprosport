"""Reel Meta Ads 9:16 — Stage 1 VW Amarok 3.0 V6 (ML ReproSport). Estilo placa motorsport.

Ángulo: curiosidad + transformación ("Tu Amarok V6 esconde +53 HP" -> datos -> CTA -> logo).

Uso:
  python3 motion/render_amarok.py <foto_fondo> <carpeta_frames_outro_logo> <carpeta_salida_frames>
  ffmpeg -framerate 30 -i <salida>/%04d.png -c:v libx264 -crf 17 -pix_fmt yuv420p -movflags +faststart amarok_stage1_reel.mp4

<carpeta_frames_outro_logo>: PNG 1080x1920 a 30 fps del cierre del logo (se extraen de ml_reprosport_reel.mp4 desde 6.3 s).
"""
import math
import os
import sys
from functools import lru_cache
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 30
DUR = 12.2
NFRAMES = int(FPS * DUR)

FONT_DIR = "/usr/share/fonts/opentype/inter/"
F_BLACK = FONT_DIR + "InterDisplay-BlackItalic.otf"
F_BOLD = FONT_DIR + "InterDisplay-BoldItalic.otf"
F_SEMI = FONT_DIR + "Inter-SemiBold.otf"

RED = (225, 20, 30)
RED_D = (150, 8, 16)
WHITE = (245, 245, 245)
GREY = (150, 150, 155)

# Escenas (segundos)
S1 = (0.0, 2.9)    # hook
S2 = (2.9, 6.3)    # datos
S3 = (6.3, 8.7)    # transformación
S4 = (8.7, 10.7)   # CTA
OUTRO = 10.6       # cierre con el logo (crossfade)
WIPES = [2.9, 6.3, 8.7]
IMPACTS = [(1.45, 1.0), (4.05, 0.55), (5.35, 0.55), (7.0, 0.7), (9.2, 0.5)]

PHOTO = None
OUTRO_FRAMES = []
GRADE = None


# ------------------------------------------------------------------ utilidades
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def prog(t, t0, t1):
    return clamp((t - t0) / (t1 - t0))


def ease_out_expo(x):
    return 1.0 if x >= 1 else 1 - 2 ** (-10 * x)


def ease_in_cubic(x):
    return x ** 3


def ease_out_back(x, s=1.9):
    x -= 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def smooth(x):
    return x * x * (3 - 2 * x)


def impact(t, k=9.0):
    return sum(a * math.exp(-(t - ti) * k) for ti, a in IMPACTS if t >= ti)


def scene_alpha(t, sc, fin=0.0, fout=0.25):
    a = prog(t, sc[0], sc[0] + fin) if fin > 0 else (1.0 if t >= sc[0] else 0.0)
    b = 1 - prog(t, sc[1] - fout, sc[1])
    return a * b


@lru_cache(maxsize=None)
def font(path, size):
    return ImageFont.truetype(path, size)


@lru_cache(maxsize=256)
def text_img(txt, path, size, fill, shadow=True):
    f = font(path, size)
    l, tp, r, b = f.getbbox(txt)
    pad = 30
    img = Image.new("RGBA", (r - l + pad * 2, b - tp + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if shadow:
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((pad - l + 6, pad - tp + 8), txt, font=f, fill=(0, 0, 0, 170))
        from PIL import ImageFilter
        img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(8)))
        d = ImageDraw.Draw(img)
    d.text((pad - l, pad - tp), txt, font=f, fill=fill + (255,))
    return img, pad


def put_text(canvas, txt, path, size, fill, x, y, alpha=1.0, scale=1.0, anchor="l"):
    """Dibuja texto con (x, y) = esquina superior izquierda del glifo (o centro si anchor='c')."""
    if alpha <= 0.003:
        return
    img, pad = text_img(txt, path, size, fill)
    if scale != 1.0:
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.BICUBIC)
        pad = int(pad * scale)
    if alpha < 1:
        a = img.getchannel("A").point(lambda v: int(v * alpha))
        img = img.copy()
        img.putalpha(a)
    if anchor == "c":
        px, py = int(x - img.width / 2), int(y - img.height / 2)
    elif anchor == "r":
        px, py = int(x - img.width + pad), int(y - pad)
    else:
        px, py = int(x - pad), int(y - pad)
    canvas.alpha_composite(img, (max(px, -img.width + 1), py)) if px >= 0 else _paste_clip(canvas, img, px, py)


def _paste_clip(canvas, img, px, py):
    cx = -px
    if cx >= img.width:
        return
    canvas.alpha_composite(img.crop((cx, 0, img.width, img.height)), (0, py))


def text_w(txt, path, size):
    l, _, r, _ = font(path, size).getbbox(txt)
    return r - l


def para(draw, x, y, w, h, slant, fill):
    """Paralelogramo con inclinación (slant px) — barra estilo racing."""
    draw.polygon([(x + slant, y), (x + w + slant, y), (x + w, y + h), (x, y + h)], fill=fill)


def chevrons(draw, x, y, size, n, fill, gap=0.55):
    for i in range(n):
        cx = x + i * size * gap
        th = size * 0.26
        pts = [(cx, y), (cx + th, y), (cx + th + size * 0.42, y + size / 2),
               (cx + th, y + size), (cx, y + size), (cx + size * 0.42, y + size / 2)]
        draw.polygon(pts, fill=fill)


# ------------------------------------------------------------------ preparación
def init(photo_path, outro_dir):
    global PHOTO, OUTRO_FRAMES, GRADE
    PHOTO = Image.open(photo_path).convert("RGB").resize((W, H), Image.LANCZOS)
    OUTRO_FRAMES = sorted(os.path.join(outro_dir, f) for f in os.listdir(outro_dir) if f.endswith(".png"))
    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((X - W / 2) / W) ** 2 + ((Y - 900) / H) ** 2)
    vig = np.clip(1.15 - 1.1 * r, 0.25, 1.0)
    bottom = 1 - 0.78 * smooth_np(np.clip((Y - 1050) / 700, 0, 1))
    top = 1 - 0.55 * smooth_np(np.clip((330 - Y) / 330, 0, 1))
    GRADE = (vig * bottom * top)[..., None]


def smooth_np(x):
    return x * x * (3 - 2 * x)


def background(t):
    # zoom lento (Ken Burns) + empujón en impactos + temblor
    imp = impact(t)
    # en la escena de datos la cámara sube y acerca para dejar la camioneta arriba del panel
    pan = smooth(prog(t, 2.75, 3.35)) * (1 - smooth(prog(t, 6.1, 6.6)))
    z = 1.04 + 0.07 * (t / DUR) + 0.025 * imp + 0.16 * pan
    rng = np.random.default_rng(int(t * 1000))
    sx, sy = rng.uniform(-1, 1, 2) * 14 * imp
    cx, cy = W / 2 + sx, 880 + sy + 190 * pan
    k = 1 / z
    img = PHOTO.transform((W, H), Image.AFFINE, (k, 0, cx - k * W / 2, 0, k, cy - k * 880), resample=Image.BILINEAR)
    a = np.asarray(img).astype(np.float32) / 255.0
    # look: contraste + leve desaturado, oscurecido según escena
    g = a.mean(2, keepdims=True)
    a = g + (a - g) * 0.85
    a = np.clip((a - 0.5) * 1.12 + 0.5, 0, 1)
    dim = 0.95
    dim -= 0.35 * smooth(prog(t, 2.7, 3.2)) * (1 - smooth(prog(t, 6.1, 6.5)))   # más oscuro en datos
    dim -= 0.2 * smooth(prog(t, 8.5, 9.0))
    a = a * GRADE * dim
    # destello rojo en impactos
    a[..., 0] += 0.10 * imp
    return np.clip(a, 0, 1)


# ------------------------------------------------------------------ escenas
def draw_bars(ov, t):
    """Barras diagonales rojas que barren al inicio de cada escena (estilo NEOX)."""
    d = ImageDraw.Draw(ov)
    for t0, y, h, w, col in ((0.05, 1110, 26, 760, RED), (0.18, 1152, 10, 520, WHITE),
                             (2.95, 850, 18, 560, RED), (6.35, 1120, 26, 700, RED),
                             (6.45, 1160, 10, 460, WHITE), (8.75, 1090, 22, 620, RED)):
        p = ease_out_expo(prog(t, t0, t0 + 0.55))
        if p <= 0:
            continue
        sc_end = next(e for e in (S1[1], S2[1], S3[1], S4[1], 99) if e > t0)
        out = ease_in_cubic(prog(t, sc_end - 0.3, sc_end))
        x = -w - 60 + (w + 60 + 0) * p + out * (W + 200)
        d.polygon([(x + 60, y), (x + w + 60, y), (x + w, y + h), (x, y + h)], fill=col + (235,))


def scene1(ov, t):
    a = scene_alpha(t, S1, fout=0.2)
    if a <= 0:
        return
    out = ease_in_cubic(prog(t, S1[1] - 0.25, S1[1]))
    ox = -out * 400
    p1 = ease_out_expo(prog(t, 0.25, 0.85))
    put_text(ov, "TU AMAROK V6", F_BOLD, 74, WHITE, 90 - (1 - p1) * 500 + ox, 1200, alpha=a * p1)
    p2 = ease_out_expo(prog(t, 0.6, 1.2))
    put_text(ov, "ESCONDE", F_BLACK, 150, WHITE, 82 - (1 - p2) * 700 + ox, 1290, alpha=a * p2)
    p3 = prog(t, 1.35, 1.6)
    if p3 > 0:
        s = 1.0 + 0.9 * (1 - ease_out_back(p3))  # golpe desde grande
        put_text(ov, "+53 HP", F_BLACK, 250, RED, 80 + ox, 1440, alpha=a * min(1, p3 * 3), scale=s)
        d = ImageDraw.Draw(ov)
        chevrons(d, 950 + ox + (1 - ease_out_expo(prog(t, 1.6, 2.0))) * 300, 1530, 80, 3,
                 RED + (int(255 * a * prog(t, 1.6, 1.8)),))


def stat_row(ov, t, t0, y, label, v0, v1, unit, vmax, diff):
    a = scene_alpha(t, S2, fout=0.25) * smooth(prog(t, t0 - 0.35, t0))
    if a <= 0:
        return
    out = ease_in_cubic(prog(t, S2[1] - 0.25, S2[1]))
    ox = -out * 400
    d = ImageDraw.Draw(ov)
    put_text(ov, label, F_BOLD, 46, GREY, 90 + ox, y, alpha=a)
    cnt = ease_out_expo(prog(t, t0 + 0.1, t0 + 1.0))
    val = int(round(v0 + (v1 - v0) * cnt))
    col = WHITE if cnt < 0.98 else RED
    put_text(ov, f"{val} {unit}", F_BLACK, 132, col, 86 + ox, y + 62, alpha=a)
    # badge diferencia
    pb = prog(t, t0 + 1.0, t0 + 1.2)
    if pb > 0:
        s = 1 + 0.6 * (1 - ease_out_back(pb))
        bx, by = 770 + ox, y + 125
        bw, bh = 240, 90
        badge = Image.new("RGBA", (bw + 40, bh), (0, 0, 0, 0))
        para(ImageDraw.Draw(badge), 0, 0, bw, bh, 28, RED + (255,))
        badge = badge.resize((int(badge.width * s), int(badge.height * s)), Image.BICUBIC)
        ov.alpha_composite(badge, (int(bx - badge.width / 2 + bw / 2), int(by - badge.height / 2)))
        put_text(ov, diff, F_BLACK, int(58 * s), WHITE, bx + bw / 2 + 14, by, alpha=a * min(1, pb * 3), anchor="c")
    # barra: original (gris) + ganancia (roja)
    bx0, bw_full, byy, bh = 90 + ox, 900, y + 225, 26
    pg = ease_out_expo(prog(t, t0 - 0.2, t0 + 0.4))
    w0 = bw_full * v0 / vmax * pg
    para(d, bx0, byy, w0, bh, 10, (120, 120, 125, int(230 * a)))
    w1 = bw_full * (v1 - v0) / vmax * ease_out_expo(prog(t, t0 + 0.1, t0 + 1.0))
    if w1 > 1:
        para(d, bx0 + w0 + 6, byy, w1, bh, 10, RED + (int(255 * a),))


def scene2(ov, t):
    if not (S2[0] - 0.1 <= t <= S2[1]):
        return
    a = scene_alpha(t, S2, fin=0.2, fout=0.25)
    out = ease_in_cubic(prog(t, S2[1] - 0.25, S2[1]))
    ox = -out * 400
    # tag STAGE 1
    p = ease_out_expo(prog(t, S2[0], S2[0] + 0.45))
    d = ImageDraw.Draw(ov)
    tx = 90 - (1 - p) * 500 + ox
    para(d, tx, 880, 300, 80, 24, RED + (int(255 * a),))
    put_text(ov, "STAGE 1", F_BLACK, 54, WHITE, tx + 34, 893, alpha=a)
    put_text(ov, "VW AMAROK 3.0 V6", F_BOLD, 40, WHITE, tx + 345, 902, alpha=a * p)
    stat_row(ov, t, 3.25, 1030, "POTENCIA", 258, 311, "HP", 340, "+53 HP")
    stat_row(ov, t, 4.55, 1330, "TORQUE", 580, 652, "Nm", 700, "+72 Nm")


def scene3(ov, t):
    if not (S3[0] <= t <= S3[1]):
        return
    a = scene_alpha(t, S3, fout=0.2)
    out = ease_in_cubic(prog(t, S3[1] - 0.25, S3[1]))
    ox = -out * 400
    p1 = ease_out_expo(prog(t, 6.45, 7.0))
    put_text(ov, "MISMO MOTOR.", F_BLACK, 118, WHITE, 82 - (1 - p1) * 800 + ox, 1240, alpha=a * p1)
    p2 = prog(t, 6.85, 7.05)
    if p2 > 0:
        s = 1 + 0.7 * (1 - ease_out_back(p2))
        put_text(ov, "MÁS FUERZA.", F_BLACK, 136, RED, 80 + ox, 1390, alpha=a * min(1, p2 * 3), scale=s)
    p3 = ease_out_expo(prog(t, 7.4, 7.9))
    put_text(ov, "Reprogramación de ECU a medida", F_SEMI, 40, WHITE, 90 + ox, 1580, alpha=a * p3)


def scene4(ov, t):
    if not (S4[0] <= t <= OUTRO + 0.6):
        return
    a = smooth(prog(t, S4[0], S4[0] + 0.15))
    p1 = ease_out_expo(prog(t, 8.8, 9.3))
    put_text(ov, "REPROGRAMÁ", F_BLACK, 120, WHITE, 82 - (1 - p1) * 800, 1080, alpha=a * p1)
    put_text(ov, "TU AMAROK", F_BLACK, 120, WHITE, 82 - (1 - ease_out_expo(prog(t, 8.95, 9.45))) * 800, 1220,
             alpha=a * ease_out_expo(prog(t, 8.95, 9.45)))
    # botón CTA
    pb = prog(t, 9.2, 9.45)
    if pb > 0:
        s = 1 + 0.5 * (1 - ease_out_back(pb))
        pulse = 1 + 0.03 * math.sin((t - 9.6) * 9) * (t > 9.6)
        s *= pulse
        bw, bh = 640, 130
        btn = Image.new("RGBA", (bw + 50, bh), (0, 0, 0, 0))
        para(ImageDraw.Draw(btn), 0, 0, bw, bh, 44, RED + (255,))
        btn = btn.resize((int(btn.width * s), int(btn.height * s)), Image.BICUBIC)
        cx, cy = 90 + (bw + 50) / 2, 1440
        ov.alpha_composite(btn, (int(cx - btn.width / 2), int(cy - btn.height / 2)))
        put_text(ov, "PEDÍ TU TURNO", F_BLACK, int(66 * s), WHITE, cx - 30 * s, cy, alpha=min(1, pb * 3), anchor="c")
        d = ImageDraw.Draw(ov)
        chevrons(d, cx + 205 * s, cy - 28 * s, 56 * s, 2, WHITE + (255,))
    p3 = ease_out_expo(prog(t, 9.6, 10.0))
    put_text(ov, "Escribinos por WhatsApp", F_SEMI, 42, WHITE, 92, 1540, alpha=a * p3)
    put_text(ov, "*Valores estimados Stage 1. Pueden variar según cada vehículo.", F_SEMI, 24,
             (200, 200, 200), 92, 1625, alpha=a * p3 * 0.85)


def wipe(frame, t):
    """Barrido diagonal rojo entre escenas."""
    for tw in WIPES:
        p = prog(t, tw - 0.18, tw + 0.18)
        if 0 < p < 1:
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            x = -900 + p * (W + 1500)
            d.polygon([(x + 500, 0), (x + 760, 0), (x + 260, H), (x, H)], fill=RED + (255,))
            d.polygon([(x + 800, 0), (x + 830, 0), (x + 330, H), (x + 300, H)], fill=WHITE + (230,))
            frame.alpha_composite(img)


def render_frame(args):
    i, out_dir = args
    t = i / FPS
    bg = background(t)
    frame = Image.fromarray((bg * 255).astype(np.uint8)).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_bars(ov, t)
    scene1(ov, t)
    scene2(ov, t)
    scene3(ov, t)
    scene4(ov, t)
    frame.alpha_composite(ov)
    wipe(frame, t)
    # cierre con el logo
    if t >= OUTRO and OUTRO_FRAMES:
        k = min(len(OUTRO_FRAMES) - 1, int((t - OUTRO) * FPS) + 3)
        lo = Image.open(OUTRO_FRAMES[k]).convert("RGBA")
        frame = Image.blend(frame, lo, smooth(prog(t, OUTRO, OUTRO + 0.3)))
    frame.convert("RGB").save(os.path.join(out_dir, f"{i:04d}.png"), compress_level=1)
    return i


def _init_worker(photo, outro):
    init(photo, outro)


if __name__ == "__main__":
    photo, outro, out_dir = sys.argv[1:4]
    os.makedirs(out_dir, exist_ok=True)
    only = os.environ.get("ONLY")  # lista de frames, p.ej. "30,100,200"
    idx = [int(x) for x in only.split(",")] if only else range(NFRAMES)
    with Pool(initializer=_init_worker, initargs=(photo, outro)) as pool:
        for _ in pool.imap_unordered(render_frame, [(i, out_dir) for i in idx], chunksize=4):
            pass
    print("ok", len(list(idx)))
