#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Генерирует текстовую шпаргалку по всему курсу из content.py."""
import os, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import content

OUT = os.path.join(ROOT, "out", "Шпаргалка_философия.md")
os.makedirs(os.path.dirname(OUT), exist_ok=True)

lines = ["# Основы философии — шпаргалка к экзамену", ""]
for s in content.SLIDES:
    st = s.get("style", "content")
    title = s.get("title", "")
    if st == "cover":
        continue
    if st == "section":
        lines += ["", f"## {title}", ""]
        continue
    kick = s.get("kicker", "")
    if kick:
        lines.append(f"### {kick}. {title}")
    else:
        lines.append(f"### {title}")
    for b in s.get("beats", []):
        ln = " ".join((b.get("line") or "").split())
        if ln:
            lines.append("- " + ln.replace("\n", " — "))
    f = s.get("footer", "")
    if f:
        lines.append(f"> {f}")
    lines.append("")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
print("Готово:", OUT)
