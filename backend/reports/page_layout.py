"""Réglages de mise en page d'un rapport (valeurs par défaut et validation)."""

from __future__ import annotations

import copy
import re
from typing import Any

A4_MM = (210.0, 297.0)
DPI = 96  # même unité que l'éditeur à l'écran

DEFAULTS: dict[str, Any] = {
    "orientation": "portrait",
    "margins": {"top": 20, "bottom": 20, "left": 20, "right": 20},
    "header": {"organisation": "", "text": "", "logo": "", "logoHeight": 14},
    "footer": {"text": "", "pageNumbers": True},
    "watermark": {"type": "none", "text": "", "size": 60, "color": "#808080",
                  "opacity": 15, "position": "diagonal", "image": "", "scale": 50},
}
_RANGES = {"top": (5, 60), "bottom": (5, 60), "left": (5, 60), "right": (5, 60),
           "logoHeight": (6, 40), "size": (8, 200), "opacity": (3, 100), "scale": (10, 100)}
_CHOICES = {"orientation": ("portrait", "landscape"), "type": ("none", "text", "image"),
            "position": ("diagonal", "center", "top", "bottom")}


def _merge(default: dict, value: Any) -> dict:
    result = {}
    source = value if isinstance(value, dict) else {}
    for key, fallback in default.items():
        item = source.get(key, fallback)
        if isinstance(fallback, dict):
            result[key] = _merge(fallback, item)
        elif isinstance(fallback, bool):
            result[key] = item if isinstance(item, bool) else fallback
        elif isinstance(fallback, int):
            try:
                number = int(round(float(item)))
            except (TypeError, ValueError, OverflowError):
                number = fallback
            low, high = _RANGES[key]
            result[key] = max(low, min(number, high))
        else:
            text = item if isinstance(item, str) else fallback
            if key in _CHOICES and text not in _CHOICES[key]:
                text = fallback
            if key == "color" and not re.fullmatch(r"#[0-9a-fA-F]{6}", text):
                text = fallback
            result[key] = text[:200]
    return result


def normalize(settings: Any) -> dict[str, Any]:
    return _merge(copy.deepcopy(DEFAULTS), settings)


def px(millimetres: float) -> float:
    return millimetres * DPI / 25.4


def page_size_px(settings: dict) -> tuple[float, float]:
    width, height = A4_MM
    if settings["orientation"] == "landscape":
        width, height = height, width
    return px(width), px(height)


def content_width_px(settings: dict) -> float:
    margins = settings["margins"]
    return page_size_px(settings)[0] - px(margins["left"] + margins["right"])
