# -*- coding: utf-8 -*-
"""Сборка всех частей курса в один список слайдов."""
import importlib

SLIDES = []
for mod in ["part1", "part2", "part3", "part4", "part5", "part6"]:
    try:
        m = importlib.import_module(mod)
    except ModuleNotFoundError:
        continue
    for name in dir(m):
        if name.startswith("PART"):
            SLIDES.extend(getattr(m, name))
