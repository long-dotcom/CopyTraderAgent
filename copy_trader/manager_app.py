from __future__ import annotations

import ctypes
import queue
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

from .config_store import CONFIG_PATH, app_root, load_config, save_config
from .default_config import DEFAULT_CONFIG
from .i18n import SUPPORTED_LANGUAGES, normalize_language, translate
from .processes import ProcessManager


ROOT = app_root()


def resource_path(relative_path: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / relative_path
    return ROOT / relative_path


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CopyTrader.Agent.Manager")
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class ManagerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("CopyTraderAgent")
        self.geometry("1360x840")
        self.minsize(1180, 740)
        self.configure(bg="#0f1418")
        self._set_window_icon()
        self._configure_dpi_and_fonts()

        self.config_data = load_config()
        self.language = normalize_language(self.config_data.get("settings", {}).get("language"))
        self.selected_child_index = 0
        self._selecting_child = False
        self.log_queue: queue.Queue[str] = queue.Queue()
        self.process_manager = ProcessManager(ROOT, CONFIG_PATH, self.log_queue)

        self.setting_vars: dict[str, tk.Variable] = {}
        self.master_vars: dict[str, tk.Variable] = {}
        self.child_vars: dict[str, tk.Variable] = {}

        self._configure_style()
        self._build_layout()
        self._load_form()
        self._refresh_children()
        self._select_child(0)
        self.after(200, self._bring_to_front)
        self.after(250, self._drain_logs)
        self.after(1000, self._refresh_status_loop)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _t(self, key: str, **kwargs: object) -> str:
        return translate(self.language, key, **kwargs)

    def _set_window_icon(self) -> None:
        icon = resource_path("assets/copy_trader.ico")
        if icon.exists():
            try:
                self.iconbitmap(str(icon))
            except Exception:
                pass

    def _configure_dpi_and_fonts(self) -> None:
        self.tk.call("tk", "scaling", max(1.0, self.winfo_fpixels("1i") / 72.0))
        self.option_add("*Font", ("Segoe UI", 10))
        self.option_add("*Text.Font", ("Cascadia Mono", 10))

    def _configure_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        bg = "#0f1418"
        panel = "#151b20"
        field = "#10161a"
        border = "#2a343c"
        text = "#e7edf2"
        muted = "#94a3ad"
        accent = "#31c77a"
        danger = "#8a3942"

        style.configure(".", background=bg, foreground=text, fieldbackground=field, borderwidth=0, font=("Segoe UI", 10))
        style.configure("TFrame", background=bg)
        style.configure("Panel.TFrame", background=panel)
        style.configure("TLabel", background=bg, foreground=text)
        style.configure("Panel.TLabel", background=panel, foreground=text)
        style.configure("Title.TLabel", background=bg, foreground="#f8fbfd", font=("Segoe UI", 20, "bold"))
        style.configure("SubTitle.TLabel", background=bg, foreground=muted, font=("Segoe UI", 10))
        style.configure("Section.TLabel", background=panel, foreground="#f2f6f8", font=("Segoe UI", 12, "bold"))
        style.configure("Field.TLabel", background=panel, foreground="#b7c3cc", font=("Segoe UI", 9))
        style.configure("TButton", background="#222b32", foreground=text, padding=(14, 9), relief="flat", borderwidth=0, font=("Segoe UI", 10))
        style.map("TButton", background=[("active", "#2c3740"), ("pressed", "#1d252b")])
        style.configure("Accent.TButton", background=accent, foreground="#04120a", padding=(16, 10), font=("Segoe UI", 10, "bold"))
        style.configure("Danger.TButton", background=danger, foreground="#fff4f4", padding=(16, 10), font=("Segoe UI", 10, "bold"))
        style.configure(
            "TEntry",
            padding=(9, 6),
            insertcolor=text,
            relief="flat",
            borderwidth=1,
            fieldbackground=field,
            foreground=text,
            bordercolor=border,
            lightcolor=border,
            darkcolor=border,
        )
        style.map("TEntry", fieldbackground=[("focus", "#121a1f")], bordercolor=[("focus", "#3d9f70")])
        style.configure(
            "TCombobox",
            padding=(9, 6),
            relief="flat",
            borderwidth=1,
            fieldbackground=field,
            foreground=text,
            background=field,
            arrowcolor="#b7c3cc",
            bordercolor=border,
            lightcolor=border,
            darkcolor=border,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", field), ("focus", "#121a1f")],
            foreground=[("readonly", text)],
            selectbackground=[("readonly", field)],
            selectforeground=[("readonly", text)],
            bordercolor=[("focus", "#3d9f70")],
        )
        style.configure("TCheckbutton", background=panel, foreground=text, focuscolor=panel, padding=(0, 4))
        style.map("TCheckbutton", background=[("active", panel)], foreground=[("active", text)])
        style.configure("Child.Treeview", background="#11171b", foreground=text, fieldbackground="#11171b", rowheight=34, borderwidth=0)
        style.configure("Child.Treeview.Heading", background="#202930", foreground="#aebbc6", padding=(8, 8), font=("Segoe UI", 9, "bold"))
        style.map("Child.Treeview", background=[("selected", "#1f563b")], foreground=[("selected", "#ffffff")])

    def _build_layout(self) -> None:
        self.shell = ttk.Frame(self, padding=(18, 16))
        shell = self.shell
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(1, weight=1)
        shell.rowconfigure(1, weight=1)

        header = ttk.Frame(shell)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="CopyTraderAgent", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, text=self._t("subtitle"), style="SubTitle.TLabel").grid(row=1, column=0, sticky="w")
        self.status_label = ttk.Label(header, text=self._t("status_stopped"), style="SubTitle.TLabel")
        self.status_label.grid(row=0, column=1, rowspan=2, padx=(8, 14))
        ttk.Button(header, text=self._t("start"), style="Accent.TButton", command=self._start_engine).grid(row=0, column=2, rowspan=2, padx=(8, 0))
        ttk.Button(header, text=self._t("stop"), style="Danger.TButton", command=self._stop_engine).grid(row=0, column=3, rowspan=2, padx=(8, 0))

        left = ttk.Frame(shell, style="Panel.TFrame", padding=(14, 12))
        left.grid(row=1, column=0, sticky="nsw", padx=(0, 12))
        left.rowconfigure(1, weight=1)
        left.columnconfigure(0, weight=1)
        left.columnconfigure(1, weight=1)
        ttk.Label(left, text=self._t("children"), style="Section.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 9))
        self.child_tree = ttk.Treeview(left, columns=("enabled", "multiplier", "maps"), show="tree headings", style="Child.Treeview", height=18)
        self.child_tree.heading("#0", text=self._t("name"))
        self.child_tree.heading("enabled", text=self._t("enabled"))
        self.child_tree.heading("multiplier", text=self._t("multiplier"))
        self.child_tree.heading("maps", text=self._t("maps"))
        self.child_tree.column("#0", width=150)
        self.child_tree.column("enabled", width=58, anchor="center", stretch=False)
        self.child_tree.column("multiplier", width=70, anchor="center", stretch=False)
        self.child_tree.column("maps", width=62, anchor="center", stretch=False)
        self.child_tree.grid(row=1, column=0, columnspan=2, sticky="nsew")
        self.child_tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        ttk.Button(left, text=self._t("add_child"), command=self._add_child).grid(row=2, column=0, sticky="ew", pady=(10, 0), padx=(0, 6))
        ttk.Button(left, text=self._t("delete_child"), command=self._delete_child).grid(row=2, column=1, sticky="ew", pady=(10, 0), padx=(6, 0))

        right = ttk.Frame(shell)
        right.grid(row=1, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(3, weight=1)

        self.settings_panel = ttk.Frame(right, style="Panel.TFrame", padding=(14, 11))
        self.settings_panel.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self._build_settings_panel()

        self.master_panel = ttk.Frame(right, style="Panel.TFrame", padding=(14, 11))
        self.master_panel.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self._build_master_panel()

        self.child_panel = ttk.Frame(right, style="Panel.TFrame", padding=(14, 11))
        self.child_panel.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        self._build_child_panel()

        log_panel = ttk.Frame(right, style="Panel.TFrame", padding=(14, 11))
        log_panel.grid(row=3, column=0, sticky="nsew")
        log_panel.rowconfigure(1, weight=1)
        log_panel.columnconfigure(0, weight=1)
        ttk.Label(log_panel, text=self._t("logs"), style="Section.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 8))
        self.log_text = tk.Text(
            log_panel,
            height=18,
            bg="#080d10",
            fg="#d8e1e8",
            insertbackground="#e8edf2",
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground="#263039",
            highlightcolor="#3d9f70",
            padx=14,
            pady=10,
            font=("Cascadia Mono", 10),
        )
        self.log_text.grid(row=1, column=0, sticky="nsew")

    def _build_settings_panel(self) -> None:
        self.settings_panel.columnconfigure(1, weight=1)
        self.settings_panel.columnconfigure(3, weight=1)
        ttk.Label(self.settings_panel, text=self._t("global_settings"), style="Section.TLabel").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 9))
        self._combo(self.settings_panel, self.setting_vars, self._t("language"), "language", list(SUPPORTED_LANGUAGES), 1, 0)
        self._combo(self.settings_panel, self.setting_vars, self._t("run_mode"), "run_mode", ["local", "master_publisher", "child_executor"], 1, 2)
        self._entry(self.settings_panel, self.setting_vars, "Redis URL", "redis_url", 2, 0)
        self._entry(self.settings_panel, self.setting_vars, self._t("event_stream"), "event_stream", 2, 2)
        self._entry(self.settings_panel, self.setting_vars, self._t("result_stream"), "result_stream", 3, 0)
        self._entry(self.settings_panel, self.setting_vars, self._t("executor_start_id"), "executor_start_id", 3, 2)
        self._entry(self.settings_panel, self.setting_vars, self._t("poll_interval"), "poll_interval", 4, 0)
        self._entry(self.settings_panel, self.setting_vars, self._t("retry_count"), "retry_count", 4, 2)
        self._entry(self.settings_panel, self.setting_vars, self._t("retry_delay"), "retry_delay", 5, 0)
        self._combo(self.settings_panel, self.setting_vars, self._t("log_level"), "log_level", ["DEBUG", "INFO", "WARNING", "ERROR"], 5, 2)

    def _build_master_panel(self) -> None:
        self.master_panel.columnconfigure(1, weight=1)
        self.master_panel.columnconfigure(3, weight=1)
        ttk.Label(self.master_panel, text=self._t("master"), style="Section.TLabel").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 9))
        self._entry(self.master_panel, self.master_vars, self._t("mt5_path"), "mt5_path", 1, 0, columnspan=3)
        ttk.Button(self.master_panel, text=self._t("choose"), command=lambda: self._choose_path(self.master_vars["mt5_path"])).grid(row=1, column=3, sticky="ew", padx=(10, 0), pady=5)
        self._check(self.master_panel, self.master_vars, self._t("filter_magic"), "filter_by_magic", 2, 0)
        self._entry(self.master_panel, self.master_vars, self._t("master_magic"), "magic", 2, 2)

    def _build_child_panel(self) -> None:
        self.child_panel.columnconfigure(1, weight=1)
        self.child_panel.columnconfigure(3, weight=1)
        self.child_panel.rowconfigure(6, weight=1)
        ttk.Label(self.child_panel, text=self._t("child_config"), style="Section.TLabel").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 9))
        self._entry(self.child_panel, self.child_vars, self._t("display_name"), "name", 1, 0)
        self._entry(self.child_panel, self.child_vars, self._t("account"), "account", 1, 2)
        self._check(self.child_panel, self.child_vars, self._t("enabled"), "enabled", 2, 0)
        self._entry(self.child_panel, self.child_vars, self._t("lot_multiplier"), "lot_multiplier", 2, 2)
        self._entry(self.child_panel, self.child_vars, "Magic", "magic", 3, 0)
        self._entry(self.child_panel, self.child_vars, self._t("deviation"), "deviation", 3, 2)
        self._entry(self.child_panel, self.child_vars, self._t("comment_template"), "comment_template", 4, 0)
        self._entry(self.child_panel, self.child_vars, self._t("mt5_path"), "mt5_path", 5, 0, columnspan=3)
        ttk.Button(self.child_panel, text=self._t("choose"), command=lambda: self._choose_path(self.child_vars["mt5_path"])).grid(row=5, column=3, sticky="ew", padx=(10, 0), pady=5)
        ttk.Label(self.child_panel, text=self._t("symbol_map_help"), style="Field.TLabel").grid(row=6, column=0, columnspan=4, sticky="w", pady=(5, 4))
        self.symbol_map_text = tk.Text(self.child_panel, height=3, bg="#10161a", fg="#e7edf2", insertbackground="#e7edf2", relief="flat", padx=10, pady=6, font=("Cascadia Mono", 10))
        self.symbol_map_text.grid(row=7, column=0, columnspan=4, sticky="ew")
        ttk.Button(self.child_panel, text=self._t("save_config"), style="Accent.TButton", command=self._save_from_form).grid(row=8, column=0, sticky="ew", pady=(10, 0))
        ttk.Button(self.child_panel, text=self._t("test_config"), command=self._test_config).grid(row=8, column=1, columnspan=3, sticky="ew", padx=(10, 0), pady=(10, 0))

    def _entry(self, panel: ttk.Frame, store: dict[str, tk.Variable], label: str, key: str, row: int, col: int, columnspan: int = 1) -> None:
        ttk.Label(panel, text=label, style="Field.TLabel").grid(row=row, column=col, sticky="w", padx=(0, 10), pady=5)
        var = tk.StringVar()
        store[key] = var
        ttk.Entry(panel, textvariable=var).grid(row=row, column=col + 1, columnspan=columnspan, sticky="ew", padx=(0, 14 if col == 0 and columnspan == 1 else 0), pady=5)

    def _combo(self, panel: ttk.Frame, store: dict[str, tk.Variable], label: str, key: str, values: list[str], row: int, col: int) -> None:
        ttk.Label(panel, text=label, style="Field.TLabel").grid(row=row, column=col, sticky="w", padx=(0, 10), pady=5)
        var = tk.StringVar()
        store[key] = var
        ttk.Combobox(panel, textvariable=var, values=values, state="readonly").grid(row=row, column=col + 1, sticky="ew", padx=(0, 14 if col == 0 else 0), pady=5)

    def _check(self, panel: ttk.Frame, store: dict[str, tk.Variable], label: str, key: str, row: int, col: int) -> None:
        var = tk.BooleanVar()
        store[key] = var
        ttk.Checkbutton(panel, text=label, variable=var).grid(row=row, column=col, columnspan=2, sticky="w", pady=5)

    def _load_form(self) -> None:
        for key, var in self.setting_vars.items():
            var.set(str(self.config_data["settings"].get(key, "")))
        for key, var in self.master_vars.items():
            value = self.config_data["master"].get(key, "")
            var.set(bool(value) if isinstance(var, tk.BooleanVar) else str(value))

    def _refresh_children(self) -> None:
        self.child_tree.delete(*self.child_tree.get_children())
        for index, child in enumerate(self.config_data.get("children", [])):
            label = child.get("name") or child.get("account") or self._t("unnamed")
            enabled = self._t("yes") if child.get("enabled", True) else self._t("no")
            maps = len(child.get("symbol_map", {}) or {})
            self.child_tree.insert("", "end", iid=str(index), text=label, values=(enabled, child.get("lot_multiplier", 1.0), maps))

    def _select_child(self, index: int) -> None:
        children = self.config_data.get("children", [])
        if not children or self._selecting_child:
            return
        self._selecting_child = True
        try:
            self.selected_child_index = max(0, min(index, len(children) - 1))
            iid = str(self.selected_child_index)
            if self.child_tree.exists(iid) and self.child_tree.selection() != (iid,):
                self.child_tree.selection_set(iid)
            child = children[self.selected_child_index]
            for key, var in self.child_vars.items():
                value = child.get(key, DEFAULT_CONFIG["children"][0].get(key, ""))
                var.set(bool(value) if isinstance(var, tk.BooleanVar) else str(value))
            self.symbol_map_text.delete("1.0", "end")
            for master, mapped in (child.get("symbol_map", {}) or {}).items():
                self.symbol_map_text.insert("end", f"{master}={mapped}\n")
        finally:
            self._selecting_child = False

    def _on_tree_select(self, _event: object) -> None:
        if self._selecting_child:
            return
        selected = self.child_tree.selection()
        if selected:
            self._select_child(int(selected[0]))

    def _save_from_form(self) -> None:
        try:
            settings = self.config_data["settings"]
            previous_language = self.language
            settings["language"] = normalize_language(self.setting_vars["language"].get())
            settings["run_mode"] = self.setting_vars["run_mode"].get()
            settings["redis_url"] = self.setting_vars["redis_url"].get()
            settings["event_stream"] = self.setting_vars["event_stream"].get()
            settings["result_stream"] = self.setting_vars["result_stream"].get()
            settings["executor_start_id"] = self.setting_vars["executor_start_id"].get()
            settings["poll_interval"] = float(self.setting_vars["poll_interval"].get())
            settings["retry_count"] = int(self.setting_vars["retry_count"].get())
            settings["retry_delay"] = float(self.setting_vars["retry_delay"].get())
            settings["log_level"] = self.setting_vars["log_level"].get()
            master = self.config_data["master"]
            master["mt5_path"] = self.master_vars["mt5_path"].get()
            master["filter_by_magic"] = bool(self.master_vars["filter_by_magic"].get())
            master["magic"] = int(self.master_vars["magic"].get() or 0)

            children = self.config_data.setdefault("children", [])
            if not children:
                children.append(dict(DEFAULT_CONFIG["children"][0]))
            child = children[self.selected_child_index]
            for key, var in self.child_vars.items():
                raw = var.get()
                if key in {"lot_multiplier"}:
                    child[key] = float(raw)
                elif key in {"magic", "deviation"}:
                    child[key] = int(raw or 0)
                else:
                    child[key] = raw
            child["symbol_map"] = self._parse_symbol_map()
            self._validate_required_child_comments(children)
            save_config(self.config_data)
            self.language = normalize_language(settings["language"])
            if self.language != previous_language:
                self._rebuild_layout()
            else:
                self._refresh_children()
            self._log(self._t("config_saved"))
        except Exception as exc:
            messagebox.showerror(self._t("save_failed"), str(exc))

    def _validate_required_child_comments(self, children: list[dict[str, Any]]) -> None:
        problems = []
        for child in children:
            if not child.get("enabled", True):
                continue
            template = str(child.get("comment_template") or "").strip()
            if "{master_ticket}" not in template:
                problems.append(self._t("child_comment_required", name=child.get("name") or self._t("unnamed")))
        if problems:
            raise ValueError("\n".join(problems))

    def _rebuild_layout(self) -> None:
        self.setting_vars = {}
        self.master_vars = {}
        self.child_vars = {}
        self.shell.destroy()
        self._build_layout()
        self._load_form()
        self._refresh_children()
        self._select_child(self.selected_child_index)

    def _parse_symbol_map(self) -> dict[str, str]:
        result = {}
        for raw_line in self.symbol_map_text.get("1.0", "end").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise ValueError(self._t("symbol_map_error", line=line))
            master, child = [part.strip() for part in line.split("=", 1)]
            if master and child:
                result[master] = child
        return result

    def _add_child(self) -> None:
        self._save_from_form()
        child = dict(DEFAULT_CONFIG["children"][0])
        child["name"] = "New Child"
        child["account"] = ""
        self.config_data.setdefault("children", []).append(child)
        self._refresh_children()
        self._select_child(len(self.config_data["children"]) - 1)

    def _delete_child(self) -> None:
        children = self.config_data.get("children", [])
        if not children:
            return
        del children[self.selected_child_index]
        save_config(self.config_data)
        self._refresh_children()
        self._select_child(max(0, self.selected_child_index - 1))

    def _choose_path(self, var: tk.Variable) -> None:
        path = filedialog.askopenfilename(title=self._t("choose_terminal"), filetypes=[("MT5 Terminal", "terminal64.exe"), (self._t("executable"), "*.exe")])
        if path:
            var.set(path)

    def _test_config(self) -> None:
        self._save_from_form()
        problems = []
        mode = str(self.config_data["settings"].get("run_mode", "local"))
        if mode not in {"local", "master_publisher", "child_executor"}:
            problems.append(self._t("invalid_run_mode"))
        if mode in {"local", "master_publisher"} and not Path(self.config_data["master"].get("mt5_path", "")).exists():
            problems.append(self._t("master_path_missing"))
        if mode in {"local", "child_executor"}:
            for child in self.config_data.get("children", []):
                if child.get("enabled", True) and not child.get("symbol_map"):
                    problems.append(self._t("child_map_missing", name=child.get("name")))
                if child.get("enabled", True) and "{master_ticket}" not in str(child.get("comment_template") or ""):
                    problems.append(self._t("child_comment_required", name=child.get("name") or self._t("unnamed")))
                if child.get("enabled", True) and not Path(child.get("mt5_path", "")).exists():
                    problems.append(self._t("child_path_missing", name=child.get("name")))
        if problems:
            messagebox.showwarning(self._t("config_check"), "\n".join(problems))
        else:
            messagebox.showinfo(self._t("config_check"), self._t("config_ok"))

    def _start_engine(self) -> None:
        self._save_from_form()
        self.process_manager.start()
        self._refresh_status_loop()

    def _stop_engine(self) -> None:
        self.process_manager.stop()
        self._refresh_status_loop()

    def _drain_logs(self) -> None:
        while True:
            try:
                self._log(self.log_queue.get_nowait())
            except queue.Empty:
                break
        self.after(250, self._drain_logs)

    def _refresh_status_loop(self) -> None:
        self.status_label.configure(text=self._t("status_running") if self.process_manager.is_running() else self._t("status_stopped"))
        self.after(1000, self._refresh_status_loop)

    def _log(self, message: str) -> None:
        self.log_text.insert("end", message + "\n")
        max_lines = max(100, int(self.config_data.get("settings", {}).get("gui_log_max_lines") or 2000))
        line_count = int(float(self.log_text.index("end-1c")))
        if line_count > max_lines:
            self.log_text.delete("1.0", f"{line_count - max_lines + 1}.0")
        self.log_text.see("end")

    def _bring_to_front(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()
        self.attributes("-topmost", True)
        self.after(600, lambda: self.attributes("-topmost", False))

    def _on_close(self) -> None:
        if self.process_manager.is_running():
            if not messagebox.askyesno(self._t("exit"), self._t("exit_confirm")):
                return
        self.process_manager.stop()
        self.destroy()


def main() -> None:
    enable_dpi_awareness()
    app = ManagerApp()
    app.mainloop()
