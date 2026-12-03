"""Reel Meta Ads 9:16 — Stage 1 VW Amarok 3.0 V6 con clips de video + música.

Cortes sincronizados con los golpes de la música (0.15 / 2.95 / 5.7 / 8.55 / 11.33 s).
Textos dentro de la zona segura de Reels (y 330–980 aprox.): ni pegados arriba ni en el 35 % inferior.

Uso:
  python3 motion/render_amarok_video.py <carpeta_shots> <logo.png> <carpeta_salida>
  <carpeta_shots>/1..5/%04d.png = frames 1080x1920 a 30 fps de cada toma (ver README de la rama / comandos ffmpeg).
"""
import math
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render_amarok import (F_BLACK, F_BOLD, F_SEMI, GREY, RED, WHITE, chevrons, ease_in_cubic,  # noqa: E402
                           ease_out_back, ease_out_expo, para, prog, put_text, smooth)

W, H = 1080, 1920
FPS = 30
CUTS = [0.0, 2.95, 5.7, 8.55, 11.33, 14.0]   # inicio de cada toma; 14.0 = placa final
END = 15.6
NFRAMES = int(END * FPS)
HITS = [0.15, 2.95, 5.7, 8.55, 11.33, 14.0]

SHOTS = []
LOGO = None
GRADE = None
ENDBG = None


def shot_index(t):
    for k in range(len(CUTS) - 1, -1, -1):
        if t >= CUTS[k]:
            return k
    return 0


def init(shots_dir, logo_path):
    global SHOTS, LOGO, GRADE, ENDBG
    SHOTS = []
    for k in range(1, 6):
        d = os.path.join(shots_dir, str(k))
        SHOTS.append(sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".png")))
    LOGO = Image.open(logo_path).convert("RGBA")
    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    # banda oscura detrás de la zona de texto (y 300–1000) + viñeta suave
    band = np.exp(-((Y - 640) / 430) ** 4)
    r = np.sqrt(((X - W / 2) / W) ** 2 + ((Y - H / 2) / H) ** 2)
    vig = np.clip(1.2 - 1.0 * r, 0.35, 1)
    GRADE = (vig * (1 - 0.5 * band))[..., None]
    # fondo de la placa final: negro con resplandor rojo
    rr = np.sqrt(((X - W / 2) / W) ** 2 + ((Y - 820) / (H * 0.6)) ** 2)
    glow = np.exp(-(rr ** 2) / 0.06)
    ENDBG = np.clip(np.stack([0.03 + 0.28 * glow, 0.02 + 0.01 * glow, 0.03 + 0.02 * glow], -1), 0, 1)


def hit_env(t, k=10.0):
    return sum(math.exp(-(t - h) * k) for h in HITS if t >= h)


def video_bg(t):
    k = shot_index(t)
    if k >= 5:
        return None
    frames = SHOTS[k]
    i = min(len(frames) - 1, int((t - CUTS[k]) * FPS))
    img = Image.open(frames[i]).convert("RGB")
    # empujón de zoom en cada corte + zoom lento
    lt = t - CUTS[k]
    z = 1.0 + 0.10 * math.exp(-lt * 7) + 0.02 * lt
    if k == 0:
        z += 0.04 * math.exp(-max(0, t - 1.5) * 8) * (t >= 1.5)   # golpe del "+53 HP"
    # tomas de la duna: se acerca y baja el cuadro para que la camioneta quede debajo de los datos
    dy = 0.0
    if k in (1, 2):
        z += 0.22
        dy = 210.0
    kk = 1 / z
    img = img.transform((W, H), Image.AFFINE, (kk, 0, W / 2 - kk * W / 2, 0, kk, H / 2 - kk * (H / 2 + dy)),
                        resample=Image.BILINEAR)
    a = np.asarray(img).astype(np.float32) / 255.0
    g = a.mean(2, keepdims=True)
    a = g + (a - g) * 0.9
    a = np.clip((a - 0.5) * 1.1 + 0.5, 0, 1) * GRADE * 0.92
    # flash blanco-rojizo en cada golpe
    e = math.exp(-(t - CUTS[k]) * 14) if k > 0 else 0
    a = a + e * 0.35 * np.array([1.0, 0.85, 0.85])
    return np.clip(a, 0, 1)


