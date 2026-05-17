from __future__ import annotations


DEFAULT_CONFIG = {
    "settings": {
        "language": "zh",
        "run_mode": "local",
        "redis_url": "redis://127.0.0.1:6379/0",
        "event_stream": "copytrader:events",
        "result_stream": "copytrader:results",
        "executor_start_id": "$",
        "poll_interval": 0.5,
        "retry_count": 2,
        "retry_delay": 0.5,
        "log_level": "INFO",
        "gui_log_max_lines": 2000,
        "redis_stream_maxlen": 10000,
        "child_error_maxlen": 200,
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
            "comment_template": "COPY:{master_ticket}",
            "symbol_map": {
                "XAUUSD": "XAUUSD",
                "EURUSD": "EURUSD",
            },
        }
    ],
}
