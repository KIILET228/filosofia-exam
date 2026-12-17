#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Постобработка: субтитры, главы, шпаргалка."""
import os, json, subprocess, textwrap

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, "work")
OUT = os.path.join(ROOT, "out")

def ts(t, srt=True):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    if srt:
        return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")
    return f"{h:02d}:{m:02d}:{int(s):02d}"

def clean(line):
    return " ".join(line.replace("\n", " — ").split())

def cues(timeline):
    out = []
    for sl in timeline:
        beats = [b for b in sl["beats"] if b["line"].strip()]
        for i, b in enumerate(beats):
            t0 = sl["start"] + b["t"]
            t1 = (sl["start"] + beats[i + 1]["t"]) if i + 1 < len(beats) else (sl["start"] + sl["dur"])
            t1 = min(t1, sl["start"] + sl["dur"] - 0.05)
            if t1 - t0 < 0.4:
                t1 = t0 + 1.2
            out.append((t0, t1, clean(b["line"])))
    return out

def write_srt(path):
    tl = json.load(open(os.path.join(WORK, "timeline.json"), encoding="utf-8"))
    lines = []
    for n, (a, b, txt) in enumerate(cues(tl), 1):
        wrapped = textwrap.wrap(txt, 46) or [txt]
        lines.append(f"{n}\n{ts(a)} --> {ts(b)}\n" + "\n".join(wrapped[:3]) + "\n")
    open(path, "w", encoding="utf-8").write("\n".join(lines))
    return path

def write_chapters(path, total):
    tl = json.load(open(os.path.join(WORK, "timeline.json"), encoding="utf-8"))
    marks = []
    for sl in tl:
        if sl["style"] == "section" or sl["idx"] == 0:
            name = sl["title"] if sl["idx"] != 0 else "Введение"
            marks.append((sl["start"], name))
    body = [";FFMETADATA1"]
    for i, (st, name) in enumerate(marks):
        en = marks[i + 1][0] if i + 1 < len(marks) else total
        body += ["[CHAPTER]", "TIMEBASE=1/1000",
                 f"START={int(st*1000)}", f"END={int(en*1000)}",
                 "title=" + name.replace("=", " ")]
    open(path, "w", encoding="utf-8").write("\n".join(body) + "\n")
    return path

def main():
    video = os.path.join(OUT, "Основы_философии_полный_курс.mp4")
    if not os.path.exists(video):
        raise SystemExit("нет видео: " + video)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "default=nw=1:nk=1", video],
                               capture_output=True, text=True).stdout)
    srt = write_srt(os.path.join(OUT, "Основы_философии_полный_курс.srt"))
    chap = write_chapters(os.path.join(WORK, "chapters.txt"), dur)
    final = os.path.join(OUT, "Основы_философии_полный_курс_с_субтитрами.mp4")
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", video, "-i", srt, "-i", chap,
                    "-map", "0:v", "-map", "0:a", "-map", "1:s",
                    "-map_metadata", "2", "-map_chapters", "2",
                    "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text",
                    "-metadata:s:s:0", "language=rus",
                    "-metadata:s:s:0", "title=Русские субтитры",
                    "-movflags", "+faststart", final], check=True)
    print("Готово:", final)
    print("Субтитры:", srt)

if __name__ == "__main__":
    main()