def out_shift(t, k):
    """Salida del texto hacia la izquierda al final de la toma."""
    return -ease_in_cubic(prog(t, CUTS[k + 1] - 0.22, CUTS[k + 1])) * 600


def accent_bar(ov, t, t0, y, w, col=RED, h=20):
    d = ImageDraw.Draw(ov)
    p = ease_out_expo(prog(t, t0, t0 + 0.5))
    k = shot_index(t0 + 0.01)
    x = -w - 60 + (w + 60) * p + out_shift(t, k) * 2
    d.polygon([(x + 50, y), (x + w + 50, y), (x + w, y + h), (x, y + h)], fill=col + (235,))


# ------------------------------------------------------------------ tomas
def shot1(ov, t):
    ox = out_shift(t, 0)
    accent_bar(ov, t, 0.15, 330, 520)
    p1 = ease_out_expo(prog(t, 0.2, 0.75))
    put_text(ov, "TU AMAROK V6", F_BOLD, 74, WHITE, 90 - (1 - p1) * 500 + ox, 380, alpha=p1)
    p2 = ease_out_expo(prog(t, 0.55, 1.1))
    put_text(ov, "ESCONDE", F_BLACK, 150, WHITE, 82 - (1 - p2) * 700 + ox, 470, alpha=p2)
    p3 = prog(t, 1.35, 1.6)
    if p3 > 0:
        s = 1.0 + 0.9 * (1 - ease_out_back(p3))
        put_text(ov, "+53 HP", F_BLACK, 230, RED, 80 + ox, 645, alpha=min(1, p3 * 3), scale=s)
        chevrons(ImageDraw.Draw(ov), 905 + ox + (1 - ease_out_expo(prog(t, 1.6, 2.0))) * 300, 715, 78, 3,
                 RED + (int(255 * prog(t, 1.6, 1.8)),))


def stat(ov, t, k, label, v0, v1, unit, vmax, diff):
    t0 = CUTS[k]
    ox = out_shift(t, k)
    d = ImageDraw.Draw(ov)
    # etiqueta STAGE 1
    p = ease_out_expo(prog(t, t0, t0 + 0.4))
    tx = 90 - (1 - p) * 500 + ox
    para(d, tx, 350, 280, 74, 22, RED + (255,))
    put_text(ov, "STAGE 1", F_BLACK, 50, WHITE, tx + 32, 362)
    put_text(ov, "VW AMAROK 3.0 V6", F_BOLD, 38, WHITE, tx + 320, 370, alpha=p)
    pl = ease_out_expo(prog(t, t0 + 0.15, t0 + 0.6))
    put_text(ov, label, F_BOLD, 50, GREY, 90 - (1 - pl) * 400 + ox, 490, alpha=pl)
    cnt = ease_out_expo(prog(t, t0 + 0.3, t0 + 1.4))
    val = int(round(v0 + (v1 - v0) * cnt))
    put_text(ov, f"{val} {unit}", F_BLACK, 160, WHITE if cnt < 0.98 else RED,
             86 - (1 - pl) * 400 + ox, 560, alpha=pl)
    # badge diferencia
    pb = prog(t, t0 + 1.4, t0 + 1.62)
    if pb > 0:
        s = 1 + 0.6 * (1 - ease_out_back(pb))
        bw, bh = 270, 96
        badge = Image.new("RGBA", (bw + 40, bh), (0, 0, 0, 0))
        para(ImageDraw.Draw(badge), 0, 0, bw, bh, 30, RED + (255,))
        badge = badge.resize((int(badge.width * s), int(badge.height * s)), Image.BICUBIC)
        cx, cy = 90 + 155 + ox, 820
        ov.alpha_composite(badge, (int(cx - badge.width / 2), int(cy - badge.height / 2)))
        put_text(ov, diff, F_BLACK, int(62 * s), WHITE, cx + 12, cy, alpha=min(1, pb * 3), anchor="c")
        put_text(ov, f"vs. {v0} {unit} de fábrica", F_SEMI, 38, WHITE, 420 + ox, 798,
                 alpha=ease_out_expo(prog(t, t0 + 1.6, t0 + 1.9)))
    # barra original (gris) + ganancia (roja)
    bx0, bfull, by, bh = 90 + ox, 900, 735, 22
    pg = ease_out_expo(prog(t, t0 + 0.1, t0 + 0.6))
    w0 = bfull * v0 / vmax * pg
    para(d, bx0, by, w0, bh, 9, (130, 130, 135, 235))
    w1 = bfull * (v1 - v0) / vmax * ease_out_expo(prog(t, t0 + 0.3, t0 + 1.4))
    if w1 > 1:
        para(d, bx0 + w0 + 6, by, w1, bh, 9, RED + (255,))


