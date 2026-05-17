from __future__ import annotations

import queue
import subprocess
import sys
import threading
from pathlib import Path


class EngineProcess:
    def __init__(self, process: subprocess.Popen[str]) -> None:
        self.process = process

    @property
    def running(self) -> bool:
        return self.process.poll() is None

    def stop(self) -> None:
        if not self.running:
            return
        self.process.terminate()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()


class ProcessManager:
    def __init__(self, root: Path, config_path: Path, log_queue: queue.Queue[str]) -> None:
        self.root = root
        self.config_path = config_path
        self.log_queue = log_queue
        self.engine: EngineProcess | None = None

    def is_running(self) -> bool:
        return bool(self.engine and self.engine.running)

    def start(self) -> None:
        if self.is_running():
            self.log_queue.put("engine already running")
            return
        if getattr(sys, "frozen", False):
            command = [sys.executable, "--agent", "--config", str(self.config_path)]
        else:
            command = [sys.executable, "-m", "copy_trader.agent_app", "--config", str(self.config_path)]
        process = subprocess.Popen(
            command,
            cwd=self.root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        self.engine = EngineProcess(process)
        self.log_queue.put("engine started")
        threading.Thread(target=self._pump_output, args=(process,), daemon=True).start()

    def stop(self) -> None:
        if self.engine:
            self.engine.stop()
            self.log_queue.put("engine stopped")

    def _pump_output(self, process: subprocess.Popen[str]) -> None:
        if process.stdout:
            for line in process.stdout:
                self.log_queue.put(line.rstrip())
        code = process.wait()
        self.log_queue.put(f"engine exited code={code}")
