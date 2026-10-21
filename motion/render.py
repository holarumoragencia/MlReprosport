"""Motion graphic vertical (1080x1920) del logo ML ReproSport — estilo motorsport.

Uso:  python3 motion/render.py <logo.png> <carpeta_salida_frames>
Luego: ffmpeg -framerate 30 -i frames/%04d.png -c:v libx264 -crf 17 -pix_fmt yuv420p ml_reprosport_reel.mp4
"""
import math
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
FPS = 30
# Modo "fondo": si se define BG_FRAMES (carpeta con PNG 1080x1920 a 30 fps) se usa ese video como
# fondo, la entrada se ralentiza (SLOW) para acompañar su ritmo y el acelerón se sincroniza con su destello.
BG_FRAMES = os.environ.get("BG_FRAMES")
if BG_FRAMES:
    DUR = 6.9          # duración real del video
    SLOW = 1.6         # la entrada (hasta t_anim = SLOW_UNTIL) va 1.6x más lenta
    SLOW_UNTIL = 2.8
    REV_T = 3.32       # inicio del acelerón (t_anim) -> golpe en 5.5 s reales
    GLINTS = ((2.9, 0.6), (4.15, 0.7))
else:
    DUR = 8.0
    SLOW = 1.0
    SLOW_UNTIL = 0.0
    REV_T = 4.55
    GLINTS = ((3.0, 0.7), (6.2, 0.8))
NFRAMES = int(FPS * DUR)

# Geometría del logo (coordenadas del PNG original 1080x1080)
PIVOT = np.array([538.0, 482.0])      # centro de la aguja
TIP = np.array([729.0, 290.0])        # punta de la aguja
LOGO_CENTER = np.array([548.0, 555.0])
CANVAS_CENTER = np.array([540.0, 900.0])
BASE_SCALE = 1.14

# Momentos de impacto (segundos) e intensidad del sacudón
IMPACTS = [(0.80, 1.0), (1.95, 0.7), (2.12, 0.45), (2.30, 0.45), (REV_T + 0.5, 0.8)]

LAYERS = {}
BG = None


# ---------------------------------------------------------------- utilidades
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def prog(t, t0, t1):
    return clamp((t - t0) / (t1 - t0))


def ease_out_expo(x):
    return 1.0 if x >= 1 else 1 - 2 ** (-10 * x)


def ease_in_cubic(x):
    return x ** 3


def ease_out_back(x, s=2.2):
    x -= 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def smooth(x):
    return x * x * (3 - 2 * x)


def impact_env(t, k=7.0):
    v = 0.0
    for ti, amp in IMPACTS:
        if t >= ti:
            v += amp * math.exp(-(t - ti) * k)
    return v


# ---------------------------------------------------------------- preparación
def build_layers(path):
    src = np.asarray(Image.open(path).convert("RGB")).astype(np.float32) / 255.0
    hh, ww = src.shape[:2]
    Y, X = np.mgrid[0:hh, 0:ww].astype(np.float32)

    alpha = np.clip((src.max(2) - 0.03) / 0.22, 0, 1)

    red = (src[..., 0] > 0.47) & (src[..., 0] > src[..., 1] + 0.27)
    red_d = np.asarray(Image.fromarray((red * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7))) > 0

    pivot = (X - PIVOT[0]) ** 2 + (Y - PIVOT[1]) ** 2 < 34 ** 2

    d = TIP - PIVOT
    L = np.linalg.norm(d)
    u = d / L
    tt = ((X - PIVOT[0]) * u[0] + (Y - PIVOT[1]) * u[1]) / L
    perp = np.abs((X - PIVOT[0]) * -u[1] + (Y - PIVOT[1]) * u[0])
    needle = (tt > -0.05) & (tt < 1.04) & (perp < 15 * (1 - tt) + 6 * tt) & ~pivot

    gauge = (Y < 500) & ~needle & ~pivot
    ml = (Y >= 500) & (Y < 700) & ~pivot
    text = (Y >= 700) & (Y < 832)
    sport = text & red_d & (X > 520)
    repro = text & ~sport
    line = Y >= 832

    def mk(mask):
        a = alpha * mask
        rgba = np.dstack([src * a[..., None], a])
        return Image.fromarray((np.clip(rgba, 0, 1) * 255).astype(np.uint8), "RGBA")

    layers = {k: mk(m) for k, m in
              dict(gauge=gauge, needle=needle, pivot=pivot, ml=ml, repro=repro, sport=sport, line=line).items()}
    # ángulo polar (para el barrido del arco) en coords fuente
    phi = np.degrees(np.arctan2(Y - PIVOT[1], X - PIVOT[0]))
    phi = np.where(phi > 90, phi - 360, phi)
    layers["gauge_phi"] = phi
    layers["gauge_np"] = np.asarray(layers["gauge"]).astype(np.float32) / 255.0
    return layers


