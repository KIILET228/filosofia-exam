#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сборка учебного анимированного видео по курсу "Основы философии".
Слайды - PIL, анимация и монтаж - ffmpeg, озвучка - edge-tts (по фразам).
"""
import os, sys, re, json, math, hashlib, subprocess, asyncio, argparse, wave

from PIL import Image, ImageDraw, ImageFont
import numpy as np
import edge_tts

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, "work")
SEG = os.path.join(WORK, "seg")
TTS = os.path.join(WORK, "tts")
OUTDIR = os.path.join(ROOT, "out")
for d in (WORK, SEG, TTS, OUTDIR):
    os.makedirs(d, exist_ok=True)

W, H, FPS = 1920, 1080, 24
VOICE = "ru-RU-SvetlanaNeural"
RATE = "-6%"
SR = 44100
GAP = 0.30

FONT_DIR = "/usr/share/fonts/truetype/liberation"
FB = os.path.join(FONT_DIR, "LiberationSans-Bold.ttf")
FR = os.path.join(FONT_DIR, "LiberationSans-Regular.ttf")
if not os.path.exists(FB):
    FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

ACCENTS = ["#38BDF8", "#A78BFA", "#FBBF24", "#34D399", "#FB7185", "#F472B6"]

# ----------------------------------------------------------------------------- util
def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

def font(path, size):
    return ImageFont.truetype(path, size)

def wrap(draw, text, fnt, maxw):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines

# ----------------------------------------------------------------------------- background
def make_background(accent, path):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    top = np.array([9, 14, 26], dtype=np.float32)
    bot = np.array([17, 24, 42], dtype=np.float32)
    t = (yy / H)[..., None]
    img = top * (1 - t) + bot * t
    ar, ag, ab = hex2rgb(accent)
    for (cx, cy, rad, amp, col) in [
        (W * 0.82, H * 0.10, W * 0.62, 0.20, (ar, ag, ab)),
        (W * 0.08, H * 0.92, W * 0.55, 0.13, (124, 58, 237)),
    ]:
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / rad
        g = np.clip(1 - d, 0, 1) ** 2.2
        for k in range(3):
            img[..., k] += g * amp * col[k]
    d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    vig = np.clip(1 - 0.55 * np.clip(d - 0.35, 0, 2) ** 1.5, 0.25, 1)
    img *= vig[..., None]
    rng = np.random.default_rng(7)
    img += rng.normal(0, 1.4, (H, W, 1))
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(ov)
    for r in (520, 660, 800):
        d2.arc([W - 260 - r, -r + 120, W - 260 + r, r + 120], 0, 360,
               fill=(ar, ag, ab, 14), width=2)
    im = Image.alpha_composite(im, ov)
    im.convert("RGB").save(path, quality=95)
    return path

def make_glow(color, path, size=1300):
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    c = size / 2
    d = np.sqrt((xx - c) ** 2 + (yy - c) ** 2) / (size / 2)
    a = np.clip(1 - d, 0, 1) ** 2.4
    r, g, b = hex2rgb(color)
    arr = np.zeros((size, size, 4), dtype=np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = r, g, b
    arr[..., 3] = (a * 255 * 0.30).astype(np.uint8)
    Image.fromarray(arr, "RGBA").save(path)

# ----------------------------------------------------------------------------- slide layout
def text_block(text, fnt, accent, indent_bullet=True, color=(203, 213, 225), maxw=1450,
               bar=False, color_rest=None):
    """Блок текста. Строки через \\n: первая — основной шрифт, следующие — мельче и акцентом."""
    tmp = Image.new("RGBA", (10, 10))
    d = ImageDraw.Draw(tmp)
    paras = text.split("\n")
    segs = []
    pad = 40 if bar else (46 if indent_bullet else 0)
    for i, p in enumerate(paras):
        if i == 0:
            f2 = fnt
            c = color
        else:
            f2 = font(FB, int(fnt.size * 0.70))
            c = color_rest or hex2rgb(accent)
        for ln in wrap(d, p, f2, maxw - pad):
            segs.append((ln, f2, c, pad))
    lh0 = int(fnt.size * 1.30)
    heights = [int(f2.size * 1.34) for (_, f2, _, _) in segs]
    tw = max(int(d.textlength(ln, font=f2)) + ind for (ln, f2, _, ind) in segs)
    h = sum(heights) + 8
    img = Image.new("RGBA", (tw + 8, h), (0, 0, 0, 0))
    dd = ImageDraw.Draw(img)
    if bar:
        dd.rounded_rectangle([0, 6, 5, h - 10], radius=3, fill=hex2rgb(accent) + (200,))
    if indent_bullet:
        r = 7
        cy = lh0 // 2
        dd.rounded_rectangle([2, cy - r, 2 + 2 * r, cy + r], radius=r,
                             fill=hex2rgb(accent) + (235,))
    y = 0
    for (ln, f2, c, ind), hh in zip(segs, heights):
        dd.text((ind + 2, y + 3), ln, font=f2, fill=(0, 0, 0, 160))
        dd.text((ind, y), ln, font=f2, fill=c + (255,))
        y += hh
    return img


def term_block(text, accent, maxw=1500):
    """Термин крупно, определение под ним."""
    tmp = Image.new("RGBA", (10, 10))
    d = ImageDraw.Draw(tmp)
    term, sep, definition = text.partition(" — ")
    if not sep:
        term, definition = text, ""
    ft = font(FB, 58)
    fd = font(FR, 41)
    tl = wrap(d, term, ft, maxw)
    dl = wrap(d, definition, fd, maxw) if definition else []
    tw = max([int(d.textlength(l, font=ft)) for l in tl] + [0])
    dw = max([int(d.textlength(l, font=fd)) for l in dl] + [0])
    w = max(tw, dw) + 8
    lh_t = int(58 * 1.20)
    lh_d = int(41 * 1.32)
    h = lh_t * len(tl) + 10 + lh_d * len(dl) + 8
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dd = ImageDraw.Draw(img)
    y = 0
    for l in tl:
        dd.text((2, y + 3), l, font=ft, fill=(0, 0, 0, 150))
        dd.text((0, y), l, font=ft, fill=hex2rgb(accent) + (255,))
        y += lh_t
    y += 10
    for l in dl:
        dd.text((2, y + 3), l, font=fd, fill=(0, 0, 0, 150))
        dd.text((0, y), l, font=fd, fill=(226, 232, 240, 255))
        y += lh_d
    return img


def build_slide(idx, slide, accent, bg_path):
    style = slide.get("style", "content")
    im = Image.open(bg_path).convert("RGB")
    d = ImageDraw.Draw(im, "RGBA")

    kick = slide.get("kicker", "")
    section = slide.get("section", "")
    if kick:
        f = font(FB, 30)
        txt = kick.upper()
        d.text((132, 78), txt, font=f, fill=hex2rgb(accent) + (255,))
        tw = d.textlength(txt, font=f)
        d.rounded_rectangle([126, 70, 132 + tw + 22, 120], radius=6,
                            outline=hex2rgb(accent) + (110,), width=2)
    if section:
        f = font(FR, 26)
        tw = d.textlength(section, font=f)
        d.text((W - 132 - tw, 84), section, font=f, fill=(120, 140, 165, 255))

    f = font(FR, 24)
    d.text((132, H - 62), "Основы философии  ·  подготовка к экзамену", font=f,
           fill=(100, 118, 142, 255))
    num = slide.get("num", "")
    if num:
        f2 = font(FB, 26)
        tw = d.textlength(str(num), font=f2)
        d.text((W - 132 - tw, H - 66), str(num), font=f2, fill=(120, 140, 165, 255))
    d.rectangle([0, H - 8, W, H], fill=(255, 255, 255, 26))

    beats = [b for b in slide.get("beats", []) if b.get("line")]
    out = []

    if style in ("cover", "section"):
        title = slide.get("title", "")
        big = slide.get("big", "")
        fsize = 92 if style == "cover" else 100
        ft = font(FB, fsize)
        lines = wrap(d, title, ft, 1540)
        lh = int(fsize * 1.16)
        total = len(lines) * lh
        y0 = H // 2 - total // 2 + (30 if style == "cover" else 0)
        if big:
            fb = font(FB, 260)
            s = str(big)
            tw = d.textlength(s, font=fb)
            d.text(((W - tw) / 2 + 4, y0 - 320 + 4), s, font=fb, fill=(0, 0, 0, 80))
            d.text(((W - tw) / 2, y0 - 320), s, font=fb, fill=hex2rgb(accent) + (46,))
        for i, l in enumerate(lines):
            tw = d.textlength(l, font=ft)
            d.text(((W - tw) / 2 + 3, y0 + i * lh + 4), l, font=ft, fill=(0, 0, 0, 150))
            d.text(((W - tw) / 2, y0 + i * lh), l, font=ft, fill=(241, 245, 249, 255))
        yb = y0 + total + 28
        d.rounded_rectangle([W / 2 - 70, yb, W / 2 + 70, yb + 6], radius=3,
                            fill=hex2rgb(accent) + (255,))
        sub = slide.get("subtitle", "")
        if sub:
            fs = font(FR, 38)
            slines = wrap(d, sub, fs, 1360)
            y = yb + 44
            for l in slines:
                tw = d.textlength(l, font=fs)
                d.text(((W - tw) / 2, y), l, font=fs, fill=(158, 176, 198, 255))
                y += int(38 * 1.36)
        base = os.path.join(WORK, f"base_{idx:03d}.png")
        im.save(base)
        return base, []

    title = slide.get("title", "")
    ft = font(FB, 62)
    tlines = wrap(d, title, ft, 1560)
    ty = 158
    for i, l in enumerate(tlines):
        d.text((132, ty + i * 74), l, font=ft, fill=(241, 245, 249, 255))
    ty += len(tlines) * 74 + 12
    d.rounded_rectangle([134, ty, 134 + 96, ty + 6], radius=3, fill=hex2rgb(accent) + (255,))
    top = ty + 50

    avail = (H - 110) - top
    is_q = style == "quote"

    if style == "term":
        gap = 54
        trial = [(term_block(b["line"], accent), b) for b in beats]
        total = sum(blk.height for blk, _ in trial) + gap * (len(trial) - 1)
        y = top + max(0, (avail - total)) * 0.30
        for k, (blk, b) in enumerate(trial):
            p = os.path.join(WORK, f"beat_{idx:03d}_{k}.png")
            blk.save(p)
            out.append((p, 132, int(y), k))
            y += blk.height + gap
        base = os.path.join(WORK, f"base_{idx:03d}.png")
        im.save(base)
        return base, out

    sizes = [46, 44, 42, 40, 38, 36, 34, 32, 30]
    chosen = None
    for s in sizes:
        f = font(FB if is_q else FR, s)
        trial, total = [], 0
        for b in beats:
            col = (241, 245, 249) if is_q else (203, 213, 225)
            blk = text_block(b["line"], f, accent, indent_bullet=not is_q,
                             color=col, maxw=1520, bar=is_q)
            trial.append((blk, b))
            total += blk.height + (42 if is_q else 30)
        if total <= avail or s == sizes[-1]:
            chosen = (trial, total)
            break
    trial, total = chosen
    gap = 42 if is_q else 30
    y = top + max(0, (avail - total)) * 0.34
    for k, (blk, b) in enumerate(trial):
        p = os.path.join(WORK, f"beat_{idx:03d}_{k}.png")
        blk.save(p)
        out.append((p, 132, int(y), k))
        y += blk.height + gap

    footer = slide.get("footer", "")
    if footer:
        f = font(FB, 29)
        d.rounded_rectangle([132, H - 142, W - 132, H - 94], radius=8,
                            fill=hex2rgb(accent) + (26,),
                            outline=hex2rgb(accent) + (90,), width=2)
        d.text((158, H - 133), footer, font=f, fill=hex2rgb(accent) + (255,))

    base = os.path.join(WORK, f"base_{idx:03d}.png")
    im.save(base)
    return base, out

# ----------------------------------------------------------------------------- tts
def gtts_fallback(text, out_mp3):
    sys.path.insert(0, os.path.join(ROOT, "pylibs"))
    from gtts import gTTS
    for _ in range(3):
        try:
            gTTS(text, lang="ru").save(out_mp3)
            if os.path.getsize(out_mp3) > 800:
                open(out_mp3 + ".gt", "w").write("gtts")
                return True
        except Exception as e:
            print("      gtts:", type(e).__name__, flush=True)
    return False

async def tts_one(text, out_mp3):
    for attempt in range(5):
        try:
            c = edge_tts.Communicate(text, VOICE, rate=RATE)
            n = 0
            with open(out_mp3, "wb") as f:
                async for ch in c.stream():
                    if ch["type"] == "audio":
                        f.write(ch["data"])
                        n += len(ch["data"])
            if n > 800:
                if os.path.exists(out_mp3 + ".gt"):
                    os.remove(out_mp3 + ".gt")
                return
        except Exception as e:
            print("      tts:", type(e).__name__, flush=True)
        await asyncio.sleep(0.5 + attempt * 0.8)
    print("      -> fallback gtts", flush=True)
    ok = await asyncio.to_thread(gtts_fallback, text, out_mp3)
    if not ok:
        raise RuntimeError("TTS failed: " + text[:60])

async def prepare_all(texts, conc=8):
    sem = asyncio.Semaphore(conc)
    todo = []
    for t in texts:
        h = hashlib.md5((VOICE + RATE + t).encode()).hexdigest()[:16]
        mp3 = os.path.join(TTS, h + ".mp3")
        if not (os.path.exists(mp3) and os.path.getsize(mp3) > 800) or os.path.exists(mp3 + ".gt"):
            todo.append((t, mp3))
    print(f"  озвучка: {len(todo)} новых фраз из {len(set(texts))}", flush=True)
    async def one(t, mp3):
        async with sem:
            await tts_one(t, mp3)
    await asyncio.gather(*[one(t, p) for t, p in todo])
    # дожим «сбойных» фраз: пробуем вернуть основной голос
    bad = [(t, p) for t, p in todo if os.path.exists(p + ".gt")]
    for t, mp3 in bad:
        for attempt in range(14):
            try:
                c = edge_tts.Communicate(t, VOICE, rate=RATE)
                n = 0
                tmp = mp3 + ".tmp"
                with open(tmp, "wb") as f:
                    async for ch in c.stream():
                        if ch["type"] == "audio":
                            f.write(ch["data"])
                            n += len(ch["data"])
                if n > 800:
                    os.replace(tmp, mp3)
                    os.remove(mp3 + ".gt")
                    print("  основной голос восстановлен", flush=True)
                    break
            except Exception:
                pass
            await asyncio.sleep(2 + attempt * 0.6)
    left = [t for t in set(texts) if os.path.exists(
        os.path.join(TTS, hashlib.md5((VOICE + RATE + t).encode()).hexdigest()[:16] + ".mp3.gt"))]
    print(f"  фраз с резервным голосом: {len(left)}", flush=True)

def beat_wav(text):
    h = hashlib.md5((VOICE + RATE + text).encode()).hexdigest()[:16]
    mp3 = os.path.join(TTS, h + ".mp3")
    wv = os.path.join(TTS, h + ".wav")
    if not (os.path.exists(mp3) and os.path.getsize(mp3) > 800):
        asyncio.run(tts_one(text, mp3))
    if not (os.path.exists(wv) and os.path.getsize(wv) > 1000):
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                        "-i", mp3, "-ar", str(SR), "-ac", "1", wv], check=True)
    return wv

def read_wav(p):
    with wave.open(p, "rb") as w:
        assert w.getframerate() == SR
        n = w.getnframes()
        data = np.frombuffer(w.readframes(n), dtype=np.int16)
    return data

def slide_audio(idx, slide):
    beats = slide.get("beats", [])
    says = [(b.get("say") or "").strip() for b in beats]
    if not any(says):
        says = [(slide.get("title") or "").strip()] + [""] * (len(beats) - 1)
    parts, times, t = [], [], 0.0
    sil = np.zeros(int(GAP * SR), dtype=np.int16)
    for s in says:
        if not s:
            times.append(None)
            continue
        data = read_wav(beat_wav(s))
        if parts:
            parts.append(sil)
            t += GAP
        times.append(t)
        parts.append(data)
        t += len(data) / SR
    full = np.concatenate(parts) if parts else np.zeros(SR, dtype=np.int16)
    out = os.path.join(WORK, f"audio_{idx:03d}.wav")
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(full.tobytes())
    return out, times, len(full) / SR

# ----------------------------------------------------------------------------- segment
def build_segment(idx, base, blocks, times, wav, dur, gstart, gtotal):
    lead = 0.55
    off = gstart * FPS
    tot = max(1.0, gtotal * FPS)
    zmax = 0.05
    inputs = ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", base]
    for (p, x, y, k) in blocks:
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", p]
    glow1 = os.path.join(WORK, "glow_a.png")
    glow2 = os.path.join(WORK, "glow_b.png")
    gb = 1 + len(blocks)
    inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", glow1,
               "-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", glow2]
    inputs += ["-i", wav]
    aidx = gb + 2

    zexpr = f"min(1+{zmax}*((on+{off:.0f})/{tot:.0f}),1+{zmax})"
    fc = [f"[0:v]scale=2112:1188,zoompan=z='{zexpr}':x='iw/2-(iw/zoom/2)'"
          f":y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},format=yuv420p[bg0]",
          f"[{gb}:v]format=rgba[g1]",
          f"[{gb+1}:v]format=rgba[g2]",
          "[bg0][g1]overlay=x='-260+300*sin((t+%.1f)/23)':y='-220+160*cos((t+%.1f)/29)'[v1]"
          % (gstart, gstart),
          "[v1][g2]overlay=x='W-w+240+220*cos((t+%.1f)/27)':y='H-h+180+140*sin((t+%.1f)/21)'[v2]"
          % (gstart, gstart),
          f"[v2]drawbox=x=0:y={H-8}:w='min(iw,({gstart:.3f}+t)*{W}/{max(1.0,gtotal):.3f})':h=8:"
          f"color=0x38BDF8@0.9:t=fill[v3]"]
    cur = "v3"
    for i, (p, x, y, k) in enumerate(blocks):
        t0 = lead + (times[i] if times[i] is not None else 0.0)
        fc.append(f"[{1+i}:v]format=rgba,fade=t=in:st={t0:.3f}:d=0.6:alpha=1[b{i}]")
        fc.append(f"[{cur}][b{i}]overlay=x={x}:y='{y}-24*(1-min(1,max(0,(t-{t0:.3f})/0.6)))'[o{i}]")
        cur = f"o{i}"
    fc.append(f"[{cur}]format=yuv420p[vout]")
    fc.append(f"[{aidx}:a]adelay={int(lead*1000)}|{int(lead*1000)},apad=pad_dur=1.0,"
              f"atrim=0:{dur:.3f},aresample=44100,aformat=channel_layouts=stereo[aout]")

    out = os.path.join(SEG, f"s{idx:03d}.mp4")
    cmd = (["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + inputs + [
        "-filter_complex", ";".join(fc),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "superfast", "-crf", "21", "-threads", "2",
        "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", "48",
        "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
        "-t", f"{dur:.3f}", "-movflags", "+faststart", out])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-2500:])
        raise RuntimeError("ffmpeg segment failed " + str(idx))
    return out

# ----------------------------------------------------------------------------- music
def make_music(path, total, sr=SR):
    rng = np.random.default_rng(3)
    chords = [[220.00, 261.63, 329.63], [174.61, 220.00, 261.63],
              [196.00, 261.63, 329.63], [196.00, 246.94, 293.66]]
    bar = 7.5
    n_total = int(total * sr) + sr
    buf = np.zeros(n_total, dtype=np.float32)
    t = np.arange(int(bar * sr)) / sr
    env = np.clip(np.minimum(1, t / 2.4) * np.minimum(1, (bar - t) / 2.4), 0, 1) ** 1.4
    pos, ci = 0, 0
    while pos < n_total:
        ch = chords[ci % 4]
        seg = np.zeros(len(t), dtype=np.float32)
        for f0 in ch:
            for h, a in ((1, 1.0), (2, 0.30), (3, 0.12), (4, 0.05)):
                seg += a * np.sin(2 * np.pi * f0 * h * t + rng.uniform(0, 6.28))
        seg = seg / 4.0 * env
        end = min(pos + len(seg), n_total)
        buf[pos:end] += seg[:end - pos]
        pos += int(bar * sr)
        ci += 1
    for delay, g in ((0.37, 0.30), (0.71, 0.18), (1.13, 0.10)):
        d = int(delay * sr)
        buf[d:] += g * buf[:-d].copy()
    buf = np.convolve(buf, np.ones(9, dtype=np.float32) / 9, mode="same").astype(np.float32)
    buf /= max(1e-6, np.max(np.abs(buf)))
    fade = int(4 * sr)
    buf[:fade] *= np.linspace(0, 1, fade) ** 2
    buf[-fade:] *= np.linspace(1, 0, fade) ** 2
    st = np.stack([buf, np.roll(buf, 137)], axis=1)
    pcm = (np.clip(st, -1, 1) * 32767 * 0.9).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(pcm.tobytes())

# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--no-final", action="store_true")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()

    sys.path.insert(0, ROOT)
    import content
    slides = content.SLIDES
    if args.limit:
        slides = slides[args.start:args.start + args.limit]
    print(f"Слайдов: {len(slides)}", flush=True)

    for i, a in enumerate(ACCENTS):
        make_background(a, os.path.join(WORK, f"bg_{i}.png"))
    make_glow(ACCENTS[0], os.path.join(WORK, "glow_a.png"))
    make_glow("#7C3AED", os.path.join(WORK, "glow_b.png"))

    all_texts = []
    for s in slides:
        beats = s.get("beats", [])
        says = [(b.get("say") or "").strip() for b in beats]
        if not any(says):
            says = [(s.get("title") or "").strip()]
        all_texts += [x for x in says if x]
    asyncio.run(prepare_all(all_texts))

    meta = []
    for i, s in enumerate(slides):
        wav, times, adur = slide_audio(i, s)
        meta.append({"wav": wav, "times": times, "adur": adur})
        print(f"  [{i+1}/{len(slides)}] {s.get('title','')[:50]:<52} {adur:6.1f} c", flush=True)

    durs = []
    for m in meta:
        tail = 1.5 if m["adur"] > 6 else 1.1
        durs.append(0.55 + m["adur"] + tail)
    gtotal = sum(durs)
    print(f"Общая длительность: {gtotal/60:.1f} мин", flush=True)

    g = 0.0
    timeline = []
    jobs = []
    for i, (s, m) in enumerate(zip(slides, meta)):
        ai = s.get("accent", 0) % len(ACCENTS)
        base, blocks = build_slide(i, s, ACCENTS[ai], os.path.join(WORK, f"bg_{ai}.png"))
        jobs.append((i, base, blocks, m["times"], m["wav"], durs[i], g))
        timeline.append({
            "idx": i, "start": round(g, 3), "dur": round(durs[i], 3),
            "title": s.get("title", ""), "kicker": s.get("kicker", ""),
            "style": s.get("style", "content"),
            "beats": [{"t": round(0.55 + (m["times"][k] or 0.0), 3), "line": b.get("line", "")}
                      for k, b in enumerate(s.get("beats", []))],
        })
        g += durs[i]
    json.dump(timeline, open(os.path.join(WORK, "timeline.json"), "w",
                             encoding="utf-8"), ensure_ascii=False, indent=1)

    from concurrent.futures import ThreadPoolExecutor
    import threading
    lock = threading.Lock()
    done = [0]
    workers = max(1, min(3, (os.cpu_count() or 2) // 2))
    print(f"  рендер: {len(jobs)} слайдов, {workers} параллельно", flush=True)

    def run(job):
        i, base, blocks, times, wav, dur, gs = job
        seg = os.path.join(SEG, f"s{i:03d}.mp4")
        if args.resume and os.path.exists(seg) and os.path.getsize(seg) > 10000:
            out = seg
        else:
            out = build_segment(i, base, blocks, times, wav, dur, gs, gtotal)
        with lock:
            done[0] += 1
            if done[0] % 5 == 0:
                print(f"  видео {done[0]}/{len(jobs)}", flush=True)
        return out

    with ThreadPoolExecutor(max_workers=workers) as ex:
        files = list(ex.map(run, jobs))

    lst = os.path.join(WORK, "list.txt")
    with open(lst, "w", encoding="utf-8") as fh:
        for f in files:
            fh.write(f"file '{f}'\n")
    raw = os.path.join(WORK, "video_raw.mp4")
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", raw], check=True)
    if args.no_final:
        print("RAW:", raw)
        return

    music = os.path.join(WORK, "music.wav")
    make_music(music, audio_dur(raw))
    final = os.path.join(OUTDIR, "Основы_философии_полный_курс.mp4")
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", raw, "-i", music,
                    "-filter_complex",
                    "[1:a]volume=0.11,afade=t=in:st=0:d=4[m];"
                    "[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]",
                    "-map", "0:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", final], check=True)
    print("ГОТОВО:", final)

def audio_dur(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", path], capture_output=True, text=True)
    return float(r.stdout.strip())

if __name__ == "__main__":
    main()
