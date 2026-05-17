from __future__ import annotations

import argparse
import json
import logging
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config_store import CONFIG_PATH, load_config
from .mt5_gateway import Mt5Session, as_dict
from .redis_bus import RedisBus

LOGGER = logging.getLogger(__name__)


@dataclass
class Snapshot:
    positions: dict[str, dict[str, Any]]
    orders: dict[str, dict[str, Any]]


@dataclass
class ChildState:
    position_map: dict[str, str] = field(default_factory=dict)
    order_map: dict[str, str] = field(default_factory=dict)
    last_errors: list[str] = field(default_factory=list)


class CopyTraderEngine:
    def __init__(self, config_path: Path = CONFIG_PATH) -> None:
        self.config_path = config_path
        self.config = load_config(config_path)
        self._validate_config()
        self.config_mtime = self._config_mtime()
        self.child_states: dict[str, ChildState] = {}
        self.master_snapshot: Snapshot | None = None
        self.running = True
        self.mode = str(self.config["settings"].get("run_mode", "local"))
        self.bus: RedisBus | None = None

    def run(self) -> None:
        settings = self.config["settings"]
        logging.basicConfig(
            level=str(settings.get("log_level", "INFO")),
            format="%(asctime)s %(levelname)s %(message)s",
        )
        LOGGER.info("CopyTraderAgent engine starting mode=%s", self.mode)
        if self.mode in {"master_publisher", "child_executor"}:
            self.bus = RedisBus(
                str(settings.get("redis_url")),
                str(settings.get("event_stream")),
                str(settings.get("result_stream")),
                int(settings.get("redis_stream_maxlen") or 0),
            )
        if self.mode == "child_executor":
            self._run_child_executor()
            return
        self.master_snapshot = self._read_master_snapshot()
        LOGGER.info(
            "baseline loaded positions=%s orders=%s",
            len(self.master_snapshot.positions),
            len(self.master_snapshot.orders),
        )
        while self.running:
            try:
                self._reload_config_if_changed()
                settings = self.config["settings"]
                current = self._read_master_snapshot()
                self._process_changes(self.master_snapshot, current)
                self.master_snapshot = current
            except Exception:
                LOGGER.exception("engine loop failed")
            time.sleep(float(settings.get("poll_interval", 0.5)))

    def _run_child_executor(self) -> None:
        if self.bus is None:
            raise RuntimeError("Redis bus is not initialized")
        settings = self.config["settings"]
        last_id = str(settings.get("executor_start_id", "$"))
        LOGGER.info("child executor listening stream=%s start_id=%s", settings.get("event_stream"), last_id)
        while self.running:
            try:
                self._reload_config_if_changed()
                for message_id, event in self.bus.read_events(last_id):
                    last_id = message_id
                    self._execute_redis_event(message_id, event)
            except Exception:
                LOGGER.exception("child executor loop failed")

    def _config_mtime(self) -> float | None:
        try:
            return self.config_path.stat().st_mtime
        except OSError:
            return None

    def _reload_config_if_changed(self) -> None:
        current_mtime = self._config_mtime()
        if current_mtime is None or current_mtime == self.config_mtime:
            return

        previous_mode = self.mode
        next_config = load_config(self.config_path)
        self._validate_config(next_config)
        self.config = next_config
        self.config_mtime = current_mtime
        self.mode = str(self.config["settings"].get("run_mode", "local"))
        if self.bus is not None:
            self.bus.stream_maxlen = max(0, int(self.config["settings"].get("redis_stream_maxlen") or 0))
        LOGGER.info("configuration reloaded path=%s", self.config_path)
        if self.mode != previous_mode:
            LOGGER.warning("run_mode changed from %s to %s; restart the engine to fully apply mode changes", previous_mode, self.mode)

    def _publish_event(self, event_type: str, master_ticket: str, payload: dict[str, Any], extra: dict[str, Any] | None = None) -> None:
        if self.bus is None:
            raise RuntimeError("Redis bus is not initialized")
        event = {
            "type": event_type,
            "master_ticket": str(master_ticket),
            "payload": payload,
            "ts": time.time(),
        }
        if extra:
            event.update(extra)
        message_id = self.bus.publish_event(event)
        LOGGER.info("published event id=%s type=%s master_ticket=%s", message_id, event_type, master_ticket)

    def _execute_redis_event(self, message_id: str, event: dict[str, Any]) -> None:
        event_type = str(event.get("type", ""))
        master_ticket = str(event.get("master_ticket", ""))
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        LOGGER.info("received event id=%s type=%s master_ticket=%s", message_id, event_type, master_ticket)
        for child in self._enabled_children():
            try:
                if event_type == "position_open":
                    source_order_ticket = str(event.get("source_order_ticket") or "") or None
                    self._execute_child(child, lambda mt5, c=child: self._open_child_position(mt5, c, master_ticket, payload, source_order_ticket))
                elif event_type == "position_add":
                    self._execute_child(child, lambda mt5, c=child: self._open_child_position(mt5, c, master_ticket, payload))
                elif event_type == "position_reduce":
                    delta = float(event.get("volume_delta") or payload.get("volume") or 0.0)
                    self._execute_child(child, lambda mt5, c=child: self._close_child_position(mt5, c, master_ticket, payload, delta))
                elif event_type == "position_close":
                    self._execute_child(child, lambda mt5, c=child: self._close_child_position(mt5, c, master_ticket, payload, float(payload.get("volume") or 0.0)))
                elif event_type == "position_protection":
                    self._execute_child(child, lambda mt5, c=child: self._modify_child_position_protection(mt5, c, master_ticket, payload))
                elif event_type == "order_create":
                    self._execute_child(child, lambda mt5, c=child: self._create_child_order(mt5, c, master_ticket, payload))
                elif event_type == "order_modify":
                    self._execute_child(child, lambda mt5, c=child: self._modify_child_order(mt5, c, master_ticket, payload))
                elif event_type == "order_remove":
                    self._execute_child(child, lambda mt5, c=child: self._remove_child_order(mt5, c, master_ticket))
            finally:
                if self.bus is not None:
                    self.bus.publish_result({"event_id": message_id, "type": event_type, "master_ticket": master_ticket, "child": child.get("name"), "ts": time.time()})

    def _read_master_snapshot(self) -> Snapshot:
        master = self.config["master"]
        filter_by_magic = bool(master.get("filter_by_magic", False))
        master_magic = int(master.get("magic", 0) or 0)
        with Mt5Session(str(master.get("mt5_path", ""))) as mt5:
            positions = {}
            for position in mt5.positions_get() or []:
                row = as_dict(position)
                if filter_by_magic and int(row.get("magic") or 0) != master_magic:
                    continue
                positions[str(row["ticket"])] = row

            orders = {}
            for order in mt5.orders_get() or []:
                row = as_dict(order)
                if filter_by_magic and int(row.get("magic") or 0) != master_magic:
                    continue
                orders[str(row["ticket"])] = row
            return Snapshot(positions=positions, orders=orders)

    def _process_changes(self, previous: Snapshot | None, current: Snapshot) -> None:
        if previous is None:
            return

        for ticket, position in current.positions.items():
            old = previous.positions.get(ticket)
            if old is None:
                source_order_ticket = self._source_order_ticket_for_position(position, previous.orders, current.orders)
                self._broadcast_open_position(ticket, position, source_order_ticket)
            else:
                self._broadcast_position_update(ticket, old, position)

        for ticket, position in previous.positions.items():
            if ticket not in current.positions:
                self._broadcast_close_position(ticket, position)

        for ticket, order in current.orders.items():
            old = previous.orders.get(ticket)
            if old is None:
                self._broadcast_create_order(ticket, order)
            elif self._pending_order_changed(old, order):
                self._broadcast_modify_order(ticket, old, order)

        for ticket, order in previous.orders.items():
            if ticket not in current.orders:
                self._broadcast_remove_order(ticket, order)

    def _enabled_children(self) -> list[dict[str, Any]]:
        return [child for child in self.config.get("children", []) if child.get("enabled", True)]

    def _validate_config(self, config: dict[str, Any] | None = None) -> None:
        config = config or self.config
        problems = []
        for child in config.get("children", []):
            if not child.get("enabled", True):
                continue
            template = str(child.get("comment_template") or "").strip()
            if "{master_ticket}" not in template:
                label = child.get("name") or child.get("account") or child.get("mt5_path") or "child"
                problems.append(f"{label}: comment_template is required and must contain {{master_ticket}}")
        if problems:
            raise RuntimeError("; ".join(problems))

    def _state_for(self, child: dict[str, Any]) -> ChildState:
        key = str(child.get("account") or child.get("name") or child.get("mt5_path"))
        if key not in self.child_states:
            self.child_states[key] = ChildState()
        return self.child_states[key]

    def _source_order_ticket_for_position(
        self,
        position: dict[str, Any],
        previous_orders: dict[str, dict[str, Any]],
        current_orders: dict[str, dict[str, Any]],
    ) -> str | None:
        for order_ticket, order in previous_orders.items():
            if order_ticket in current_orders:
                continue
            if self._order_matches_position(order, position):
                return order_ticket
        return None

    @staticmethod
    def _order_matches_position(order: dict[str, Any], position: dict[str, Any]) -> bool:
        if str(order.get("symbol")) != str(position.get("symbol")):
            return False
        order_type = int(order.get("type") or -1)
        position_type = int(position.get("type") or -1)
        buy_pending = {2, 4, 6}
        sell_pending = {3, 5, 7}
        if position_type == 0 and order_type not in buy_pending:
            return False
        if position_type == 1 and order_type not in sell_pending:
            return False
        order_volume = float(order.get("volume_initial") or order.get("volume_current") or 0.0)
        position_volume = float(position.get("volume") or 0.0)
        return abs(order_volume - position_volume) < 1e-8

    def _broadcast_open_position(self, master_ticket: str, position: dict[str, Any], source_order_ticket: str | None = None) -> None:
        LOGGER.info(
            "master open position ticket=%s symbol=%s volume=%s source_order=%s",
            master_ticket,
            position.get("symbol"),
            position.get("volume"),
            source_order_ticket or "-",
        )
        if self.mode == "master_publisher":
            extra = {"source_order_ticket": source_order_ticket} if source_order_ticket else None
            self._publish_event("position_open", master_ticket, position, extra)
            return
        for child in self._enabled_children():
            self._execute_child(child, lambda mt5, c=child: self._open_child_position(mt5, c, master_ticket, position, source_order_ticket))

    def _broadcast_position_update(self, master_ticket: str, old: dict[str, Any], new: dict[str, Any]) -> None:
        old_volume = float(old.get("volume") or 0.0)
        new_volume = float(new.get("volume") or 0.0)
        if new_volume > old_volume:
            delta = dict(new)
            delta["volume"] = new_volume - old_volume
            LOGGER.info("master add position ticket=%s delta=%s", master_ticket, delta["volume"])
            if self.mode == "master_publisher":
                self._publish_event("position_add", master_ticket, delta, {"volume_delta": delta["volume"]})
            else:
                for child in self._enabled_children():
                    self._execute_child(child, lambda mt5, c=child: self._open_child_position(mt5, c, master_ticket, delta))
        elif new_volume < old_volume:
            delta = old_volume - new_volume
            LOGGER.info("master reduce position ticket=%s delta=%s", master_ticket, delta)
            if self.mode == "master_publisher":
                self._publish_event("position_reduce", master_ticket, old, {"volume_delta": delta})
            else:
                for child in self._enabled_children():
                    self._execute_child(child, lambda mt5, c=child: self._close_child_position(mt5, c, master_ticket, old, delta))

        if self._protective_changed(old, new):
            LOGGER.info("master sl/tp update ticket=%s sl=%s tp=%s", master_ticket, new.get("sl"), new.get("tp"))
            if self.mode == "master_publisher":
                self._publish_event("position_protection", master_ticket, new)
            else:
                for child in self._enabled_children():
                    self._execute_child(child, lambda mt5, c=child: self._modify_child_position_protection(mt5, c, master_ticket, new))

    def _broadcast_close_position(self, master_ticket: str, position: dict[str, Any]) -> None:
        LOGGER.info("master close position ticket=%s", master_ticket)
        if self.mode == "master_publisher":
            self._publish_event("position_close", master_ticket, position)
            return
        for child in self._enabled_children():
            self._execute_child(child, lambda mt5, c=child: self._close_child_position(mt5, c, master_ticket, position, float(position.get("volume") or 0.0)))

    def _broadcast_create_order(self, master_ticket: str, order: dict[str, Any]) -> None:
        LOGGER.info("master create pending order ticket=%s symbol=%s volume=%s", master_ticket, order.get("symbol"), order.get("volume_initial"))
        if self.mode == "master_publisher":
            self._publish_event("order_create", master_ticket, order)
            return
        for child in self._enabled_children():
            self._execute_child(child, lambda mt5, c=child: self._create_child_order(mt5, c, master_ticket, order))

    def _broadcast_modify_order(self, master_ticket: str, old: dict[str, Any], new: dict[str, Any]) -> None:
        LOGGER.info("master modify pending order ticket=%s", master_ticket)
        if self.mode == "master_publisher":
            self._publish_event("order_modify", master_ticket, new)
            return
        for child in self._enabled_children():
            self._execute_child(child, lambda mt5, c=child: self._modify_child_order(mt5, c, master_ticket, new))

    def _broadcast_remove_order(self, master_ticket: str, order: dict[str, Any]) -> None:
        LOGGER.info("master remove pending order ticket=%s", master_ticket)
        if self.mode == "master_publisher":
            self._publish_event("order_remove", master_ticket, order)
            return
        for child in self._enabled_children():
            self._execute_child(child, lambda mt5, c=child: self._remove_child_order(mt5, c, master_ticket))

    def _execute_child(self, child: dict[str, Any], callback: Any) -> None:
        settings = self.config["settings"]
        attempts = int(settings.get("retry_count", 2) or 0) + 1
        delay = float(settings.get("retry_delay", 0.5) or 0.0)
        label = child.get("name") or child.get("account") or child.get("mt5_path")
        for attempt in range(1, attempts + 1):
            try:
                with Mt5Session(str(child.get("mt5_path", ""))) as mt5:
                    callback(mt5)
                return
            except Exception as exc:
                LOGGER.warning("child action failed child=%s attempt=%s/%s error=%s", label, attempt, attempts, exc)
                if attempt < attempts and delay > 0:
                    time.sleep(delay)
        self._remember_child_error(child, f"{label}: action failed after {attempts} attempts")

    def _remember_child_error(self, child: dict[str, Any], message: str) -> None:
        errors = self._state_for(child).last_errors
        errors.append(message)
        max_errors = max(1, int(self.config["settings"].get("child_error_maxlen") or 200))
        del errors[:-max_errors]

    def _open_child_position(self, mt5: Any, child: dict[str, Any], master_ticket: str, position: dict[str, Any], source_order_ticket: str | None = None) -> None:
        if source_order_ticket and self._adopt_child_position_from_pending(mt5, child, master_ticket, position, source_order_ticket):
            return
        child_symbol = self._map_symbol(child, str(position.get("symbol")))
        if not child_symbol:
            return
        volume = self._scaled_volume(mt5, child_symbol, float(position.get("volume") or 0.0), child)
        constants = mt5
        pos_type = int(position.get("type") or 0)
        order_type = constants.ORDER_TYPE_BUY if pos_type == constants.POSITION_TYPE_BUY else constants.ORDER_TYPE_SELL
        tick = mt5.symbol_info_tick(child_symbol)
        price = tick.ask if order_type == constants.ORDER_TYPE_BUY else tick.bid
        request = {
            "action": constants.TRADE_ACTION_DEAL,
            "symbol": child_symbol,
            "volume": volume,
            "type": order_type,
            "price": price,
            "sl": float(position.get("sl") or 0.0),
            "tp": float(position.get("tp") or 0.0),
            "deviation": int(child.get("deviation") or 20),
            "magic": int(child.get("magic") or 0),
            "comment": self._comment(child, master_ticket),
            "type_time": constants.ORDER_TIME_GTC,
        }
        result = self._send_with_filling_modes(mt5, request)
        if not self._successful(result):
            raise RuntimeError(f"open failed retcode={getattr(result, 'retcode', None)} comment={getattr(result, 'comment', '')}")
        child_ticket = self._find_child_position_ticket(mt5, child_symbol, order_type, child, master_ticket)
        if child_ticket:
            self._state_for(child).position_map[master_ticket] = str(child_ticket)
        LOGGER.info("child open ok child=%s master_ticket=%s child_ticket=%s volume=%s", child.get("name"), master_ticket, child_ticket, volume)

    def _adopt_child_position_from_pending(
        self,
        mt5: Any,
        child: dict[str, Any],
        master_position_ticket: str,
        position: dict[str, Any],
        source_order_ticket: str,
    ) -> bool:
        state = self._state_for(child)
        child_order_ticket = state.order_map.get(source_order_ticket)
        if not child_order_ticket:
            LOGGER.info(
                "master position source_order=%s has no child pending mapping; fallback to market open child=%s master_position=%s",
                source_order_ticket,
                child.get("name"),
                master_position_ticket,
            )
            return False

        child_symbol = self._map_symbol(child, str(position.get("symbol")))
        if not child_symbol:
            return True
        child_order = self._order_by_ticket(mt5, child_order_ticket)
        if child_order is not None:
            LOGGER.info(
                "skip market open child=%s master_position=%s source_order=%s child_order=%s still pending",
                child.get("name"),
                master_position_ticket,
                source_order_ticket,
                child_order_ticket,
            )
            return True

        pos_type = int(position.get("type") or 0)
        order_type = mt5.ORDER_TYPE_BUY if pos_type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_SELL
        child_position_ticket = self._find_child_position_ticket(mt5, child_symbol, order_type, child, source_order_ticket)
        if child_position_ticket:
            state.position_map[master_position_ticket] = str(child_position_ticket)
            state.order_map.pop(source_order_ticket, None)
            LOGGER.info(
                "adopt child filled pending child=%s master_position=%s source_order=%s child_ticket=%s",
                child.get("name"),
                master_position_ticket,
                source_order_ticket,
                child_position_ticket,
            )
            return True

        LOGGER.info(
            "skip market open child=%s master_position=%s source_order=%s child_order=%s already gone but no matching child position found",
            child.get("name"),
            master_position_ticket,
            source_order_ticket,
            child_order_ticket,
        )
        return True

    def _close_child_position(self, mt5: Any, child: dict[str, Any], master_ticket: str, master_position: dict[str, Any], master_volume_delta: float) -> None:
        state = self._state_for(child)
        child_ticket = state.position_map.get(master_ticket)
        if not child_ticket:
            LOGGER.info("skip close child=%s master_ticket=%s no child mapping", child.get("name"), master_ticket)
            return
        child_position = self._position_by_ticket(mt5, child_ticket)
        if child_position is None:
            state.position_map.pop(master_ticket, None)
            return
        row = as_dict(child_position)
        child_symbol = str(row.get("symbol"))
        volume = min(float(row.get("volume") or 0.0), self._scaled_volume(mt5, child_symbol, master_volume_delta, child))
        if volume <= 0:
            return
        constants = mt5
        close_type = constants.ORDER_TYPE_SELL if int(row.get("type") or 0) == constants.POSITION_TYPE_BUY else constants.ORDER_TYPE_BUY
        tick = mt5.symbol_info_tick(child_symbol)
        price = tick.bid if close_type == constants.ORDER_TYPE_SELL else tick.ask
        request = {
            "action": constants.TRADE_ACTION_DEAL,
            "symbol": child_symbol,
            "position": int(child_ticket),
            "volume": volume,
            "type": close_type,
            "price": price,
            "deviation": int(child.get("deviation") or 20),
            "magic": int(child.get("magic") or 0),
            "comment": self._comment(child, master_ticket),
            "type_time": constants.ORDER_TIME_GTC,
        }
        result = self._send_with_filling_modes(mt5, request)
        if not self._successful(result):
            raise RuntimeError(f"close failed retcode={getattr(result, 'retcode', None)} comment={getattr(result, 'comment', '')}")
        remaining = self._position_by_ticket(mt5, child_ticket)
        if remaining is None:
            state.position_map.pop(master_ticket, None)
        LOGGER.info("child close ok child=%s master_ticket=%s child_ticket=%s volume=%s", child.get("name"), master_ticket, child_ticket, volume)

    def _modify_child_position_protection(self, mt5: Any, child: dict[str, Any], master_ticket: str, position: dict[str, Any]) -> None:
        child_ticket = self._state_for(child).position_map.get(master_ticket)
        if not child_ticket:
            return
        child_position = self._position_by_ticket(mt5, child_ticket)
        if child_position is None:
            self._state_for(child).position_map.pop(master_ticket, None)
            return
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": str(getattr(child_position, "symbol")),
            "position": int(child_ticket),
            "sl": float(position.get("sl") or 0.0),
            "tp": float(position.get("tp") or 0.0),
        }
        result = mt5.order_send(request)
        if not self._successful(result):
            raise RuntimeError(f"sltp failed retcode={getattr(result, 'retcode', None)} comment={getattr(result, 'comment', '')}")

    def _create_child_order(self, mt5: Any, child: dict[str, Any], master_ticket: str, order: dict[str, Any]) -> None:
        child_symbol = self._map_symbol(child, str(order.get("symbol")))
        if not child_symbol:
            return
        self._ensure_symbol_selected(mt5, child_symbol)
        order_type = int(order.get("type") or -1)
        if order_type not in {mt5.ORDER_TYPE_BUY_LIMIT, mt5.ORDER_TYPE_SELL_LIMIT, mt5.ORDER_TYPE_BUY_STOP, mt5.ORDER_TYPE_SELL_STOP, mt5.ORDER_TYPE_BUY_STOP_LIMIT, mt5.ORDER_TYPE_SELL_STOP_LIMIT}:
            LOGGER.warning(
                "skip pending create child=%s master_order=%s unsupported_pending_type=%s raw_order=%s",
                child.get("name"),
                master_ticket,
                order_type,
                self._request_for_log(order),
            )
            return
        volume = self._scaled_volume(mt5, child_symbol, float(order.get("volume_initial") or order.get("volume_current") or 0.0), child)
        request = {
            "action": mt5.TRADE_ACTION_PENDING,
            "symbol": child_symbol,
            "volume": volume,
            "type": order_type,
            "price": float(order.get("price_open") or 0.0),
            "sl": float(order.get("sl") or 0.0),
            "tp": float(order.get("tp") or 0.0),
            "deviation": int(child.get("deviation") or 20),
            "magic": int(child.get("magic") or 0),
            "comment": self._comment(child, master_ticket),
            "type_time": int(order.get("type_time") or mt5.ORDER_TIME_GTC),
        }
        expiration = int(order.get("time_expiration") or 0)
        if expiration:
            request["expiration"] = expiration
        stoplimit = float(order.get("price_stoplimit") or order.get("stoplimit") or 0.0)
        if stoplimit:
            request["stoplimit"] = stoplimit
        result = mt5.order_send(request)
        if not self._successful(result):
            raise RuntimeError(
                "pending create failed "
                f"retcode={getattr(result, 'retcode', None)} "
                f"comment={getattr(result, 'comment', '')} "
                f"request={self._request_for_log(request)}"
            )
        child_order = getattr(result, "order", None)
        if child_order:
            self._state_for(child).order_map[master_ticket] = str(child_order)

    def _modify_child_order(self, mt5: Any, child: dict[str, Any], master_ticket: str, order: dict[str, Any]) -> None:
        child_order = self._state_for(child).order_map.get(master_ticket)
        if not child_order:
            return
        request = {
            "action": mt5.TRADE_ACTION_MODIFY,
            "order": int(child_order),
            "price": float(order.get("price_open") or 0.0),
            "sl": float(order.get("sl") or 0.0),
            "tp": float(order.get("tp") or 0.0),
            "type_time": int(order.get("type_time") or mt5.ORDER_TIME_GTC),
        }
        expiration = int(order.get("time_expiration") or 0)
        if expiration:
            request["expiration"] = expiration
        stoplimit = float(order.get("price_stoplimit") or order.get("stoplimit") or 0.0)
        if stoplimit:
            request["stoplimit"] = stoplimit
        result = mt5.order_send(request)
        if not self._successful(result):
            raise RuntimeError(
                "pending modify failed "
                f"retcode={getattr(result, 'retcode', None)} "
                f"comment={getattr(result, 'comment', '')} "
                f"request={self._request_for_log(request)}"
            )

    def _remove_child_order(self, mt5: Any, child: dict[str, Any], master_ticket: str) -> None:
        state = self._state_for(child)
        child_order = state.order_map.get(master_ticket)
        if not child_order:
            return
        result = mt5.order_send({"action": mt5.TRADE_ACTION_REMOVE, "order": int(child_order)})
        if not self._successful(result):
            raise RuntimeError(f"pending remove failed retcode={getattr(result, 'retcode', None)} comment={getattr(result, 'comment', '')}")
        state.order_map.pop(master_ticket, None)

    def _map_symbol(self, child: dict[str, Any], master_symbol: str) -> str | None:
        mapped = child.get("symbol_map", {}).get(master_symbol)
        if not mapped:
            available = ",".join(sorted(str(symbol) for symbol in (child.get("symbol_map", {}) or {}).keys()))
            LOGGER.info(
                "skip child=%s master_symbol=%s reason=no symbol mapping configured_symbols=%s config=%s",
                child.get("name"),
                master_symbol,
                available or "-",
                self.config_path,
            )
            return None
        return str(mapped)

    def _scaled_volume(self, mt5: Any, symbol: str, master_volume: float, child: dict[str, Any]) -> float:
        raw = master_volume * float(child.get("lot_multiplier") or 1.0)
        self._ensure_symbol_selected(mt5, symbol)
        info = mt5.symbol_info(symbol)
        if info is None:
            raise RuntimeError(f"child symbol not found: {symbol}")
        min_volume = float(getattr(info, "volume_min", 0.01) or 0.01)
        max_volume = float(getattr(info, "volume_max", raw) or raw)
        step = float(getattr(info, "volume_step", 0.01) or 0.01)
        steps = math.ceil(max(raw, min_volume) / step - 1e-12)
        rounded = steps * step
        decimals = max(0, min(8, len(str(step).split(".")[-1]) if "." in str(step) else 0))
        return round(min(rounded, max_volume), decimals)

    @staticmethod
    def _ensure_symbol_selected(mt5: Any, symbol: str) -> None:
        info = mt5.symbol_info(symbol)
        if info is None:
            raise RuntimeError(f"child symbol not found: {symbol}")
        if not bool(getattr(info, "visible", True)) and hasattr(mt5, "symbol_select"):
            if not mt5.symbol_select(symbol, True):
                raise RuntimeError(f"child symbol cannot be selected: {symbol}")

    @staticmethod
    def _request_for_log(request: dict[str, Any]) -> dict[str, Any]:
        return {key: request[key] for key in sorted(request)}

    def _comment(self, child: dict[str, Any], master_ticket: str) -> str:
        template = str(child.get("comment_template") or "")
        return template.replace("{master_ticket}", str(master_ticket))

    def _send_with_filling_modes(self, mt5: Any, request: dict[str, Any]) -> Any:
        symbol = request.get("symbol")
        info = mt5.symbol_info(symbol) if symbol else None
        modes = [
            getattr(info, "filling_mode", None),
            mt5.ORDER_FILLING_IOC,
            mt5.ORDER_FILLING_RETURN,
            mt5.ORDER_FILLING_FOK,
        ]
        last_result = None
        for mode in [m for i, m in enumerate(modes) if m is not None and m not in modes[:i]]:
            request["type_filling"] = mode
            last_result = mt5.order_send(request)
            comment = str(getattr(last_result, "comment", "") or "").lower()
            if "unsupported filling mode" in comment:
                continue
            return last_result
        return last_result

    @staticmethod
    def _successful(result: Any) -> bool:
        return getattr(result, "retcode", None) in {10008, 10009, 10010}

    @staticmethod
    def _protective_changed(old: dict[str, Any], new: dict[str, Any]) -> bool:
        return float(old.get("sl") or 0.0) != float(new.get("sl") or 0.0) or float(old.get("tp") or 0.0) != float(new.get("tp") or 0.0)

    @staticmethod
    def _pending_order_changed(old: dict[str, Any], new: dict[str, Any]) -> bool:
        keys = ("price_open", "sl", "tp", "volume_initial", "type_time", "time_expiration")
        return any(old.get(key) != new.get(key) for key in keys)

    @staticmethod
    def _position_by_ticket(mt5: Any, ticket: str) -> Any:
        for position in mt5.positions_get() or []:
            if str(getattr(position, "ticket", "")) == str(ticket):
                return position
        return None

    @staticmethod
    def _order_by_ticket(mt5: Any, ticket: str) -> Any:
        for order in mt5.orders_get() or []:
            if str(getattr(order, "ticket", "")) == str(ticket):
                return order
        return None

    def _find_child_position_ticket(self, mt5: Any, symbol: str, order_type: int, child: dict[str, Any], master_ticket: str) -> str | None:
        target_side = mt5.POSITION_TYPE_BUY if order_type == mt5.ORDER_TYPE_BUY else mt5.POSITION_TYPE_SELL
        target_comment = self._comment(child, master_ticket)
        target_magic = int(child.get("magic") or 0)
        candidates = []
        for position in mt5.positions_get(symbol=symbol) or []:
            if int(getattr(position, "type", -1)) != target_side:
                continue
            score = 0
            if int(getattr(position, "magic", 0) or 0) == target_magic:
                score += 2
            if target_comment and str(getattr(position, "comment", "")) == target_comment:
                score += 3
            candidates.append((score, position))
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[0], reverse=True)
        return str(getattr(candidates[0][1], "ticket", ""))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(CONFIG_PATH))
    args = parser.parse_args(argv)
    CopyTraderEngine(Path(args.config)).run()
