#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Финальная сборка: музыка + лимитер, затем субтитры и главы."""
import os, sys, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, "work")
OUT = os.path.join(ROOT, "out")

raw = os.path.join(WORK, "video_raw.mp4")
music = os.path.join(WORK, "music.wav")
final = os.path.join(OUT, "Основы_философии_полный_курс.mp4")

dur = build.audio_dur(raw)
print(f"длительность: {dur/60:.1f} мин")
if not os.path.exists(music):
    build.make_music(music, dur)
    print("музыка готова")
else:
    if abs(build.audio_dur(music) - dur) > 2:
        build.make_music(music, dur)
        print("музыка пересоздана")

subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", raw, "-i", music,
                "-filter_complex",
                "[1:a]volume=0.10,afade=t=in:st=0:d=5[m];"
                "[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                "alimiter=limit=0.95:level=false[a]",
                "-map", "0:v", "-map", "[a]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", final], check=True)
print("видео:", final)

subprocess.run([sys.executable, os.path.join(ROOT, "postprocess.py")], check=True)
