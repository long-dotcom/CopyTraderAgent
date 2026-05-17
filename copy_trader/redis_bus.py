from __future__ import annotations

import json
from typing import Any

try:
    from redis import Redis
except ImportError:
    Redis = None  # type: ignore[assignment]


class RedisBus:
    def __init__(self, redis_url: str, event_stream: str, result_stream: str) -> None:
        if Redis is None:
            raise RuntimeError("未安装 redis Python 包，或打包时缺少 redis 依赖")
        self.client = Redis.from_url(redis_url, decode_responses=True)
        self.event_stream = event_stream
        self.result_stream = result_stream

    def publish_event(self, event: dict[str, Any]) -> str:
        payload = json.dumps(event, ensure_ascii=False, sort_keys=True)
        return str(self.client.xadd(self.event_stream, {"payload": payload}))

    def read_events(self, last_id: str, count: int = 20, block_ms: int = 1000) -> list[tuple[str, dict[str, Any]]]:
        rows = self.client.xread({self.event_stream: last_id}, count=count, block=block_ms)
        parsed: list[tuple[str, dict[str, Any]]] = []
        for _, messages in rows:
            for message_id, fields in messages:
                payload = fields.get("payload", "{}")
                parsed.append((str(message_id), json.loads(payload)))
        return parsed

    def publish_result(self, result: dict[str, Any]) -> str:
        payload = json.dumps(result, ensure_ascii=False, sort_keys=True)
        return str(self.client.xadd(self.result_stream, {"payload": payload}))
