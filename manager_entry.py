from __future__ import annotations

import sys
import traceback
from datetime import datetime
from pathlib import Path


def _crash_log_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().with_name("copy_trader_crash.log")
    return Path(__file__).resolve().with_name("copy_trader_crash.log")


def _write_crash_log(exc: BaseException) -> None:
    with _crash_log_path().open("a", encoding="utf-8") as handle:
        handle.write(f"\n[{datetime.now().isoformat(timespec='seconds')}] CopyTraderAgent failed\n")
        handle.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
        handle.write("\n")


if __name__ == "__main__":
    try:
        if "--agent" in sys.argv:
            sys.argv.remove("--agent")
            from copy_trader.agent_app import main
        else:
            from copy_trader.manager_app import main

        main()
    except Exception as exc:
        _write_crash_log(exc)
        try:
            import tkinter.messagebox as messagebox

            messagebox.showerror("CopyTraderAgent 启动失败", f"{exc}\n\n详情见 copy_trader_crash.log")
        except Exception:
            pass
        raise