def shot4(ov, t):
    t0 = CUTS[3]
    ox = out_shift(t, 3)
    accent_bar(ov, t, t0 + 0.05, 340, 560)
    p1 = ease_out_expo(prog(t, t0 + 0.05, t0 + 0.55))
    put_text(ov, "MISMO MOTOR.", F_BLACK, 118, WHITE, 82 - (1 - p1) * 800 + ox, 400, alpha=p1)
    p2 = prog(t, t0 + 0.5, t0 + 0.72)
    if p2 > 0:
        s = 1 + 0.7 * (1 - ease_out_back(p2))
        put_text(ov, "MÁS FUERZA.", F_BLACK, 136, RED, 80 + ox, 545, alpha=min(1, p2 * 3), scale=s)
    p3 = ease_out_expo(prog(t, t0 + 1.0, t0 + 1.5))
    put_text(ov, "Reprogramación de ECU a medida", F_SEMI, 42, WHITE, 92 + ox, 735, alpha=p3)


def shot5(ov, t):
    t0 = CUTS[4]
    fade = 1 - prog(t, CUTS[5] - 0.2, CUTS[5])
    # logo chico arriba del CTA
    pl = ease_out_expo(prog(t, t0 + 0.05, t0 + 0.5))
    if pl > 0:
        lw = 470
        lg = LOGO.resize((lw, int(LOGO.height * lw / LOGO.width)), Image.LANCZOS)
        a = lg.getchannel("A").point(lambda v: int(v * pl * fade))
        lg.putalpha(a)
        ov.alpha_composite(lg, (int(90 - (1 - pl) * 300), 320))
    p1 = ease_out_expo(prog(t, t0 + 0.2, t0 + 0.7))
    put_text(ov, "REPROGRAMÁ", F_BLACK, 116, WHITE, 82 - (1 - p1) * 800, 490, alpha=p1 * fade)
    p2 = ease_out_expo(prog(t, t0 + 0.35, t0 + 0.85))
    put_text(ov, "TU AMAROK", F_BLACK, 116, WHITE, 82 - (1 - p2) * 800, 620, alpha=p2 * fade)
    pb = prog(t, t0 + 0.75, t0 + 1.0)
    if pb > 0:
        s = 1 + 0.5 * (1 - ease_out_back(pb))
        if t > t0 + 1.2:
            s *= 1 + 0.03 * math.sin((t - t0 - 1.2) * 9)
        bw, bh = 640, 126
        btn = Image.new("RGBA", (bw + 50, bh), (0, 0, 0, 0))
        para(ImageDraw.Draw(btn), 0, 0, bw, bh, 44, RED + (255,))
        btn = btn.resize((int(btn.width * s), int(btn.height * s)), Image.BICUBIC)
        a = btn.getchannel("A").point(lambda v: int(v * fade))
        btn.putalpha(a)
        cx, cy = 90 + (bw + 50) / 2, 845
        ov.alpha_composite(btn, (int(cx - btn.width / 2), int(cy - btn.height / 2)))
        put_text(ov, "PEDÍ TU TURNO", F_BLACK, int(64 * s), WHITE, cx - 30 * s, cy,
                 alpha=min(1, pb * 3) * fade, anchor="c")
        chevrons(ImageDraw.Draw(ov), cx + 205 * s, cy - 27 * s, 54 * s, 2, WHITE + (int(255 * fade),))
    p3 = ease_out_expo(prog(t, t0 + 1.1, t0 + 1.5))
    put_text(ov, "Escribinos por WhatsApp", F_SEMI, 42, WHITE, 92, 935, alpha=p3 * fade)
    put_text(ov, "*Valores estimados Stage 1. Pueden variar según cada vehículo.", F_SEMI, 24,
             (205, 205, 205), 92, 1010, alpha=p3 * fade * 0.9)