def build_background():
    """Fondo: rejilla diagonal de metal oscuro + resplandor rojo + viñeta (más grande para paralaje)."""
    bw, bh = W + 200, H + 200
    img = Image.new("RGB", (bw, bh), (6, 6, 8))
    dr = ImageDraw.Draw(img)
    slot_w, slot_h, gap_x, gap_y, skew = 120, 22, 34, 30, 14
    for row, y in enumerate(range(-40, bh + 40, slot_h + gap_y)):
        off = (row % 2) * (slot_w + gap_x) // 2
        for x in range(-200 + off, bw + 200, slot_w + gap_x):
            poly = [(x + skew, y), (x + slot_w + skew, y), (x + slot_w, y + slot_h), (x, y + slot_h)]
            dr.polygon(poly, fill=(2, 2, 3))
            dr.line([(x + skew, y), (x + slot_w + skew, y)], fill=(34, 34, 40), width=2)
    a = np.asarray(img).astype(np.float32) / 255.0
    Y, X = np.mgrid[0:bh, 0:bw].astype(np.float32)
    cx, cy = bw / 2, bh / 2 + 120
    r = np.sqrt(((X - cx) / bw) ** 2 + ((Y - cy) / (bh * 0.75)) ** 2)
    glow = np.exp(-(r ** 2) / 0.09)
    a = a * (0.35 + 1.1 * glow[..., None]) + glow[..., None] * np.array([0.16, 0.0, 0.01]) * 0.9
    vig = np.clip(1.25 - 1.3 * r, 0, 1) ** 1.4
    return np.clip(a * vig[..., None], 0, 1)


def init(path):
    global LAYERS, BG
    LAYERS = build_layers(path)
    BG = None if BG_FRAMES else build_background()
    if BG_FRAMES:
        global BG_DIM
        # oscurece el video de fondo alrededor del logo para que se lea bien
        Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
        r = np.sqrt(((X - W / 2) / W) ** 2 + ((Y - 900) / (H * 0.55)) ** 2)
        BG_DIM = (0.2 + 0.4 * np.clip(r / 0.9, 0, 1))[..., None]


# ---------------------------------------------------------------- transformaciones
def place(img, G, C, anchor, s=1.0, theta=0.0, t=(0.0, 0.0)):
    """Canvas q = C + G*(A + s*R(theta)(p-A) + t - P0). Devuelve imagen RGBA del canvas."""
    A = np.array(anchor, dtype=np.float64)
    c, sn = math.cos(-theta), math.sin(-theta)
    # p = A + R(-theta) * ((q - C)/G + P0 - t - A) / s
    k = 1.0 / (G * s)
    off = (-C / G + LOGO_CENTER - np.array(t) - A) / s
    a_, b_ = c * k, -sn * k
    d_, e_ = sn * k, c * k
    cx = A[0] + c * off[0] - sn * off[1]
    cy = A[1] + sn * off[0] + c * off[1]
    return img.transform((W, H), Image.AFFINE, (a_, b_, cx, d_, e_, cy), resample=Image.BICUBIC)


def over(dst, layer_img, opacity=1.0):
    l = np.asarray(layer_img).astype(np.float32) / 255.0
    a = l[..., 3:4] * opacity
    dst[:] = dst * (1 - a) + l[..., :3] * opacity
    return a[..., 0]


