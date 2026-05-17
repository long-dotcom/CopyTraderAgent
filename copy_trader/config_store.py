from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

from .default_config import DEFAULT_CONFIG


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


CONFIG_PATH = app_root() / "copy_trader_config.json"


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    if not path.exists():
        config = copy.deepcopy(DEFAULT_CONFIG)
        save_config(config, path)
        return config
    with path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    return normalize_config(config)


def save_config(config: dict[str, Any], path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(normalize_config(config), handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def normalize_config(config: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(DEFAULT_CONFIG)
    merged["settings"].update(config.get("settings", {}))
    merged["master"].update(config.get("master", {}))
    children = config.get("children")
    if isinstance(children, list):
        normalized = []
        template = DEFAULT_CONFIG["children"][0]
        for child in children:
            if not isinstance(child, dict):
                continue
            row = copy.deepcopy(template)
            row.update(child)
            if not isinstance(row.get("symbol_map"), dict):
                row["symbol_map"] = {}
            normalized.append(row)
        merged["children"] = normalized
    return merged
