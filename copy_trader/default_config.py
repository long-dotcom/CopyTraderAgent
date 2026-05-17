from __future__ import annotations


DEFAULT_CONFIG = {
    "settings": {
        "run_mode": "local",
        "redis_url": "redis://127.0.0.1:6379/0",
        "event_stream": "copytrader:events",
        "result_stream": "copytrader:results",
        "executor_start_id": "$",
        "poll_interval": 0.5,
        "retry_count": 2,
        "retry_delay": 0.5,
        "log_level": "INFO",
    },
    "master": {
        "mt5_path": "C:\\Program Files\\MetaTrader 5\\terminal64.exe",
        "filter_by_magic": False,
        "magic": 0,
    },
    "children": [
        {
            "name": "Child 1",
            "enabled": True,
            "account": "",
            "mt5_path": "C:\\Program Files\\MetaTrader 5 - 1\\terminal64.exe",
            "lot_multiplier": 1.0,
            "magic": 202605,
            "deviation": 20,
            "comment_template": "",
            "symbol_map": {
                "XAUUSD": "XAUUSD",
                "EURUSD": "EURUSD",
            },
        }
    ],
}