def add_layer(dst, layer_img, opacity=1.0):
    l = np.asarray(layer_img).astype(np.float32) / 255.0
    dst += l[..., :3] * opacity


# ---------------------------------------------------------------- efectos
def speed_streaks(t, intensity, rng_seed=7):
    img = Image.new("RGB", (W // 2, H // 2), (0, 0, 0))
    dr = ImageDraw.Draw(img)
    rng = np.random.default_rng(rng_seed)
    n = 70
    ys = rng.uniform(0, H // 2, n)
    lens = rng.uniform(60, 380, n)
    speeds = rng.uniform(900, 2600, n) / 2
    x0 = rng.uniform(0, 2000, n)
    bright = rng.uniform(0.15, 1.0, n)
    hot = rng.uniform(0, 1, n) < 0.35
    span = W // 2 + 800
    for i in range(n):
        x = span - ((x0[i] + speeds[i] * t) % span) - 200
        y = ys[i] + (x - W / 4) * -0.18
        b = bright[i] * intensity
        col = (int(255 * b), int(40 * b), int(30 * b)) if hot[i] else (int(150 * b), int(150 * b), int(165 * b))
        w = 2 if bright[i] > 0.7 else 1
        dr.line([(x, y), (x + lens[i], y - lens[i] * 0.18)], fill=col, width=w)
    img = img.filter(ImageFilter.GaussianBlur(1.2)).resize((W, H), Image.BILINEAR)
    return np.asarray(img).astype(np.float32) / 255.0


def particles(t):
    """Chispas de impacto + brasas ambientales, calculadas analíticamente por frame."""
    img = Image.new("RGB", (W, H), (0, 0, 0))
    dr = ImageDraw.Draw(img)
    rng = np.random.default_rng(11)
    bursts = [(0.80, (540, 960), 110, 1.0), (1.95, (790, 640), 50, 0.8), (REV_T + 0.5, (790, 640), 45, 0.7),
              (2.70, (540, 1250), 40, 0.6)]
    g = 1400.0
    for t0, (px, py), n, amp in bursts:
        ang = rng.uniform(0, 2 * math.pi, n)
        spd = rng.uniform(500, 1900, n)
        life = rng.uniform(0.35, 1.1, n)
        dt = t - t0
        if dt < 0:
            continue
        for i in range(n):
            if dt > life[i]:
                continue
            vx, vy = math.cos(ang[i]) * spd[i], math.sin(ang[i]) * spd[i] - 300
            drag = math.exp(-1.6 * dt)
            x = px + vx * (1 - drag) / 1.6
            y = py + vy * (1 - drag) / 1.6 + 0.5 * g * dt * dt
            cvx, cvy = vx * drag, vy * drag + g * dt
            f = (1 - dt / life[i]) * amp
            tail = 0.022
            col = (255, int(150 + 100 * f), int(60 + 120 * f * f))
            col = tuple(int(c * f) for c in col)
            dr.line([(x, y), (x - cvx * tail, y - cvy * tail)], fill=col, width=3 if i % 4 == 0 else 2)
    # brasas que suben
    m = 60
    ex = rng.uniform(0, W, m)
    sp = rng.uniform(60, 220, m)
    ph = rng.uniform(0, 30, m)
    sz = rng.uniform(1.5, 4.0, m)
    amb = prog(t, 2.0, 3.0)
    for i in range(m):
        y = H + 50 - ((ph[i] * 100 + sp[i] * t) % (H + 100))
        x = ex[i] + 30 * math.sin(t * 1.7 + ph[i])
        f = amb * (0.4 + 0.6 * (0.5 + 0.5 * math.sin(t * 6 + ph[i] * 3)))
        r = sz[i]
        dr.ellipse([x - r, y - r, x + r, y + r], fill=(int(255 * f), int(90 * f), int(30 * f)))
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    return np.asarray(img).astype(np.float32) / 255.0


def shockwave(t, t0=0.80, center=(540, 960)):
    dt = t - t0
    if dt < 0 or dt > 0.6:
        return None
    img = Image.new("RGB", (W // 2, H // 2), (0, 0, 0))
    dr = ImageDraw.Draw(img)
    r = (80 + 1300 * ease_out_expo(dt / 0.6)) / 2
    f = (1 - dt / 0.6) ** 1.5
    cx, cy = center[0] / 2, center[1] / 2
    dr.ellipse([cx - r, cy - r * 0.55, cx + r, cy + r * 0.55], outline=(int(255 * f), int(60 * f), int(40 * f)),
               width=max(1, int(10 * f)))
    dr.ellipse([cx - r * 0.8, cy - r * 0.44, cx + r * 0.8, cy + r * 0.44],
               outline=(int(200 * f), int(200 * f), int(210 * f)), width=max(1, int(4 * f)))
    img = img.filter(ImageFilter.GaussianBlur(3)).resize((W, H), Image.BILINEAR)
    return np.asarray(img).astype(np.float32) / 255.0


def livery_slashes(t):
    """Franjas diagonales tipo librea de competición que cruzan detrás del logo."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    p1 = ease_out_expo(prog(t, 2.35, 2.85))
    p2 = ease_out_expo(prog(t, 2.45, 2.95))
    if p1 <= 0:
        return None
    slope = -0.21

    def band(x_from, x_to, yc, thick, col):
        y = lambda x: yc + slope * (x - W / 2)
        dr.polygon([(x_from, y(x_from) - thick / 2), (x_to, y(x_to) - thick / 2),
                    (x_to, y(x_to) + thick / 2), (x_from, y(x_from) + thick / 2)], fill=col)

    f1 = -100 + p1 * (W + 300)
    band(-100, f1, 1290, 70, (200, 8, 18, 140))
    f2 = W + 100 - p2 * (W + 300)
    band(f2, W + 100, 1345, 10, (235, 235, 240, 170))
    p3 = ease_out_expo(prog(t, 2.5, 3.0))
    band(W + 100 - p3 * (W + 300), W + 100, 520, 14, (220, 20, 25, 170))
    band(-100, -100 + p3 * (W + 300), 548, 4, (235, 235, 240, 140))
    return img


# ---------------------------------------------------------------- frame
def anim_time(tr):
    """Tiempo real -> tiempo de animación (entrada ralentizada en modo fondo)."""
    lim = SLOW_UNTIL * SLOW
    return tr / SLOW if tr < lim else SLOW_UNTIL + (tr - lim)


def render(i):
    t = anim_time(i / FPS)
    t_end = anim_time(DUR)
    L = LAYERS
    rng = np.random.default_rng(1000 + i)

    shake_amp = impact_env(t, 9.0)
    shake = rng.normal(0, 1, 2) * 26 * shake_amp
    zoom_hold = 1.0 + 0.045 * smooth(prog(t, 2.6, t_end))
    G = BASE_SCALE * zoom_hold * (1 + 0.03 * impact_env(t, 12.0))
    C = CANVAS_CENTER + shake

    # --- fondo
    if BG_FRAMES:
        bg = np.asarray(Image.open(os.path.join(BG_FRAMES, f"{i + 1:04d}.png")).convert("RGB")).astype(np.float32) / 255
        bg = bg * BG_DIM
    else:
        par = int(100 + 40 * math.sin(t * 0.6)), int(100 - t * 9)
        bg = BG[par[1]:par[1] + H, par[0]:par[0] + W].copy()
    bg_on = smooth(prog(t, 0.55, 1.1))
    pulse = 1 + 0.25 * math.sin(t * 5.0) * prog(t, 2.6, 3.2) + 0.6 * impact_env(t, 5)
    frame = bg * (0.08 + 0.92 * bg_on) * pulse

    streak_int = 1.0 * (1 - prog(t, 0.8, 1.6)) + 0.45 + 0.9 * impact_env(t, 4)
    frame += speed_streaks(t, min(streak_int, 1.4)) * (0.6 if BG_FRAMES else 0.9)

    sw = shockwave(t)
    if sw is not None:
        frame += sw

    sl = livery_slashes(t)
    if sl is not None:
        over(frame, sl)

    # --- logo
    logo = np.zeros((H, W, 3), np.float32)
    logo_a = np.zeros((H, W), np.float32)

    def comp(img, op=1.0):
        nonlocal logo_a
        a = over(logo, img, op)
        logo_a = logo_a * (1 - a) + a

    # Arco del velocímetro: barrido angular con borde incandescente
    pg = prog(t, 0.95, 1.65)
    if pg > 0:
        T = -200 + 215 * ease_out_expo(pg) if pg < 1 else 999
        gnp = L["gauge_np"]
        m = np.clip((T - L["gauge_phi"]) / 6.0, 0, 1)
        edge = np.clip(1 - np.abs(L["gauge_phi"] - T) / 7.0, 0, 1) * (pg < 1)
        rgb = gnp[..., :3] * m[..., None] + edge[..., None] * gnp[..., 3:4] * np.array([1.0, 0.75, 0.6])
        a = np.clip(gnp[..., 3] * np.maximum(m, edge), 0, 1)
        gimg = Image.fromarray((np.clip(np.dstack([np.minimum(rgb, a[..., None]), a]), 0, 1) * 255).astype(np.uint8))
        comp(place(gimg, G, C, LOGO_CENTER))

    # Aguja: barrido desde la izquierda, golpe al corte y rebote; "acelerón" en 5s
    if t >= 0.95:
        p = prog(t, 1.05, 1.95)
        start, peak = -127.0, 46.0
        if t < 1.95:
            ang = start + (peak - start) * ease_in_cubic(p) ** 0.7
        else:
            dt = t - 1.95
            ang = peak * math.exp(-dt * 5) * math.cos(dt * 22)
        # segundo acelerón
        if t >= REV_T:
            dt = t - REV_T
            if dt < 0.25:
                ang = -35 * smooth(dt / 0.25) + ang * (1 - smooth(dt / 0.25))
            elif dt < 0.5:
                ang = -35 + 81 * ease_in_cubic((dt - 0.25) / 0.25)
            else:
                d2 = dt - 0.5
                ang = 46 * math.exp(-d2 * 5) * math.cos(d2 * 22)
        ang += rng.normal(0, 1.2) * (prog(t, 1.9, 2.0) * (1 - prog(t, 2.5, 2.8)) + 0.3)
        op = smooth(prog(t, 0.95, 1.1))
        comp(place(L["needle"], G, C, PIVOT, theta=math.radians(ang)), op)

    # Pivote
    pp = prog(t, 0.9, 1.15)
    if pp > 0:
        comp(place(L["pivot"], G, C, PIVOT, s=max(0.01, ease_out_back(pp))))

    # ML: entra desde la cámara con desenfoque de zoom y golpe
    pm = prog(t, 0.35, 0.80)
    if pm > 0:
        if pm < 1:
            n = 7
            acc = np.zeros((H, W, 4), np.float32)
            for k in range(n):
                q = clamp(pm - k * 0.035)
                s = 1 + 5.5 * (1 - ease_in_cubic(q) ** 0.6) if q < 1 else 1.0
                im = np.asarray(place(L["ml"], G, C, (548, 590), s=s)).astype(np.float32) / 255.0
                acc += im
            acc /= n
            op = smooth(clamp(pm * 2.5))
            img = Image.fromarray((np.clip(acc, 0, 1) * 255).astype(np.uint8))
            comp(img, op)
        else:
            comp(place(L["ml"], G, C, (548, 590)))

    # REPRO desde la izquierda, SPORT desde la derecha (con desenfoque de movimiento)
    def slide(layer, t0, t1, fromx):
        p = prog(t, t0, t1)
        if p <= 0:
            return
        n = 6 if p < 1 else 1
        acc = np.zeros((H, W, 4), np.float32)
        for k in range(n):
            q = clamp(p - k * 0.03)
            x = fromx * (1 - ease_out_expo(q))
            acc += np.asarray(place(layer, G, C, LOGO_CENTER, t=(x, 0))).astype(np.float32) / 255.0
        acc /= n
        comp(Image.fromarray((np.clip(acc, 0, 1) * 255).astype(np.uint8)))

    slide(L["repro"], 1.85, 2.35, -1100)
    slide(L["sport"], 2.02, 2.52, 1100)

    # Línea inferior: se abre desde el centro
    pl = ease_out_expo(prog(t, 2.45, 2.95))
    if pl > 0:
        img = place(L["line"], G, C, (548, 849), s=1.0)
        arr = np.asarray(img).astype(np.float32) / 255.0
        half = pl * 520 * G
        xs = np.arange(W, dtype=np.float32)
        m = np.clip((half - np.abs(xs - C[0])) / 10, 0, 1)
        arr = arr * m[None, :, None]
        a = arr[..., 3:4]
        logo[:] = logo * (1 - a) + arr[..., :3]
        logo_a = logo_a * (1 - a[..., 0]) + a[..., 0]

    # Destello de luz que barre el cromo
    for ts, dur in GLINTS:
        pgl = prog(t, ts, ts + dur)
        if 0 < pgl < 1:
            Yg, Xg = np.ogrid[0:H, 0:W]
            pos = -500 + pgl * (W + 1400)
            band = np.exp(-(((Xg + (Yg - 900) * 0.45) - pos) / 60.0) ** 2)
            logo += (band * logo_a)[..., None] * np.array([1.0, 0.95, 0.9]) * 0.75

    # Bloom rojo
    small = Image.fromarray((np.clip(logo, 0, 1) * 255).astype(np.uint8)).resize((W // 4, H // 4), Image.BILINEAR)
    bloom = np.asarray(small.filter(ImageFilter.GaussianBlur(10)).resize((W, H), Image.BILINEAR)).astype(np.float32) / 255
    bloom_amt = 0.55 + 0.25 * math.sin(t * 5.0) * prog(t, 2.6, 3.2) + 0.9 * impact_env(t, 5)

    if BG_FRAMES:
        # sombra difusa detrás del logo para separarlo del fondo cromado
        sa = Image.fromarray((logo_a * 255).astype(np.uint8)).resize((W // 4, H // 4), Image.BILINEAR)
        sa = np.asarray(sa.filter(ImageFilter.GaussianBlur(8)).resize((W, H), Image.BILINEAR)).astype(np.float32) / 255
        frame *= 1 - np.clip(sa * 1.6, 0, 0.85)[..., None]
    frame = frame * (1 - logo_a[..., None]) + logo
    frame += bloom * np.array([1.0, 0.35, 0.3]) * bloom_amt

    frame += particles(t)

    # Flash blanco en impactos
    fl = 0.0
    for ti, amp in IMPACTS:
        if t >= ti:
            fl += amp ** 2 * math.exp(-(t - ti) * 22)
    fl += 0.8 * math.exp(-((t - 0.3) / 0.04) ** 2)
    frame += fl * np.array([0.32, 0.24, 0.22])

    # Aberración cromática en impactos
    ca = int(round(14 * impact_env(t, 10)))
    if ca > 0:
        frame[..., 0] = np.roll(frame[..., 0], -ca, axis=1)
        frame[..., 2] = np.roll(frame[..., 2], ca, axis=1)

    # Fade-in inicial y tono
    frame *= smooth(prog(t, 0.0, 0.15))
    frame = 1 - np.exp(-frame * 1.25)  # tonemap suave
    out = Image.fromarray((np.clip(frame, 0, 1) * 255).astype(np.uint8))
    return out


def work(i):
    render(i).save(os.path.join(OUT, f"{i:04d}.png"), compress_level=1)
    return i


if __name__ == "__main__":
    logo_path, OUT = sys.argv[1], sys.argv[2]
    os.makedirs(OUT, exist_ok=True)
    only = [int(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else range(NFRAMES)
    with Pool(os.cpu_count(), initializer=init, initargs=(logo_path,)) as pool:
        for _ in pool.imap_unordered(work, only):
            pass
else:
    OUT = "."
