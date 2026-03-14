from __future__ import annotations

import json
from dataclasses import is_dataclass
from pathlib import Path
from typing import Any


def apply_settings(target: Any, data: dict) -> None:
    for key, value in data.items():
        if not hasattr(target, key):
            continue
        target_attr = getattr(target, key)
        if is_dataclass(target_attr) and isinstance(value, dict):
            apply_settings(target_attr, value)
        else:
            setattr(target, key, value)


def load_settings(settings_file: Path, instance: Any) -> Any:
    if not settings_file.exists():
        return instance

    with open(settings_file, "r", encoding="utf-8") as f:
        raw: dict = json.load(f)

    for section, target in vars(instance).items():
        if section in raw and is_dataclass(target):
            apply_settings(target, raw[section])
        elif section in raw:
            setattr(instance, section, raw[section])

    return instance
