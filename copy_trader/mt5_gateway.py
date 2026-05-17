from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

try:
    import MetaTrader5 as mt5
except ImportError:
    mt5 = None  # type: ignore[assignment]

LOGGER = logging.getLogger(__name__)


class Mt5Session:
    def __init__(self, mt5_path: str) -> None:
        self.mt5_path = mt5_path

    def __enter__(self) -> Any:
        if mt5 is None:
            raise RuntimeError("未安装 MetaTrader5 Python 包，或打包时缺少它的依赖")
        path = self._resolve_path(self.mt5_path)
        ok = mt5.initialize(path=str(path)) if path else mt5.initialize()
        if not ok:
            raise RuntimeError(f"MT5 初始化失败: {mt5.last_error()}")
        return mt5

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        if mt5 is not None:
            mt5.shutdown()

    @staticmethod
    def _resolve_path(raw_path: str) -> Path | None:
        if not raw_path:
            return None
        path = Path(raw_path)
        if path.is_dir():
            return path / "terminal64.exe"
        return path


def as_dict(item: Any) -> dict[str, Any]:
    if hasattr(item, "_asdict"):
        return dict(item._asdict())
    return {
        key: getattr(item, key)
        for key in dir(item)
        if not key.startswith("_") and not callable(getattr(item, key))
    }