def end_card(t):
    lt = t - CUTS[5]
    a = ENDBG.copy()
    frame = Image.fromarray((a * 255).astype(np.uint8)).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    # barras diagonales que cruzan
    for t0, y, h, w, col in ((0.0, 1000, 34, 1300, RED), (0.08, 1050, 10, 1100, WHITE), (0.04, 560, 10, 900, RED)):
        p = ease_out_expo(prog(lt, t0, t0 + 0.6))
        x = -w + (w + (W - w) / 2 + 100) * p - 100
        sl = 70
        d.polygon([(x, y + h), (x + sl, y), (x + w + sl, y - 140), (x + w, y - 140 + h)], fill=col + (230,))
    frame.alpha_composite(ov)
    # logo: entra escalando + destello
    p = prog(lt, 0.05, 0.5)
    s = 0.6 + 0.4 * ease_out_back(p) if p > 0 else 0
    if s > 0:
        lw = int(900 * s)
        lg = LOGO.resize((lw, int(LOGO.height * lw / LOGO.width)), Image.LANCZOS)
        al = np.asarray(lg.getchannel("A")).astype(np.float32) / 255.0
        # destello que cruza el logo
        gp = prog(lt, 0.7, 1.2)
        if 0 < gp < 1:
            hh, ww = al.shape
            Y, X = np.mgrid[0:hh, 0:ww].astype(np.float32)
            pos = -200 + gp * (ww + 400)
            band = np.exp(-(((X + Y * 0.4) - pos) / 40) ** 2) * al
            rgb = np.asarray(lg)[..., :3].astype(np.float32) / 255.0
            rgb = np.clip(rgb + band[..., None] * 0.9, 0, 1)
            lg = Image.fromarray(np.dstack([rgb * 255, al * 255]).astype(np.uint8), "RGBA")
        a2 = lg.getchannel("A").point(lambda v: int(v * min(1, p * 4)))
        lg.putalpha(a2)
        frame.alpha_composite(lg, (int(W / 2 - lg.width / 2), int(800 - lg.height / 2)))
    pt = ease_out_expo(prog(lt, 0.5, 0.9))
    put_text(frame, "REPROGRAMACIÓN · STAGE 1 · PERFORMANCE", F_BOLD, 38, WHITE, W / 2, 1000 + (1 - pt) * 40,
             alpha=pt, anchor="c")
    return frame


def wipe(frame, t):
    for tw in (2.95, 8.55, 14.0):
        p = prog(t, tw - 0.16, tw + 0.16)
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
    k = shot_index(t)
    if k >= 5:
        frame = end_card(t)
    else:
        bg = video_bg(t)
        frame = Image.fromarray((bg * 255).astype(np.uint8)).convert("RGBA")
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        if k == 0:
            shot1(ov, t)
        elif k == 1:
            stat(ov, t, 1, "POTENCIA", 258, 311, "HP", 340, "+53 HP")
        elif k == 2:
            stat(ov, t, 2, "TORQUE", 580, 652, "Nm", 700, "+72 Nm")
        elif k == 3:
            shot4(ov, t)
        else:
            shot5(ov, t)
        frame.alpha_composite(ov)
    wipe(frame, t)
    frame.convert("RGB").save(os.path.join(out_dir, f"{i:04d}.png"), compress_level=1)
    return i


if __name__ == "__main__":
    shots_dir, logo, out_dir = sys.argv[1:4]
    os.makedirs(out_dir, exist_ok=True)
    only = os.environ.get("ONLY")
    idx = [int(x) for x in only.split(",")] if only else list(range(NFRAMES))
    with Pool(initializer=init, initargs=(shots_dir, logo)) as pool:
        for _ in pool.imap_unordered(render_frame, [(i, out_dir) for i in idx], chunksize=4):
            pass
    print("ok", len(idx))
