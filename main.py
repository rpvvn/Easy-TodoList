# -*- coding: utf-8 -*-
"""
Easy-TodoList —— 桌面悬浮待办小组件。

视觉语言：iOS 液态玻璃（Liquid Glass）——半透明渐变玻璃底、顶部镜面高光、
渐变描边与弹性微交互；配合系统 Acrylic 模糊透出桌面壁纸。

界面结构（单窗口，上下两个圆角悬浮面板）：
- 顶部信息栏：应用 Logo + 「N个待办事项」计数，右侧蓝色渐变加号添加按钮、玻璃齿轮设置按钮；
- 下方主内容面板：「全部待办」标题、内嵌玻璃输入框、待办列表（点击标记完成）、
  空列表插画；右下角对勾（全部完成）/ 叉号（清除已完成）悬浮按钮。

保留能力：半透明磨砂圆角、系统托盘、开机自启、置顶、透明度/圆角调节、全局快捷键。
"""

from __future__ import annotations

import ctypes
import json
import logging
import math
import os
import sys
import time
import uuid
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QCloseEvent,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QIcon,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QColorDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtNetwork import (
    QLocalServer,
    QLocalSocket,
)

APP_ID = "Easy-TodoList.App"
APP_NAME = "Easy-TodoList"
APP_DISPLAY_NAME = "Easy-TodoList"
APP_VERSION = "1.7.0"

logger = logging.getLogger(APP_NAME)

# 单条待办标题最大长度（输入、加载时统一截断）
MAX_TODO_LENGTH = 200

# 项目仓库地址（设置面板 / 托盘菜单 / 页脚按钮都会跳转到此地址）
GITHUB_REPO_URL = "https://github.com/rpvvn/Easy-TodoList"

# 旧版本数据目录名（用于首次启动时迁移旧数据）
OLD_APP_NAME = "MaterialTodo"

AUTOSTART_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

# 单实例检测使用的本地 socket 名称（Windows 下映射为命名管道，Linux 下为 socket 文件）
SINGLE_INSTANCE_KEY = "Easy-TodoList.SingleInstance"
WM_HOTKEY = 0x0312
WM_SYSCOMMAND = 0x0112
WM_MOVING = 0x0216
SC_SIZE = 0xF000
SC_MOVE = 0xF010

# 全局快捷键修饰符与热键 ID
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
HOTKEY_ID_SHOW = 1
HOTKEY_ID_NEW_TODO = 2

# 窗体默认圆角（可配置）；窗口不再预留透明外边距，面板即窗口，磨砂背景与面板完全重合。
DEFAULT_CORNER_RADIUS = 28
WINDOW_OUTER_MARGIN = 0


# ---------------------------------------------------------------------------
# 颜色系统（iOS 液态玻璃 Liquid Glass：半透明渐变底 + 镜面高光 + 渐变描边）
# ---------------------------------------------------------------------------

DARK_COLORS = {
    "theme": "dark",
    "style": "liquid",
    "background": "#161820",
    "card": QColor(22, 24, 32, 184),
    "text": "#F5F5F7",
    "subtext": "#9C9CA8",
    "input": "rgba(255, 255, 255, 18)",
    "input_focus": "rgba(255, 255, 255, 34)",
    "surface": "#1F222C",
    "surface_hover": "rgba(255, 255, 255, 34)",
    "surface_active": "rgba(255, 255, 255, 54)",
    "surface_solid": "#1C1F29",
    "surface_alpha": "rgba(255, 255, 255, 18)",
    "surface_hover_alpha": "rgba(255, 255, 255, 40)",
    "panel_alpha": "rgba(26, 28, 38, 168)",
    # 液态玻璃专用 token
    "glass_top": "rgba(52, 58, 78, 150)",
    "glass_bottom": "rgba(17, 19, 27, 178)",
    "glass_sheen": "rgba(150, 185, 255, 46)",
    "glass_border_hi": "rgba(255, 255, 255, 132)",
    "glass_border_lo": "rgba(255, 255, 255, 18)",
    "glass_inner_shadow": "rgba(0, 0, 0, 104)",
    "card_sheen": 34,
    "border": "rgba(255, 255, 255, 26)",
    "border_strong": "rgba(255, 255, 255, 62)",
    "separator": "rgba(255, 255, 255, 22)",
    "primary": "#0A84FF",
    "primary_hover": "#409CFF",
    "primary_pressed": "#0070E0",
    "primary_soft": "rgba(10, 132, 255, 58)",
    "on_primary": "#FFFFFF",
    "secondary": "#5E5CE6",
    "track_off": "#48484A",
    "scroll": "rgba(255, 255, 255, 76)",
    "danger": "#FF453A",
    "danger_soft": "rgba(255, 69, 58, 52)",
    "success": "#30D158",
    "shadow": QColor(0, 0, 0, 150),
}

LIGHT_COLORS = {
    "theme": "light",
    "style": "liquid",
    "background": "#F2F3F8",
    "card": QColor(250, 251, 255, 176),
    "text": "#1C1C1E",
    "subtext": "#6E6E73",
    "input": "rgba(118, 118, 128, 18)",
    "input_focus": "rgba(255, 255, 255, 235)",
    "surface": "#F2F2F7",
    "surface_hover": "rgba(60, 60, 67, 24)",
    "surface_active": "rgba(60, 60, 67, 40)",
    "surface_solid": "#FFFFFF",
    "surface_alpha": "rgba(255, 255, 255, 150)",
    "surface_hover_alpha": "rgba(255, 255, 255, 225)",
    "panel_alpha": "rgba(250, 251, 255, 168)",
    # 液态玻璃专用 token
    "glass_top": "rgba(255, 255, 255, 188)",
    "glass_bottom": "rgba(240, 243, 250, 152)",
    "glass_sheen": "rgba(255, 255, 255, 235)",
    "glass_border_hi": "rgba(255, 255, 255, 245)",
    "glass_border_lo": "rgba(255, 255, 255, 110)",
    "glass_inner_shadow": "rgba(60, 60, 67, 40)",
    "card_sheen": 150,
    "border": "rgba(60, 60, 67, 26)",
    "border_strong": "rgba(60, 60, 67, 56)",
    "separator": "rgba(60, 60, 67, 30)",
    "primary": "#007AFF",
    "primary_hover": "#2E90FF",
    "primary_pressed": "#0062CC",
    "primary_soft": "rgba(0, 122, 255, 38)",
    "on_primary": "#FFFFFF",
    "secondary": "#5856D6",
    "track_off": "#D1D1D6",
    "scroll": "rgba(60, 60, 67, 86)",
    "danger": "#FF3B30",
    "danger_soft": "rgba(255, 59, 48, 34)",
    "success": "#34C759",
    "shadow": QColor(32, 40, 80, 80),
}

# 原版「默认主题」配色（v1.5.1 及更早版本的 Material 风格）完整保留，
# 供主题切换使用；额外补齐新版控件所需的 token，保证两套主题可无缝切换。
MATERIAL_DARK_COLORS = {
    "theme": "dark",
    "style": "default",
    "background": "#1C1F28",
    "card": QColor(24, 26, 33, 184),
    "text": "#EEF1F7",
    "subtext": "#9AA4B5",
    "input": "#191C23",
    "input_focus": "#222530",
    "surface": "#252934",
    "surface_hover": "#2D3340",
    "surface_active": "#343B4A",
    "surface_solid": "#222530",
    "surface_alpha": "rgba(37, 41, 52, 200)",
    "surface_hover_alpha": "rgba(45, 51, 64, 220)",
    "panel_alpha": "rgba(28, 31, 40, 205)",
    "glass_top": "rgba(28, 31, 40, 205)",
    "glass_bottom": "rgba(28, 31, 40, 205)",
    "glass_sheen": "rgba(255, 255, 255, 0)",
    "glass_border_hi": "rgba(255, 255, 255, 24)",
    "glass_border_lo": "rgba(255, 255, 255, 24)",
    "glass_inner_shadow": "rgba(0, 0, 0, 0)",
    "card_sheen": 0,
    "border": "rgba(255, 255, 255, 24)",
    "border_strong": "rgba(255, 255, 255, 44)",
    "separator": "rgba(255, 255, 255, 18)",
    "primary": "#5B7CFA",
    "primary_hover": "#7290FF",
    "primary_pressed": "#4A67E0",
    "primary_soft": "rgba(91, 124, 250, 42)",
    "on_primary": "#FFFFFF",
    "secondary": "#8B7CF8",
    "track_off": "#3B4250",
    "scroll": "rgba(255, 255, 255, 52)",
    "danger": "#FF6B6B",
    "danger_soft": "rgba(255, 107, 107, 32)",
    "success": "#69D68C",
    "shadow": QColor(0, 0, 0, 150),
}

MATERIAL_LIGHT_COLORS = {
    "theme": "light",
    "style": "default",
    "background": "#FCFDFF",
    "card": QColor(248, 250, 255, 184),
    "text": "#1B1D24",
    "subtext": "#6B7280",
    "input": "#FFFFFF",
    "input_focus": "#FFFFFF",
    "surface": "#F0F2F8",
    "surface_hover": "#E7EAF3",
    "surface_active": "#DCE1EE",
    "surface_solid": "#FFFFFF",
    "surface_alpha": "rgba(255, 255, 255, 215)",
    "surface_hover_alpha": "rgba(240, 242, 248, 240)",
    "panel_alpha": "rgba(252, 253, 255, 220)",
    "glass_top": "rgba(252, 253, 255, 220)",
    "glass_bottom": "rgba(252, 253, 255, 220)",
    "glass_sheen": "rgba(255, 255, 255, 0)",
    "glass_border_hi": "rgba(20, 24, 40, 22)",
    "glass_border_lo": "rgba(20, 24, 40, 22)",
    "glass_inner_shadow": "rgba(0, 0, 0, 0)",
    "card_sheen": 0,
    "border": "rgba(20, 24, 40, 22)",
    "border_strong": "rgba(20, 24, 40, 46)",
    "separator": "rgba(20, 24, 40, 18)",
    "primary": "#4F6BF5",
    "primary_hover": "#4160E8",
    "primary_pressed": "#3551D2",
    "primary_soft": "rgba(79, 107, 245, 32)",
    "on_primary": "#FFFFFF",
    "secondary": "#8B5CF6",
    "track_off": "#D8DCE8",
    "scroll": "rgba(20, 24, 40, 60)",
    "danger": "#E5484D",
    "danger_soft": "rgba(229, 72, 77, 28)",
    "success": "#2F9E5F",
    "shadow": QColor(32, 40, 80, 90),
}


# ---------------------------------------------------------------------------
# 配色方案（5 套内置色系 + 自定义颜色）
# 每套色系只定义 6 个种子色（主色/辅助色/背景/表面/文字/边框，深浅色各一组），
# 其余 token 由 _derive_palette 按当前界面样式与深浅模式统一推导。
# ---------------------------------------------------------------------------

SCHEME_KEYS = ("primary", "secondary", "background", "surface", "text", "border")
SCHEME_FIELD_LABELS = {
    "primary": "主色",
    "secondary": "辅助色",
    "background": "背景色",
    "surface": "表面色",
    "text": "文字色",
    "border": "边框色",
}
DEFAULT_COLOR_SCHEME = "classic"
CUSTOM_SCHEME_ID = "custom"

BUILTIN_COLOR_SCHEMES = {
    "classic": {
        "name": "经典蓝",
        "desc": "iOS 原生蓝 · 沉稳百搭",
        "seeds": {
            "dark": {
                "primary": "#0A84FF",
                "secondary": "#5E5CE6",
                "background": "#161820",
                "surface": "#1C1F29",
                "text": "#F5F5F7",
                "border": "#C8CEDE",
            },
            "light": {
                "primary": "#007AFF",
                "secondary": "#5856D6",
                "background": "#F2F3F8",
                "surface": "#FFFFFF",
                "text": "#1C1C1E",
                "border": "#5A5A63",
            },
        },
    },
    "forest": {
        "name": "森野绿",
        "desc": "自然有机 · 青绿配暖橙",
        "seeds": {
            "dark": {
                "primary": "#30D158",
                "secondary": "#F4A261",
                "background": "#0E1512",
                "surface": "#18231D",
                "text": "#F0F6F1",
                "border": "#9CC5AA",
            },
            "light": {
                "primary": "#1B7F4B",
                "secondary": "#D97A2B",
                "background": "#F3F7F2",
                "surface": "#FFFFFF",
                "text": "#16211A",
                "border": "#5B7A66",
            },
        },
    },
    "violet": {
        "name": "暮光紫",
        "desc": "柔和紫调 · 梦幻通透",
        "seeds": {
            "dark": {
                "primary": "#A78BFA",
                "secondary": "#F472B6",
                "background": "#12101C",
                "surface": "#1D1A2E",
                "text": "#F3F0FB",
                "border": "#9389B8",
            },
            "light": {
                "primary": "#6A48E0",
                "secondary": "#D6409F",
                "background": "#F5F3FB",
                "surface": "#FFFFFF",
                "text": "#1B1730",
                "border": "#6F6890",
            },
        },
    },
    "sunset": {
        "name": "落日橙",
        "desc": "暖橙珊瑚 · 热烈明快",
        "seeds": {
            "dark": {
                "primary": "#FF9F0A",
                "secondary": "#FF6482",
                "background": "#16110E",
                "surface": "#231A15",
                "text": "#FDF4EC",
                "border": "#CBA592",
            },
            "light": {
                "primary": "#C2410C",
                "secondary": "#D6407B",
                "background": "#FBF5F0",
                "surface": "#FFFFFF",
                "text": "#2A1A12",
                "border": "#8A6450",
            },
        },
    },
    "gold": {
        "name": "曜石金",
        "desc": "黑金质感 · 内敛奢华",
        "seeds": {
            "dark": {
                "primary": "#E3B45C",
                "secondary": "#C97B4A",
                "background": "#131210",
                "surface": "#201D18",
                "text": "#F7F2E7",
                "border": "#B5A688",
            },
            "light": {
                "primary": "#8A6414",
                "secondary": "#B05A2A",
                "background": "#F8F5EE",
                "surface": "#FFFFFF",
                "text": "#221D14",
                "border": "#7E6E55",
            },
        },
    },
}

COLOR_SCHEME_IDS = tuple(BUILTIN_COLOR_SCHEMES) + (CUSTOM_SCHEME_ID,)
COLOR_SCHEME_LABELS = {
    sid: spec["name"] for sid, spec in BUILTIN_COLOR_SCHEMES.items()
}
COLOR_SCHEME_LABELS[CUSTOM_SCHEME_ID] = "自定义"


# ---------------------------------------------------------------------------
# 配置与存储
# ---------------------------------------------------------------------------

UI_STYLES = ("default", "liquid")
DEFAULT_UI_STYLE = "liquid"
UI_STYLE_LABELS = {"default": "默认主题", "liquid": "液态玻璃"}

DEFAULT_SETTINGS = {
    "theme": "dark",
    "ui_style": DEFAULT_UI_STYLE,
    "color_scheme": DEFAULT_COLOR_SCHEME,
    "custom_colors": {},
    "opacity": 100,
    "topmost": False,
    "start_in_tray": False,
    "close_to_tray": True,
    "autostart": False,
    "corner_radius": DEFAULT_CORNER_RADIUS,
    "show_top_bar": True,
    "lock_position": False,
    "lock_size": False,
    "show_hotkey": "Ctrl+Alt+T",
    "new_todo_hotkey": "Ctrl+Alt+N",
    "geometry": None,
}


class Config:
    """负责 todos.json 与 settings.json 的读写。"""

    def __init__(self):
        base = os.environ.get("APPDATA")
        self.base_dir = (
            Path(base) / APP_NAME if base else Path.home() / f".{APP_NAME.lower()}"
        )
        self.todos_path = self.base_dir / "todos.json"
        self.settings_path = self.base_dir / "settings.json"
        self.settings = dict(DEFAULT_SETTINGS)
        self.todos: list[dict] = []
        self.notices: list[str] = []
        # todos.json 读取失败且尚未成功备份时为 True，此时拒绝覆盖写入
        self._todos_write_blocked = False
        # 存储失败回调（由界面层注入，用于提示用户）
        self.on_error = None
        self._migrate_old_data(base)
        self.load()

    def _migrate_old_data(self, base):
        """从旧版本 MaterialTodo 数据目录迁移到 Easy-TodoList（仅首次）。"""
        try:
            if self.base_dir.exists():
                return
            if not base:
                return
            old_dir = Path(base) / OLD_APP_NAME
            if not old_dir.exists():
                return
            self.base_dir.mkdir(parents=True, exist_ok=True)
            for name in ("todos.json", "settings.json"):
                src = old_dir / name
                if src.exists():
                    try:
                        (self.base_dir / name).write_bytes(src.read_bytes())
                    except OSError:
                        pass
        except OSError:
            pass

    def theme_mode(self) -> str:
        return "dark" if self.settings.get("theme") == "dark" else "light"

    def color_scheme(self) -> str:
        scheme = self.settings.get("color_scheme", DEFAULT_COLOR_SCHEME)
        return scheme if scheme in COLOR_SCHEME_IDS else DEFAULT_COLOR_SCHEME

    def custom_seed(self, mode: str | None = None) -> dict:
        """返回指定深浅模式下用户自定义的 6 个种子色（始终完整、已规范化）。"""
        mode = mode or self.theme_mode()
        defaults = BUILTIN_COLOR_SCHEMES[DEFAULT_COLOR_SCHEME]["seeds"][mode]
        seed = dict(defaults)
        data = self.settings.get("custom_colors")
        if isinstance(data, dict) and isinstance(data.get(mode), dict):
            for key in SCHEME_KEYS:
                hexv = _normalize_hex(data[mode].get(key))
                if hexv:
                    seed[key] = hexv
        return seed

    def ensure_custom_from(self, scheme_id: str):
        """首次进入自定义配色时，以当前内置色系为起点，避免切换瞬间的跳变。"""
        spec = BUILTIN_COLOR_SCHEMES.get(scheme_id)
        if spec is None:
            return
        defaults = _default_custom_colors()
        data = self.settings.get("custom_colors")
        if not isinstance(data, dict):
            data = defaults
        for mode in ("dark", "light"):
            cur = data.get(mode) if isinstance(data.get(mode), dict) else {}
            if all(
                _normalize_hex(cur.get(k)) == defaults[mode][k] for k in SCHEME_KEYS
            ):
                data[mode] = dict(spec["seeds"][mode])
        self.settings["custom_colors"] = data

    @property
    def colors(self) -> dict:
        theme = self.theme_mode()
        style = (
            "default"
            if self.settings.get("ui_style") == "default"
            else DEFAULT_UI_STYLE
        )
        scheme = self.color_scheme()
        custom_key = None
        if scheme == CUSTOM_SCHEME_ID:
            seed = self.custom_seed(theme)
            custom_key = tuple((k, seed[k]) for k in SCHEME_KEYS)
        return _resolve_palette(theme, style, scheme, custom_key)

    def _report(self, message: str):
        logger.warning(message)
        cb = self.on_error
        if cb is not None:
            try:
                cb(message)
            except Exception:
                logger.debug("on_error 回调执行失败", exc_info=True)

    def _backup_file(self, path: Path, tag: str) -> str | None:
        """把原文件按字节复制为带时间戳的备份，返回备份文件名；失败返回 None。"""
        try:
            raw = path.read_bytes()
        except OSError:
            return None
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = path.with_name(f"{path.name}.{tag}-{stamp}.bak")
        try:
            backup.write_bytes(raw)
        except OSError:
            return None
        return backup.name

    def load(self):
        try:
            self.base_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

        self._load_settings()

        try:
            opacity = int(self.settings.get("opacity", 100))
        except (TypeError, ValueError):
            opacity = 100
        self.settings["opacity"] = max(40, min(100, opacity))

        try:
            radius = int(self.settings.get("corner_radius", DEFAULT_CORNER_RADIUS))
        except (TypeError, ValueError):
            radius = DEFAULT_CORNER_RADIUS
        self.settings["corner_radius"] = max(8, min(40, radius))

        self.settings["theme"] = (
            "dark" if self.settings.get("theme") != "light" else "light"
        )
        self.settings["ui_style"] = (
            "default"
            if self.settings.get("ui_style") == "default"
            else DEFAULT_UI_STYLE
        )
        self.settings["color_scheme"] = self.color_scheme()
        self.settings["custom_colors"] = _sanitize_custom_colors(
            self.settings.get("custom_colors")
        )
        self.settings["topmost"] = bool(self.settings.get("topmost"))
        self.settings["start_in_tray"] = bool(self.settings.get("start_in_tray"))
        self.settings["close_to_tray"] = bool(self.settings.get("close_to_tray"))
        self.settings["autostart"] = bool(self.settings.get("autostart"))
        self.settings["show_top_bar"] = bool(self.settings.get("show_top_bar", True))
        self.settings["lock_position"] = bool(self.settings.get("lock_position"))
        self.settings["lock_size"] = bool(self.settings.get("lock_size"))
        self.settings["show_hotkey"] = str(
            self.settings.get("show_hotkey", "Ctrl+Alt+T")
        )
        self.settings["new_todo_hotkey"] = str(
            self.settings.get("new_todo_hotkey", "Ctrl+Alt+N")
        )

        self._load_todos()

    def _load_settings(self):
        path = self.settings_path
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            backup = self._backup_file(path, "corrupt")
            hint = f"，原文件已备份为 {backup}" if backup else ""
            self.notices.append(f"设置文件读取失败，已恢复默认设置{hint}（{exc}）。")
            return
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self.settings[key] = data[key]

    def _load_todos(self):
        path = self.todos_path
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._handle_todos_corrupt(f"待办数据文件读取失败（{exc}）")
            return
        raw_todos = data.get("todos") if isinstance(data, dict) else None
        if not isinstance(raw_todos, list):
            self._handle_todos_corrupt("待办数据文件格式异常")
            return

        clean: list[dict] = []
        seen: set[str] = set()
        for t in raw_todos:
            if not isinstance(t, dict):
                continue
            title = t.get("title")
            if title is None:
                continue
            if not isinstance(title, str):
                title = str(title)
            title = title.strip()[:MAX_TODO_LENGTH]
            if not title:
                continue
            tid = t.get("id")
            if not isinstance(tid, str) or not tid or tid in seen:
                tid = uuid.uuid4().hex[:14]
            seen.add(tid)
            completed_at = t.get("completed_at")
            clean.append(
                {
                    "id": tid,
                    "title": title,
                    "done": bool(t.get("done")),
                    "created_at": t["created_at"]
                    if isinstance(t.get("created_at"), str)
                    else "",
                    "completed_at": completed_at
                    if isinstance(completed_at, str) and completed_at
                    else None,
                    "updated_at": t["updated_at"]
                    if isinstance(t.get("updated_at"), str)
                    else "",
                }
            )
        self.todos = clean

    def _handle_todos_corrupt(self, reason: str):
        """读取失败：先把原文件备份下来，备份失败则本次运行禁止写入，避免覆盖丢失。"""
        self.todos = []
        backup = self._backup_file(self.todos_path, "corrupt")
        if backup:
            self.notices.append(f"{reason}，原文件已备份为 {backup}，本次从空列表开始。")
        else:
            self._todos_write_blocked = True
            self.notices.append(
                f"{reason}，且未能创建备份。为防止覆盖原数据，本次运行不会保存待办更改。"
            )

    def save_settings(self) -> bool:
        return self._atomic_write(self.settings_path, self.settings)

    def save_todos(self) -> bool:
        if self._todos_write_blocked:
            backup = self._backup_file(self.todos_path, "unreadable")
            if backup:
                self._todos_write_blocked = False
                self.notices.append(f"原待办文件已备份为 {backup}。")
            elif self.todos_path.exists():
                self._report("待办数据尚未成功备份，为避免覆盖原文件，本次未保存。")
                return False
            else:
                self._todos_write_blocked = False
        return self._atomic_write(self.todos_path, {"version": 1, "todos": self.todos})

    def _atomic_write(self, path: Path, payload) -> bool:
        tmp = path.with_suffix(path.suffix + ".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(text)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
            return True
        except (OSError, TypeError, ValueError) as exc:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            self._report(f"保存失败：{path.name}（{exc}）")
            return False


# ---------------------------------------------------------------------------
# Windows Acrylic / Blur 背景效果
# ---------------------------------------------------------------------------

if sys.platform == "win32":
    from ctypes import wintypes

    class _DWM_BLURBEHIND(ctypes.Structure):
        _fields_ = [
            ("dwFlags", ctypes.c_uint),
            ("fEnable", ctypes.c_int),
            ("hRgnBlur", wintypes.HRGN),
            ("fTransitionOnMaximized", ctypes.c_int),
        ]


def _is_native_windows() -> bool:
    """仅当运行在真实 Windows 窗口平台（非 offscreen 等测试平台）时返回 True。"""
    if sys.platform != "win32":
        return False
    app = QGuiApplication.instance()
    return bool(app) and app.platformName().lower().startswith("windows")


_gdi32_cache = None


def _gdi32():
    """懒加载并一次性配置 gdi32 函数签名。"""
    global _gdi32_cache
    if _gdi32_cache is None:
        gdi32 = ctypes.windll.gdi32
        gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
        gdi32.CreateRoundRectRgn.restype = wintypes.HRGN
        gdi32.CreateRectRgn.argtypes = [ctypes.c_int] * 4
        gdi32.CreateRectRgn.restype = wintypes.HRGN
        gdi32.CombineRgn.argtypes = [
            wintypes.HRGN,
            wintypes.HRGN,
            wintypes.HRGN,
            ctypes.c_int,
        ]
        gdi32.CombineRgn.restype = ctypes.c_int
        gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        gdi32.DeleteObject.restype = wintypes.BOOL
        _gdi32_cache = gdi32
    return _gdi32_cache


def _make_rounded_region(rects: list[tuple[int, int, int, int, int]]):
    """把多个 (x, y, w, h, radius) 物理像素圆角矩形合并为一个 HRGN（RGN_OR 并集）。"""
    if not rects:
        return None
    gdi32 = _gdi32()

    region = None
    for x, y, w, h, radius in rects:
        if w <= 0 or h <= 0:
            continue
        ellipse = max(2, int(radius) * 2)
        rgn = gdi32.CreateRoundRectRgn(x, y, x + w + 1, y + h + 1, ellipse, ellipse)
        if not rgn:
            continue
        if region is None:
            region = rgn
            continue
        combined = gdi32.CreateRectRgn(0, 0, 0, 0)
        if not combined or gdi32.CombineRgn(combined, region, rgn, 2) == 0:
            # 合并失败：保留原区域，只释放临时句柄
            if combined:
                gdi32.DeleteObject(combined)
            gdi32.DeleteObject(rgn)
            continue
        gdi32.DeleteObject(region)
        gdi32.DeleteObject(rgn)
        region = combined
    return region


class WindowsEffects:
    """用 DWM 区域模糊实现「仅在圆角面板内磨砂」，避免模糊溢出到圆角外或中间空隙。"""

    @staticmethod
    def apply_region_blur(hwnd: int, region) -> None:
        if sys.platform != "win32" or not hwnd or not region:
            return
        try:
            bb = _DWM_BLURBEHIND()
            bb.dwFlags = 1 | 2  # DWM_BB_ENABLE | DWM_BB_BLURREGION
            bb.fEnable = 1
            bb.hRgnBlur = region
            bb.fTransitionOnMaximized = 0
            enable_blur = ctypes.windll.dwmapi.DwmEnableBlurBehindWindow
            enable_blur.argtypes = [wintypes.HWND, ctypes.POINTER(_DWM_BLURBEHIND)]
            enable_blur.restype = ctypes.c_long
            enable_blur(wintypes.HWND(hwnd), ctypes.byref(bb))
        except Exception:
            logger.debug("DwmEnableBlurBehindWindow 调用失败", exc_info=True)


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            set_app_id = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
            set_app_id.argtypes = [ctypes.c_wchar_p]
            set_app_id.restype = ctypes.c_long
            set_app_id(APP_ID)
        except Exception:
            logger.debug("SetCurrentProcessExplicitAppUserModelID 调用失败", exc_info=True)


# ---------------------------------------------------------------------------
# 单实例守护（重复运行检测）
# ---------------------------------------------------------------------------


class SingleInstanceServer(QObject):
    """监听本地 socket：已有实例运行时，新实例把启动意图转发过来。"""

    show_requested = Signal()
    MAX_MESSAGE_BYTES = 16
    IDLE_TIMEOUT_MS = 1200

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_new_connection)
        self._conns: set = set()

    def listen(self) -> bool:
        if self._server.isListening():
            return True
        # 清理可能残留的 socket（Linux 下崩溃后可能遗留文件）
        QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
        ok = self._server.listen(SINGLE_INSTANCE_KEY)
        if ok and sys.platform != "win32":
            # 仅当前用户可访问该 socket
            try:
                os.chmod(self._server.fullServerName(), 0o600)
            except OSError:
                pass
        return ok

    def _on_new_connection(self):
        while True:
            conn = self._server.nextPendingConnection()
            if conn is None:
                break
            self._conns.add(conn)
            conn.readyRead.connect(lambda c=conn: self._on_ready_read(c))
            conn.disconnected.connect(lambda c=conn: self._drop_conn(c))
            # 只连接不发数据 / 发半截数据的客户端，超时后主动断开
            timer = QTimer(conn)
            timer.setSingleShot(True)
            timer.setInterval(self.IDLE_TIMEOUT_MS)
            timer.timeout.connect(conn.disconnectFromServer)
            timer.start()
            # 对端「写完立即断开」时，数据可能在信号连接前就已到达缓冲区
            if conn.bytesAvailable() > 0:
                self._on_ready_read(conn)

    def _on_ready_read(self, conn):
        try:
            data = bytes(conn.read(self.MAX_MESSAGE_BYTES))
        except RuntimeError:
            self._drop_conn(conn)
            return
        if not data:
            return
        msg = data.decode("utf-8", "replace").strip().lower()
        # 普通启动或显式 --show 时唤起主窗口；--hidden/--tray 或非法内容则保持现状
        if msg == "show":
            self.show_requested.emit()
        try:
            conn.disconnectFromServer()
        except RuntimeError:
            self._drop_conn(conn)

    def _drop_conn(self, conn):
        # 客户端「写完立即断开」时 disconnected 可能先于 readyRead 到达：
        # 丢弃前先把缓冲区里尚未来得及处理的字节读出来，避免丢失消息
        try:
            if conn.bytesAvailable() > 0:
                self._on_ready_read(conn)
        except RuntimeError:
            pass
        self._conns.discard(conn)
        try:
            conn.deleteLater()
        except RuntimeError:
            pass


def _notify_existing_instance(argv: list[str]) -> bool:
    """若已有实例在运行，把本次启动意图转发过去并返回 True。"""
    socket = QLocalSocket()
    socket.connectToServer(SINGLE_INSTANCE_KEY)
    if not socket.waitForConnected(250):
        return False
    force_hide = ("--hidden" in argv or "--tray" in argv) and "--show" not in argv
    socket.write(b"hide" if force_hide else b"show")
    socket.flush()
    socket.waitForBytesWritten(250)
    # 等待对端读取并主动断开：若写完立刻断开，服务端可能在 accept 之前就丢失连接与消息
    socket.waitForDisconnected(400)
    if socket.state() != QLocalSocket.LocalSocketState.UnconnectedState:
        socket.disconnectFromServer()
    return True


# ---------------------------------------------------------------------------
# 开机自启
# ---------------------------------------------------------------------------


def _autostart_command() -> str:
    exe = Path(sys.executable).resolve()
    if getattr(sys, "frozen", False):
        return f'"{exe}"'
    if sys.platform == "win32" and exe.name.lower() == "python.exe":
        pyw = exe.with_name("pythonw.exe")
        if pyw.exists():
            exe = pyw
    script = Path(__file__).resolve()
    return f'"{exe}" "{script}"'


def set_autostart(enabled: bool) -> tuple[bool, str]:
    command = _autostart_command()
    if sys.platform == "win32":
        try:
            import winreg

            key = winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER,
                AUTOSTART_RUN_KEY,
                0,
                winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE,
            )
            with key:
                if enabled:
                    winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
                else:
                    try:
                        winreg.DeleteValue(key, APP_NAME)
                    except FileNotFoundError:
                        pass
            return True, ""
        except OSError as exc:
            return False, str(exc)

    desktop_file = Path.home() / ".config" / "autostart" / "easy-todolist.desktop"
    try:
        if enabled:
            desktop_file.parent.mkdir(parents=True, exist_ok=True)
            desktop_file.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                f"Name={APP_DISPLAY_NAME}\n"
                f"Exec={command}\n"
                "X-GNOME-Autostart-enabled=true\n",
                encoding="utf-8",
            )
        else:
            desktop_file.unlink(missing_ok=True)
        return True, ""
    except OSError as exc:
        return False, str(exc)


def is_autostart_enabled() -> bool:
    if sys.platform == "win32":
        try:
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, AUTOSTART_RUN_KEY, 0, winreg.KEY_QUERY_VALUE
            )
            with key:
                winreg.QueryValueEx(key, APP_NAME)
            return True
        except OSError:
            return False
    return (Path.home() / ".config" / "autostart" / "easy-todolist.desktop").exists()


# ---------------------------------------------------------------------------
# 全局快捷键
# ---------------------------------------------------------------------------

_MOD_TO_TEXT = [
    (MOD_CONTROL, "Ctrl"),
    (MOD_ALT, "Alt"),
    (MOD_SHIFT, "Shift"),
    (MOD_WIN, "Win"),
]

_VK_TO_TEXT = {ord("A") + i: chr(ord("A") + i) for i in range(26)}
_VK_TO_TEXT.update({ord("0") + i: str(i) for i in range(10)})
for i in range(1, 13):
    _VK_TO_TEXT[0x70 + i - 1] = f"F{i}"  # VK_F1 = 0x70
_VK_TO_TEXT.update(
    {
        0x20: "Space",
        0x0D: "Enter",
        0x09: "Tab",
        0x2E: "Delete",
        0x25: "Left",
        0x26: "Up",
        0x27: "Right",
        0x28: "Down",
        0x21: "PageUp",
        0x22: "PageDown",
        0x23: "End",
        0x24: "Home",
    }
)

_TEXT_TO_VK: dict[str, int] = {}
for _vk, _text in _VK_TO_TEXT.items():
    _TEXT_TO_VK[_text] = _vk
    _TEXT_TO_VK[_text.lower()] = _vk


def parse_hotkey(text) -> tuple[int, int]:
    """解析 "Ctrl+Alt+T" 为 (modifiers, vk)。无效时返回 (0, 0)。"""
    mods = 0
    vk = 0
    if not text:
        return 0, 0
    parts = [p.strip() for p in text.split("+") if p.strip()]
    if not parts:
        return 0, 0
    for part in parts[:-1]:
        low = part.lower()
        if low in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif low == "alt":
            mods |= MOD_ALT
        elif low == "shift":
            mods |= MOD_SHIFT
        elif low in ("win", "windows", "cmd", "super"):
            mods |= MOD_WIN
        else:
            return 0, 0
    key = parts[-1]
    vk = _TEXT_TO_VK.get(key)
    if vk is None:
        if len(key) == 1:
            vk = ord(key.upper())
            if not (ord("A") <= vk <= ord("Z") or ord("0") <= vk <= ord("9")):
                return 0, 0
        else:
            return 0, 0
    return mods, vk


def format_hotkey(mods: int, vk: int) -> str:
    parts = [text for m, text in _MOD_TO_TEXT if mods & m]
    key = _VK_TO_TEXT.get(vk, "")
    if not key:
        return ""
    parts.append(key)
    return "+".join(parts)


def register_hotkey(hwnd: int, hotkey_id: int, text) -> bool:
    if not _is_native_windows():
        return False
    mods, vk = parse_hotkey(text)
    if not vk:
        return False
    try:
        user32 = ctypes.windll.user32
        user32.RegisterHotKey.argtypes = [
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.c_uint,
        ]
        user32.RegisterHotKey.restype = wintypes.BOOL
        return bool(user32.RegisterHotKey(wintypes.HWND(hwnd), hotkey_id, mods, vk))
    except Exception:
        logger.debug("RegisterHotKey 调用失败", exc_info=True)
        return False


def unregister_hotkey(hwnd: int, hotkey_id: int) -> None:
    if not _is_native_windows():
        return
    try:
        user32 = ctypes.windll.user32
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey(wintypes.HWND(hwnd), hotkey_id)
    except Exception:
        logger.debug("UnregisterHotKey 调用失败", exc_info=True)


def _qt_key_to_vk(e: QKeyEvent) -> int:
    key = e.key()
    if Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
        return ord("A") + (key - Qt.Key.Key_A)
    if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
        return ord("0") + (key - Qt.Key.Key_0)
    if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
        return 0x70 + (key - Qt.Key.Key_F1)
    m = {
        Qt.Key.Key_Space: 0x20,
        Qt.Key.Key_Return: 0x0D,
        Qt.Key.Key_Enter: 0x0D,
        Qt.Key.Key_Tab: 0x09,
        Qt.Key.Key_Delete: 0x2E,
        Qt.Key.Key_Up: 0x26,
        Qt.Key.Key_Down: 0x28,
        Qt.Key.Key_Left: 0x25,
        Qt.Key.Key_Right: 0x27,
        Qt.Key.Key_PageUp: 0x21,
        Qt.Key.Key_PageDown: 0x22,
        Qt.Key.Key_End: 0x23,
        Qt.Key.Key_Home: 0x24,
    }
    return m.get(key, 0)


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------


@lru_cache(maxsize=512)
def _parse_color_str(text: str) -> QColor:
    """解析 #RRGGBB / rgba(...) 字符串（结果缓存，避免每次绘制重复解析）。"""
    stripped = text.strip()
    if stripped.lower().startswith("rgba(") and stripped.endswith(")"):
        parts = [p.strip() for p in stripped[5:-1].split(",")]
        if len(parts) >= 3:
            try:
                r, g, b = int(parts[0]), int(parts[1]), int(parts[2])
                a = int(float(parts[3])) if len(parts) >= 4 else 255
                return QColor(r, g, b, a)
            except ValueError:
                pass
    return QColor(stripped)


def _parse_color(value) -> QColor:
    """把颜色配置转成 QColor，兼容 #RRGGBB / rgba(...) / QColor。

    始终返回新副本，调用方可以安全修改（如 setAlpha）。
    """
    if isinstance(value, QColor):
        return QColor(value)
    if isinstance(value, str):
        return QColor(_parse_color_str(value))
    return QColor(value)


def _mix_color(c1: QColor, c2: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        round(c1.red() + (c2.red() - c1.red()) * t),
        round(c1.green() + (c2.green() - c1.green()) * t),
        round(c1.blue() + (c2.blue() - c1.blue()) * t),
        round(c1.alpha() + (c2.alpha() - c1.alpha()) * t),
    )


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _with_alpha(color: QColor, alpha: int) -> QColor:
    c = QColor(color)
    c.setAlpha(max(0, min(255, int(alpha))))
    return c


# ---------------------------------------------------------------------------
# 配色推导：对比度计算 / 自动校正 / 完整 token 生成
# ---------------------------------------------------------------------------


def _hex_to_rgb(text) -> tuple[int, int, int] | None:
    if not isinstance(text, str):
        return None
    s = text.strip()
    if s.startswith("#"):
        s = s[1:]
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return None
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return None


def _normalize_hex(value) -> str | None:
    """把 #RGB / #RRGGBB / RRGGBB 规范为 #RRGGBB；非法值返回 None。"""
    rgb = _hex_to_rgb(value)
    if rgb is None:
        return None
    return "#%02X%02X%02X" % rgb


def _to_hex(color) -> str:
    q = _parse_color(color)
    return "#%02X%02X%02X" % (q.red(), q.green(), q.blue())


def _rgba(color, alpha: int) -> str:
    q = _parse_color(color)
    return f"rgba({q.red()}, {q.green()}, {q.blue()}, {max(0, min(255, int(alpha)))})"


def _linear_channel(v: float) -> float:
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _relative_luminance(color) -> float:
    q = _parse_color(color)
    r = _linear_channel(q.red() / 255.0)
    g = _linear_channel(q.green() / 255.0)
    b = _linear_channel(q.blue() / 255.0)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(c1, c2) -> float:
    """WCAG 2.x 对比度（1.0 ~ 21.0）。"""
    l1 = _relative_luminance(c1)
    l2 = _relative_luminance(c2)
    if l1 < l2:
        l1, l2 = l2, l1
    return (l1 + 0.05) / (l2 + 0.05)


def _color_distance(c1: QColor, c2: QColor) -> int:
    return abs(c1.red() - c2.red()) + abs(c1.green() - c2.green()) + abs(c1.blue() - c2.blue())


def _ensure_contrast(fg, backgrounds, min_ratio: float) -> str:
    """保证 fg 相对所有 backgrounds 的对比度 ≥ min_ratio。

    不足时朝黑或白做最小幅度混合（取改动更小且能达标的方向），返回 #RRGGBB。
    """
    fg_hex = _normalize_hex(fg)
    if fg_hex is None:
        return "#000000"
    bg_hexes = [_normalize_hex(b) or "#000000" for b in backgrounds]
    if not bg_hexes:
        return fg_hex
    fg_q = QColor(fg_hex)

    def worst(col) -> float:
        return min(_contrast_ratio(col, b) for b in bg_hexes)

    if worst(fg_q) >= min_ratio:
        return fg_hex

    best: tuple[int, str] | None = None
    for target in (QColor(255, 255, 255), QColor(0, 0, 0)):
        if worst(target) < min_ratio:
            continue
        lo, hi = 0.0, 1.0
        for _ in range(18):
            mid = (lo + hi) / 2.0
            if worst(_mix_color(fg_q, target, mid)) >= min_ratio:
                hi = mid
            else:
                lo = mid
        cand_q = _mix_color(fg_q, target, hi)
        dist = _color_distance(cand_q, fg_q)
        if best is None or dist < best[0]:
            best = (dist, _to_hex(cand_q))
    return best[1] if best is not None else fg_hex


def _resolve_primary_pair(primary_raw: str, bg_hex: str) -> tuple[str, str]:
    """返回 (校正后的主色, 主色上的前景色)：主色相对背景 ≥3:1，前景色相对主色 ≥3:1。"""
    primary_hex = _ensure_contrast(primary_raw, [bg_hex], 3.0)
    white = "#FFFFFF"
    ink = "#11141A"
    on_primary = (
        white
        if _contrast_ratio(white, primary_hex) >= 3.0
        else ink
    )
    return primary_hex, on_primary


def _default_custom_colors() -> dict:
    seeds = BUILTIN_COLOR_SCHEMES[DEFAULT_COLOR_SCHEME]["seeds"]
    return {mode: dict(seeds[mode]) for mode in ("dark", "light")}


def _sanitize_custom_colors(raw) -> dict:
    """校验持久化的自定义配色：缺失/非法的字段回退为经典色系种子色。"""
    result = _default_custom_colors()
    if not isinstance(raw, dict):
        return result
    for mode in ("dark", "light"):
        src = raw.get(mode)
        if not isinstance(src, dict):
            continue
        for key in SCHEME_KEYS:
            hexv = _normalize_hex(src.get(key))
            if hexv:
                result[mode][key] = hexv
    return result


@lru_cache(maxsize=64)
def _resolve_palette(theme: str, style: str, scheme_id: str, custom_key) -> dict:
    """解析最终调色板（结果缓存，绘制路径可高频读取）。返回的 dict 视为只读。"""
    dark = theme == "dark"
    if style == "default":
        base = MATERIAL_DARK_COLORS if dark else MATERIAL_LIGHT_COLORS
    else:
        base = DARK_COLORS if dark else LIGHT_COLORS
    if scheme_id == DEFAULT_COLOR_SCHEME:
        return base
    if scheme_id == CUSTOM_SCHEME_ID:
        if custom_key:
            seeds = dict(custom_key)
        else:
            seeds = BUILTIN_COLOR_SCHEMES[DEFAULT_COLOR_SCHEME]["seeds"][theme]
    else:
        seeds = BUILTIN_COLOR_SCHEMES[scheme_id]["seeds"][theme]
    return _derive_palette(base, seeds, scheme_id)


def _derive_palette(base: dict, seeds: dict, scheme_id: str) -> dict:
    """由 6 个种子色推导完整 token 体系。

    - 保留 base 的深浅模式与界面样式（液态玻璃 / 默认主题）结构；
    - 文字自动保证相对背景、表面 ≥4.5:1，主色相对背景 ≥3:1，主色前景相对主色 ≥3:1；
    - 派生 hover/pressed/soft、玻璃高光/描边、输入框、轨道、滚动条等全部 token。
    """
    dark = base.get("theme") == "dark"
    liquid = base.get("style") != "default"
    bg_hex = _normalize_hex(seeds.get("background")) or ("#161820" if dark else "#F2F3F8")
    surface_hex = _normalize_hex(seeds.get("surface")) or bg_hex
    text_raw = _normalize_hex(seeds.get("text")) or ("#F5F5F7" if dark else "#1C1C1E")
    primary_raw = _normalize_hex(seeds.get("primary")) or ("#0A84FF" if dark else "#007AFF")
    secondary_raw = _normalize_hex(seeds.get("secondary")) or primary_raw
    border_raw = _normalize_hex(seeds.get("border")) or ("#C8CEDE" if dark else "#3C3C43")

    bg = QColor(bg_hex)
    surface = QColor(surface_hex)
    white = QColor(255, 255, 255)
    black = QColor(0, 0, 0)

    text_hex = _ensure_contrast(text_raw, [bg_hex, surface_hex], 4.5)
    text = QColor(text_hex)
    primary_hex, on_primary = _resolve_primary_pair(primary_raw, bg_hex)
    primary = QColor(primary_hex)
    secondary_hex = _ensure_contrast(secondary_raw, [bg_hex], 2.0)
    secondary = QColor(secondary_hex)
    border = QColor(border_raw)

    subtext_hex = _ensure_contrast(
        _to_hex(_mix_color(text, bg, 0.34)), [bg_hex, surface_hex], 4.5
    )

    hover = _mix_color(primary, white, 0.18 if dark else 0.14)
    if _contrast_ratio(hover, on_primary) < 3.0:
        hover = _mix_color(primary, white, 0.06)
    if _contrast_ratio(hover, on_primary) < 3.0:
        hover = QColor(primary)
    pressed = _mix_color(primary, black, 0.15)
    if _contrast_ratio(pressed, on_primary) < 3.0:
        pressed = _mix_color(primary, black, 0.06)
    if _contrast_ratio(pressed, on_primary) < 3.0:
        pressed = QColor(primary)

    base_card = base.get("card")
    card_alpha = base_card.alpha() if isinstance(base_card, QColor) else (184 if dark else 176)

    palette = dict(base)
    palette.update(
        {
            "scheme": scheme_id,
            "background": bg_hex,
            "primary": primary_hex,
            "primary_hover": _to_hex(hover),
            "primary_pressed": _to_hex(pressed),
            "primary_soft": _rgba(primary, 58 if dark else 38),
            "on_primary": on_primary,
            "secondary": secondary_hex,
            "text": text_hex,
            "subtext": subtext_hex,
            "surface": surface_hex,
            "surface_solid": surface_hex,
            "card": QColor(surface.red(), surface.green(), surface.blue(), card_alpha),
            "border": _rgba(border, 30 if dark else 28),
            "border_strong": _rgba(border, 82 if dark else 72),
            "separator": _rgba(border, 24 if dark else 28),
            "scroll": _rgba(_mix_color(text, bg, 0.35), 80 if dark else 84),
            "track_off": _to_hex(_mix_color(surface, text, 0.26 if dark else 0.16)),
            "shadow": base.get("shadow", QColor(0, 0, 0, 150)),
        }
    )

    if liquid:
        if dark:
            palette.update(
                {
                    "glass_top": _rgba(_mix_color(_mix_color(bg, white, 0.14), primary, 0.08), 152),
                    "glass_bottom": _rgba(_mix_color(bg, black, 0.26), 184),
                    "glass_sheen": _rgba(_mix_color(primary, white, 0.52), 46),
                    "glass_border_hi": _rgba(_mix_color(white, primary, 0.08), 132),
                    "glass_border_lo": _rgba(_mix_color(white, primary, 0.22), 20),
                    "glass_inner_shadow": _rgba(black, 104),
                    "card_sheen": 34,
                    "panel_alpha": _rgba(_mix_color(bg, primary, 0.04), 176),
                    "surface_alpha": _rgba(white, 18),
                    "surface_hover_alpha": _rgba(white, 40),
                    "surface_hover": _rgba(white, 44),
                    "surface_active": _rgba(white, 54),
                    "input": _rgba(_mix_color(white, primary, 0.05), 18),
                    "input_focus": _rgba(_mix_color(white, primary, 0.05), 34),
                }
            )
        else:
            palette.update(
                {
                    "glass_top": _rgba(_mix_color(white, bg, 0.18), 190),
                    "glass_bottom": _rgba(
                        _mix_color(_mix_color(bg, white, 0.50), primary, 0.03), 156
                    ),
                    "glass_sheen": _rgba(_mix_color(white, secondary, 0.05), 235),
                    "glass_border_hi": _rgba(_mix_color(white, primary, 0.05), 246),
                    "glass_border_lo": _rgba(_mix_color(white, primary, 0.08), 118),
                    "glass_inner_shadow": _rgba(text, 36),
                    "card_sheen": 150,
                    "panel_alpha": _rgba(_mix_color(white, bg, 0.25), 178),
                    "surface_alpha": _rgba(_mix_color(white, bg, 0.15), 152),
                    "surface_hover_alpha": _rgba(white, 228),
                    "surface_hover": _rgba(text, 24),
                    "surface_active": _rgba(text, 40),
                    "input": _rgba(_mix_color(text, surface, 0.35), 20),
                    "input_focus": _rgba(white, 236),
                }
            )
    elif dark:
        panel = _rgba(_mix_color(bg, primary, 0.04), 208)
        palette.update(
            {
                "glass_top": panel,
                "glass_bottom": panel,
                "glass_sheen": "rgba(255, 255, 255, 0)",
                "glass_border_hi": _rgba(border, 24),
                "glass_border_lo": _rgba(border, 24),
                "glass_inner_shadow": "rgba(0, 0, 0, 0)",
                "card_sheen": 0,
                "panel_alpha": panel,
                "surface_alpha": _rgba(_mix_color(surface, bg, 0.10), 204),
                "surface_hover_alpha": _rgba(_mix_color(surface, text, 0.08), 224),
                "surface_hover": _to_hex(_mix_color(surface, text, 0.10)),
                "surface_active": _to_hex(_mix_color(surface, text, 0.18)),
                "input": _to_hex(_mix_color(bg, black, 0.14)),
                "input_focus": _to_hex(_mix_color(surface, text, 0.05)),
            }
        )
    else:
        panel = _rgba(_mix_color(white, bg, 0.30), 224)
        palette.update(
            {
                "glass_top": panel,
                "glass_bottom": panel,
                "glass_sheen": "rgba(255, 255, 255, 0)",
                "glass_border_hi": _rgba(border, 22),
                "glass_border_lo": _rgba(border, 22),
                "glass_inner_shadow": "rgba(0, 0, 0, 0)",
                "card_sheen": 0,
                "panel_alpha": panel,
                "surface_alpha": _rgba(_mix_color(white, bg, 0.12), 218),
                "surface_hover_alpha": _rgba(_mix_color(surface, text, 0.05), 240),
                "surface_hover": _to_hex(_mix_color(surface, text, 0.06)),
                "surface_active": _to_hex(_mix_color(surface, text, 0.12)),
                "input": _to_hex(_mix_color(surface, white, 0.80)),
                "input_focus": _to_hex(_mix_color(surface, white, 0.92)),
            }
        )
    return palette


def _paint_glass_surface(
    p: QPainter,
    path: QPainterPath,
    rect: QRectF,
    c: dict,
    fill_top=None,
    fill_bottom=None,
    sheen_strength: float = 1.0,
    shadow_strength: float = 1.0,
) -> None:
    """绘制液态玻璃质感：渐变半透明底 + 左上柔光 + 底部内阴影 + 顶部镜面高光 + 渐变描边。

    所有层级都在同一圆角路径内完成，保证圆角边缘干净、有玻璃厚度感。
    """
    top = _parse_color(fill_top if fill_top is not None else c["glass_top"])
    bottom = _parse_color(fill_bottom if fill_bottom is not None else c["glass_bottom"])

    # 1) 主体渐变填充
    fill = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    fill.setColorAt(0.0, top)
    fill.setColorAt(0.55, _mix_color(top, bottom, 0.62))
    fill.setColorAt(1.0, bottom)
    p.fillPath(path, QBrush(fill))

    p.save()
    p.setClipPath(path)

    # 2) 左上方向的环境柔光（模拟光线穿过玻璃的折射感）
    sheen = _parse_color(c["glass_sheen"])
    if sheen.alpha() > 0 and sheen_strength > 0:
        center = QPointF(rect.left() + rect.width() * 0.26, rect.top())
        radius = max(rect.width(), rect.height()) * 0.92
        glow = QRadialGradient(center, radius)
        glow.setColorAt(0.0, _with_alpha(sheen, sheen.alpha() * sheen_strength))
        glow.setColorAt(0.55, _with_alpha(sheen, sheen.alpha() * sheen_strength * 0.28))
        glow.setColorAt(1.0, _with_alpha(sheen, 0))
        p.fillPath(path, QBrush(glow))

    # 3) 底部内阴影：把路径微微上移后描边，被裁剪后只在底缘留下暗线
    shadow = _parse_color(c["glass_inner_shadow"])
    if shadow.alpha() > 0 and shadow_strength > 0:
        p.save()
        p.translate(0, -1.6)
        p.setPen(
            QPen(_with_alpha(shadow, shadow.alpha() * shadow_strength), 2.6)
        )
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.restore()

    # 4) 顶部内缘镜面高光：路径下移 1.2px 后描边，只在顶缘显现
    hi = _parse_color(c["glass_border_hi"])
    hi_grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    hi_grad.setColorAt(0.0, hi)
    hi_grad.setColorAt(0.42, _with_alpha(hi, hi.alpha() * 0.42))
    hi_grad.setColorAt(1.0, _with_alpha(hi, 0))
    p.save()
    p.translate(0, 1.2)
    p.setPen(QPen(QBrush(hi_grad), 1.8))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    p.restore()
    p.restore()

    # 5) 外描边：左上亮、右下淡的渐变细线
    lo = _parse_color(c["glass_border_lo"])
    border = QLinearGradient(rect.topLeft(), rect.bottomRight())
    border.setColorAt(0.0, _mix_color(lo, hi, 0.72))
    border.setColorAt(0.5, lo)
    border.setColorAt(1.0, _with_alpha(lo, lo.alpha() * 0.6))
    p.setPen(QPen(QBrush(border), 1.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)


def _paint_glass_circle(
    p: QPainter,
    rect: QRectF,
    c: dict,
    hover: float = 0.0,
    press: float = 0.0,
    primary: bool = False,
    danger: bool = False,
) -> QColor:
    """绘制玻璃圆形按钮底（返回图标前景色）。hover/press 为 0..1 动画进度。"""
    path = QPainterPath()
    path.addEllipse(rect)
    cx = rect.center().x()
    h = rect.height()

    if primary:
        if hover > 0.01:
            glow = _with_alpha(_parse_color(c["primary"]), 64 * hover)
            p.setPen(QPen(glow, 3.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(rect.adjusted(0.5, 0.5, -0.5, -0.5))
        top = _mix_color(
            _parse_color(c["primary_hover"]), QColor(255, 255, 255), 0.14 * hover
        )
        bottom = _parse_color(c["primary"])
        if press > 0:
            bottom = _mix_color(bottom, _parse_color(c["primary_pressed"]), press)
        fill = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        fill.setColorAt(0.0, top)
        fill.setColorAt(1.0, bottom)
        p.fillPath(path, QBrush(fill))
        hl = QRadialGradient(QPointF(cx, rect.top() + h * 0.16), rect.width() * 0.62)
        hl.setColorAt(0.0, QColor(255, 255, 255, 100))
        hl.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(path, QBrush(hl))
        p.setPen(QPen(QColor(255, 255, 255, 86), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        return _parse_color(c["on_primary"])

    base_fill = _mix_color(
        _parse_color(c["surface_alpha"]),
        _parse_color(c["surface_hover_alpha"]),
        hover,
    )
    if press > 0:
        base_fill = _mix_color(base_fill, _parse_color(c["surface_active"]), press * 0.45)
    border = _mix_color(
        _parse_color(c["border"]), _parse_color(c["border_strong"]), hover
    )
    fg = _parse_color(c["text"])
    sheen_alpha = 56.0
    if danger and hover > 0:
        base_fill = _mix_color(base_fill, _parse_color(c["danger"]), hover)
        border = _mix_color(border, _parse_color(c["danger"]), hover)
        # 危险态始终过渡到白色图标（与 on_primary 的明暗无关）
        fg = _mix_color(_parse_color(c["text"]), QColor(255, 255, 255), hover)
        sheen_alpha = 56.0 * (1.0 - 0.6 * hover)

    p.fillPath(path, QBrush(base_fill))
    p.save()
    p.setClipPath(path)
    hl = QRadialGradient(QPointF(cx, rect.top() + h * 0.10), rect.width() * 0.78)
    hl.setColorAt(0.0, QColor(255, 255, 255, int(sheen_alpha + 26 * hover)))
    hl.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.fillPath(path, QBrush(hl))
    p.restore()
    p.setPen(QPen(border, 1.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    return fg


def _draw_app_logo(p: QPainter, rect: QRectF, colors: dict) -> None:
    """绘制 app.ico 同款 logo：圆角方块 + 白色对勾（液态玻璃带渐变与高光，默认主题为纯色）。"""
    path = QPainterPath()
    radius = rect.width() * 0.29
    path.addRoundedRect(rect, radius, radius)
    primary = _parse_color(colors["primary"])
    if colors.get("style") == "default":
        # 原版默认主题：纯色圆角方块 + 白色对勾
        p.fillPath(path, QBrush(primary))
    else:
        # 主色 → 辅助色的双色渐变，底部略压暗增加玻璃厚度感
        secondary = _parse_color(colors.get("secondary") or colors["primary"])
        top = _mix_color(primary, QColor(255, 255, 255), 0.30)
        bottom = _mix_color(
            _mix_color(primary, secondary, 0.55), QColor(4, 18, 54), 0.14
        )
        grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        grad.setColorAt(0.0, top)
        grad.setColorAt(0.5, primary)
        grad.setColorAt(1.0, bottom)
        p.fillPath(path, QBrush(grad))
        p.save()
        p.setClipPath(path)
        hl = QRadialGradient(
            QPointF(rect.left() + rect.width() * 0.3, rect.top()),
            rect.width() * 0.85,
        )
        hl.setColorAt(0.0, QColor(255, 255, 255, 96))
        hl.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(path, QBrush(hl))
        p.restore()
    pen = QPen(
        _parse_color(colors["on_primary"]),
        max(2.0, rect.width() * 0.11),
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    check = QPainterPath()
    check.moveTo(rect.x() + rect.width() * 0.28, rect.y() + rect.height() * 0.52)
    check.lineTo(rect.x() + rect.width() * 0.43, rect.y() + rect.height() * 0.67)
    check.lineTo(rect.x() + rect.width() * 0.72, rect.y() + rect.height() * 0.35)
    p.drawPath(check)


def _make_icon(colors: dict) -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    _draw_app_logo(p, QRectF(4, 4, 56, 56), colors)
    p.end()
    return QIcon(pix)


# ---------------------------------------------------------------------------
# 矢量图标
# ---------------------------------------------------------------------------


def _draw_vector_icon(p: QPainter, kind: str, rect: QRectF, color: QColor) -> None:
    """在 rect 内用矢量路径绘制图标（清晰、抗锯齿、随主题变色）。"""
    w = rect.width()
    h = rect.height()
    sw = max(1.3, w * 0.085)
    pen = QPen(
        color,
        sw,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )

    def pt(fx: float, fy: float) -> QPointF:
        return QPointF(rect.x() + w * fx, rect.y() + h * fy)

    cx = rect.x() + w * 0.5
    cy = rect.y() + h * 0.5

    if kind == "minus":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(pt(0.28, 0.5), pt(0.72, 0.5))
    elif kind == "close":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(pt(0.30, 0.30), pt(0.70, 0.70))
        p.drawLine(pt(0.70, 0.30), pt(0.30, 0.70))
    elif kind == "plus":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(pt(0.5, 0.24), pt(0.5, 0.76))
        p.drawLine(pt(0.24, 0.5), pt(0.76, 0.5))
    elif kind == "plus_filled":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(color))
        p.drawRoundedRect(
            QRectF(rect.x() + w * 0.42, rect.y() + h * 0.20, w * 0.16, h * 0.60),
            w * 0.05,
            w * 0.05,
        )
        p.drawRoundedRect(
            QRectF(rect.x() + w * 0.20, rect.y() + h * 0.42, w * 0.60, h * 0.16),
            w * 0.05,
            w * 0.05,
        )
    elif kind == "check":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.moveTo(pt(0.26, 0.52).x(), pt(0.26, 0.52).y())
        path.lineTo(pt(0.44, 0.70).x(), pt(0.44, 0.70).y())
        path.lineTo(pt(0.74, 0.32).x(), pt(0.74, 0.32).y())
        p.drawPath(path)
    elif kind == "chevron_left":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.moveTo(pt(0.60, 0.24).x(), pt(0.60, 0.24).y())
        path.lineTo(pt(0.36, 0.50).x(), pt(0.36, 0.50).y())
        path.lineTo(pt(0.60, 0.76).x(), pt(0.60, 0.76).y())
        p.drawPath(path)
    elif kind == "sun":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        r_in = w * 0.17
        r_out = w * 0.28
        for i in range(8):
            a = math.radians(i * 45)
            p.drawLine(
                QPointF(cx + math.cos(a) * r_in, cy + math.sin(a) * r_in),
                QPointF(cx + math.cos(a) * r_out, cy + math.sin(a) * r_out),
            )
        p.drawEllipse(QPointF(cx, cy), w * 0.115, w * 0.115)
    elif kind == "moon":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(color))
        r = w * 0.26
        path = QPainterPath()
        path.addEllipse(QPointF(cx, cy), r, r)
        bite = QPainterPath()
        bite.addEllipse(QPointF(cx + r * 0.55, cy - r * 0.48), r * 0.85, r * 0.85)
        p.drawPath(path.subtracted(bite))
    elif kind == "pin":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(color))
        path = QPainterPath()
        path.addRoundedRect(
            QRectF(rect.x() + w * 0.36, rect.y() + h * 0.12, w * 0.28, h * 0.30),
            w * 0.07,
            w * 0.07,
        )
        path.moveTo(rect.x() + w * 0.41, rect.y() + h * 0.42)
        path.lineTo(rect.x() + w * 0.59, rect.y() + h * 0.42)
        path.lineTo(cx, rect.y() + h * 0.90)
        path.closeSubpath()
        p.drawPath(path)
    elif kind in ("lock", "unlock"):
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        body = QRectF(rect.x() + w * 0.26, rect.y() + h * 0.46, w * 0.48, h * 0.38)
        p.drawRoundedRect(body, w * 0.09, w * 0.09)
        arc = QRectF(rect.x() + w * 0.30, rect.y() + h * 0.14, w * 0.40, h * 0.38)
        if kind == "unlock":
            p.drawArc(arc, 180 * 16, -150 * 16)
        else:
            p.drawArc(arc, 180 * 16, -180 * 16)
        p.drawLine(QPointF(cx, rect.y() + h * 0.58), QPointF(cx, rect.y() + h * 0.68))
        p.drawEllipse(QPointF(cx, rect.y() + h * 0.73), w * 0.045, w * 0.045)
    elif kind == "gear":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        r0 = w * 0.19
        r1 = w * 0.28
        for i in range(8):
            a = math.radians(i * 45 + 22.5)
            p.drawLine(
                QPointF(cx + math.cos(a) * r0, cy + math.sin(a) * r0),
                QPointF(cx + math.cos(a) * r1, cy + math.sin(a) * r1),
            )
        p.drawEllipse(QPointF(cx, cy), w * 0.16, w * 0.16)
        p.drawEllipse(QPointF(cx, cy), w * 0.06, w * 0.06)
    elif kind == "gear_filled":
        # 彩色实心齿轮（类似 ⚙️）
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(color))
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.OddEvenFill)
        path.addEllipse(QPointF(cx, cy), w * 0.20, w * 0.20)
        r_mid = w * 0.27
        r_tooth = w * 0.075
        for i in range(8):
            a = math.radians(i * 45 + 22.5)
            path.addEllipse(
                QPointF(cx + math.cos(a) * r_mid, cy + math.sin(a) * r_mid),
                r_tooth,
                r_tooth,
            )
        path.addEllipse(QPointF(cx, cy), w * 0.085, w * 0.085)
        p.drawPath(path)
    elif kind == "pencil":
        # 铅笔（类似 ✏️）
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(pt(0.30, 0.70), pt(0.58, 0.42))
        p.drawLine(pt(0.58, 0.42), pt(0.74, 0.26))
        p.drawLine(pt(0.68, 0.32), pt(0.74, 0.26))
        p.drawLine(pt(0.26, 0.74), pt(0.36, 0.64))


# ---------------------------------------------------------------------------
# 基础自定义控件
# ---------------------------------------------------------------------------


class IconButton(QAbstractButton):
    """图标按钮：矢量图标 + 液态玻璃底 + 弹性悬停/按压动效。

    tone:
    - "plain"  透明底，悬停出现圆形柔光（默认，适合行内操作按钮）
    - "glass"  常驻玻璃圆片（适合工具按钮）
    - "primary" 蓝色渐变主按钮（白色图标）
    """

    def __init__(
        self,
        icon: str,
        color_provider,
        checkable: bool = False,
        tooltip: str = "",
        size: int = 30,
        active_icon: str | None = None,
        danger: bool = False,
        muted: bool = False,
        colored: bool = False,
        danger_always: bool = False,
        tone: str = "plain",
    ):
        super().__init__()
        self._icon = icon
        self._active_icon = active_icon or icon
        self._provider = color_provider
        self._danger = danger
        self._muted = muted
        self._colored = colored
        self._danger_always = danger_always
        self._tone = tone
        self._hover = 0.0
        self._press = 0.0
        self._hover_anim = QPropertyAnimation(self, b"hover_t", self)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim = QPropertyAnimation(self, b"press_t", self)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setCheckable(checkable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(size, size)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if tooltip:
            self.setToolTip(tooltip)

    # ---- 动画属性 ----
    def _get_hover_t(self) -> float:
        return self._hover

    def _set_hover_t(self, value: float):
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hover_t = Property(float, _get_hover_t, _set_hover_t)

    def _get_press_t(self) -> float:
        return self._press

    def _set_press_t(self, value: float):
        self._press = max(0.0, min(1.0, float(value)))
        self.update()

    press_t = Property(float, _get_press_t, _set_press_t)

    @staticmethod
    def _animate(anim: QPropertyAnimation, current: float, target: float, ms: int):
        anim.stop()
        anim.setDuration(ms)
        anim.setStartValue(current)
        anim.setEndValue(target)
        anim.start()

    def enterEvent(self, event):
        if self.isEnabled():
            self._animate(self._hover_anim, self._hover, 1.0, 150)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate(self._hover_anim, self._hover, 0.0, 180)
        self._animate(self._press_anim, self._press, 0.0, 120)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._animate(self._press_anim, self._press, 1.0, 90)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._animate(self._press_anim, self._press, 0.0, 170)
        super().mouseReleaseEvent(event)

    def set_icon(self, icon: str):
        if icon != self._icon:
            self._icon = icon
            self.update()

    def set_active(self, active: bool):
        if self.isCheckable():
            self.setChecked(active)

    def configure_style(self, tone: str, colored: bool):
        """切换界面主题时同步按钮外观（液态玻璃渐变按钮 ↔ 默认主题描边图标按钮）。"""
        self._tone = tone
        self._colored = colored
        self.update()

    def _current_icon(self) -> str:
        if self.isCheckable() and self.isChecked():
            return self._active_icon
        return self._icon

    def sizeHint(self):
        return QSize(self.width(), self.height())

    def _paint_plain(self, p: QPainter, c: dict):
        """默认主题（原版 Material 风格）：圆形柔光底 + 纯色矢量图标。"""
        w = self.width()
        active = self.underMouse() and self.isEnabled()
        checked = self.isCheckable() and self.isChecked()
        bg = None
        if checked:
            bg = _parse_color(c["primary_soft"])
        elif active:
            bg = _parse_color(
                c["danger_soft"]
                if (self._danger or self._danger_always)
                else c["surface_hover"]
            )
        if bg is not None and bg.alpha() > 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(bg))
            p.drawEllipse(QRectF(1, 1, w - 2, w - 2))

        colored = self._colored or self._tone == "primary"
        if colored:
            fg = _parse_color(c["primary_hover"] if active else c["primary"])
        elif self._danger_always:
            fg = _parse_color(c["danger"])
        elif self._danger and active and not checked:
            fg = _parse_color(c["danger"])
        elif checked:
            fg = _parse_color(c["primary"])
        elif self._muted and not active:
            fg = _parse_color(c["subtext"])
        else:
            fg = _parse_color(c["text"])
        if not self.isEnabled():
            fg.setAlpha(max(40, fg.alpha() // 2))
        _draw_vector_icon(p, self._current_icon(), QRectF(0, 0, w, w), fg)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._provider()
        w = self.width()
        if c.get("style") == "default":
            self._paint_plain(p, c)
            p.end()
            return
        hover = self._hover if self.isEnabled() else 0.0
        press = self._press if self.isEnabled() else 0.0
        checked = self.isCheckable() and self.isChecked()

        # 弹性缩放：悬停轻浮、按压回弹
        scale = 1.0 + 0.055 * hover - 0.11 * press
        p.translate(w / 2.0, w / 2.0)
        p.scale(scale, scale)
        p.translate(-w / 2.0, -w / 2.0)

        rect = QRectF(1.5, 1.5, w - 3.0, w - 3.0)
        path = QPainterPath()
        path.addEllipse(rect)

        if self._tone == "primary":
            fg = _paint_glass_circle(
                p, rect, c, hover=hover, press=press, primary=True
            )
        elif self._tone == "glass":
            if checked:
                p.fillPath(path, QBrush(_parse_color(c["primary_soft"])))
                hl = QRadialGradient(
                    QPointF(rect.center().x(), rect.top() + rect.height() * 0.12),
                    w * 0.7,
                )
                hl.setColorAt(0.0, QColor(255, 255, 255, 70))
                hl.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.save()
                p.setClipPath(path)
                p.fillPath(path, QBrush(hl))
                p.restore()
                p.setPen(QPen(_parse_color(c["primary"]), 1.2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)
                fg = _parse_color(c["primary"])
            else:
                fg = _paint_glass_circle(p, rect, c, hover=hover, press=press)
        else:
            if checked:
                p.fillPath(path, QBrush(_parse_color(c["primary_soft"])))
                p.setPen(QPen(_parse_color(c["primary"]), 1.2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)
            elif hover > 0.01:
                key = (
                    "danger_soft"
                    if (self._danger or self._danger_always)
                    else "surface_hover"
                )
                bg = _parse_color(c[key])
                bg.setAlpha(int(bg.alpha() * hover))
                p.fillPath(path, QBrush(bg))
            # 前景色随悬停平滑过渡
            if self._danger_always:
                fg = _parse_color(c["danger"])
            elif checked:
                fg = _parse_color(c["primary"])
            elif self._colored:
                fg = _mix_color(
                    _parse_color(c["primary"]),
                    _parse_color(c["primary_hover"]),
                    hover,
                )
            elif self._danger:
                base = _parse_color(c["subtext"] if self._muted else c["text"])
                fg = _mix_color(base, _parse_color(c["danger"]), hover)
            elif self._muted:
                fg = _mix_color(
                    _parse_color(c["subtext"]), _parse_color(c["text"]), hover
                )
            else:
                fg = _parse_color(c["text"])

        if not self.isEnabled():
            fg = _with_alpha(fg, max(40, fg.alpha() // 2))

        _draw_vector_icon(p, self._current_icon(), QRectF(0, 0, w, w), fg)
        p.end()


class FAB(QAbstractButton):
    """右下角圆形悬浮按钮：液态玻璃底 / 蓝色渐变主按钮 + 悬停发光与按压回弹。"""

    def __init__(
        self,
        icon: str,
        color_provider,
        tooltip: str = "",
        size: int = 46,
        tone: str = "neutral",
        danger_hover: bool = False,
    ):
        super().__init__()
        self._icon = icon
        self._provider = color_provider
        self._tone = tone
        self._danger_hover = danger_hover
        self._hover = 0.0
        self._press = 0.0
        self._hover_anim = QPropertyAnimation(self, b"hover_t", self)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim = QPropertyAnimation(self, b"press_t", self)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(size, size)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if tooltip:
            self.setToolTip(tooltip)

    def _get_hover_t(self) -> float:
        return self._hover

    def _set_hover_t(self, value: float):
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hover_t = Property(float, _get_hover_t, _set_hover_t)

    def _get_press_t(self) -> float:
        return self._press

    def _set_press_t(self, value: float):
        self._press = max(0.0, min(1.0, float(value)))
        self.update()

    press_t = Property(float, _get_press_t, _set_press_t)

    @staticmethod
    def _animate(anim: QPropertyAnimation, current: float, target: float, ms: int):
        anim.stop()
        anim.setDuration(ms)
        anim.setStartValue(current)
        anim.setEndValue(target)
        anim.start()

    def enterEvent(self, event):
        if self.isEnabled():
            self._animate(self._hover_anim, self._hover, 1.0, 170)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate(self._hover_anim, self._hover, 0.0, 200)
        self._animate(self._press_anim, self._press, 0.0, 120)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._animate(self._press_anim, self._press, 1.0, 90)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._animate(self._press_anim, self._press, 0.0, 200)
        super().mouseReleaseEvent(event)

    def sizeHint(self):
        return QSize(self.width(), self.height())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._provider()
        w = self.width()
        if c.get("style") == "default":
            # 默认主题（原版）：纯色 / 半透明圆底，无缩放与发光
            hover = self.underMouse() and self.isEnabled()
            if self._tone == "primary":
                bg = _parse_color(c["primary"] if hover else c["primary_soft"])
                fg = _parse_color(c["on_primary"] if hover else c["primary"])
            elif self._danger_hover and hover:
                bg = _parse_color(c["danger"])
                fg = _parse_color(c["on_primary"])
            else:
                bg = _parse_color(
                    c["surface_hover_alpha"] if hover else c["surface_alpha"]
                )
                fg = _parse_color(c["text"])
            p.setPen(QPen(_parse_color(c["border_strong"]), 1.0))
            p.setBrush(QBrush(bg))
            p.drawEllipse(QRectF(1.5, 1.5, w - 3, w - 3))
            _draw_vector_icon(p, self._icon, QRectF(0, 0, w, w), fg)
            p.end()
            return
        hover = self._hover if self.isEnabled() else 0.0
        press = self._press if self.isEnabled() else 0.0

        scale = 1.0 + 0.06 * hover - 0.12 * press
        p.translate(w / 2.0, w / 2.0)
        p.scale(scale, scale)
        p.translate(-w / 2.0, -w / 2.0)

        # 留出 3px 给悬停外发光
        rect = QRectF(3.0, 3.0, w - 6.0, w - 6.0)
        if self._tone == "primary":
            fg = _paint_glass_circle(
                p, rect, c, hover=hover, press=press, primary=True
            )
        else:
            fg = _paint_glass_circle(
                p,
                rect,
                c,
                hover=hover,
                press=press,
                danger=self._danger_hover and hover > 0,
            )
            # 危险态过渡时前景色同步切到白色
            if self._danger_hover and hover > 0:
                fg = _mix_color(
                    _parse_color(c["text"]), QColor(255, 255, 255), hover
                )
            elif self._danger_hover:
                fg = _parse_color(c["text"])
        if not self.isEnabled():
            fg = _with_alpha(fg, max(40, fg.alpha() // 2))

        _draw_vector_icon(p, self._icon, QRectF(0, 0, w, w), fg)
        p.end()


class MaterialSwitch(QAbstractButton):
    """iOS 风格开关：胶囊轨道 + 可按压拉伸的白色滑块。"""

    def __init__(
        self, color_provider, checked: bool = False, parent: QWidget | None = None
    ):
        super().__init__(parent)
        self._provider = color_provider
        self._offset = 1.0 if checked else 0.0
        self._hover = 0.0
        self._press = 0.0
        self._anim: QPropertyAnimation | None = None
        self._hover_anim = QPropertyAnimation(self, b"hover_t", self)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim = QPropertyAnimation(self, b"press_t", self)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 26)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.toggled.connect(self._on_toggled)

    def setChecked(self, checked: bool):
        super().setChecked(checked)
        self._set_offset(1.0 if checked else 0.0)

    def _on_toggled(self, checked: bool):
        self._animate_to(checked)

    def _animate_to(self, checked: bool):
        if self._anim is not None:
            self._anim.stop()
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(230)
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.start()

    def _set_offset(self, value: float):
        self._offset = max(0.0, min(1.0, value))
        self.update()

    def _get_offset(self) -> float:
        return self._offset

    offset = Property(float, _get_offset, _set_offset)

    def _get_hover_t(self) -> float:
        return self._hover

    def _set_hover_t(self, value: float):
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hover_t = Property(float, _get_hover_t, _set_hover_t)

    def _get_press_t(self) -> float:
        return self._press

    def _set_press_t(self, value: float):
        self._press = max(0.0, min(1.0, float(value)))
        self.update()

    press_t = Property(float, _get_press_t, _set_press_t)

    @staticmethod
    def _animate(anim: QPropertyAnimation, current: float, target: float, ms: int):
        anim.stop()
        anim.setDuration(ms)
        anim.setStartValue(current)
        anim.setEndValue(target)
        anim.start()

    def enterEvent(self, event):
        if self.isEnabled():
            self._animate(self._hover_anim, self._hover, 1.0, 150)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate(self._hover_anim, self._hover, 0.0, 180)
        self._animate(self._press_anim, self._press, 0.0, 120)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._animate(self._press_anim, self._press, 1.0, 90)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._animate(self._press_anim, self._press, 0.0, 200)
        super().mouseReleaseEvent(event)

    def sizeHint(self):
        return QSize(46, 26)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._provider()
        w, h = self.width(), self.height()
        if c.get("style") == "default":
            # 默认主题（原版 Material 开关）
            track = _mix_color(
                _parse_color(c["track_off"]), _parse_color(c["primary"]), self._offset
            )
            track.setAlpha(220)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(track))
            p.drawRoundedRect(QRectF(0, 3, w, h - 6), 10, 10)
            knob_d = 20
            x = 3 + (w - knob_d - 6) * self._offset
            y = (h - knob_d) / 2
            p.setBrush(QBrush(_parse_color(c["on_primary"])))
            p.setPen(QPen(QColor(0, 0, 0, 32), 1))
            p.drawEllipse(QRectF(x + 0.5, y + 0.5, knob_d, knob_d))
            p.end()
            return
        hover = self._hover if self.isEnabled() else 0.0
        press = self._press if self.isEnabled() else 0.0
        t = self._offset

        # ---- 轨道 ----
        track = QRectF(1.0, 2.0, w - 2.0, h - 4.0)
        track_r = track.height() / 2.0
        track_path = QPainterPath()
        track_path.addRoundedRect(track, track_r, track_r)

        off = _parse_color(c["track_off"])
        off.setAlpha(205)
        top = _mix_color(off, _parse_color(c["primary_hover"]), t)
        bottom = _mix_color(off, _parse_color(c["primary"]), t)
        if hover > 0.01 and t < 0.999:
            top = _mix_color(top, QColor(255, 255, 255, 255), 0.08 * hover * (1 - t))
        fill = QLinearGradient(track.topLeft(), track.bottomLeft())
        fill.setColorAt(0.0, top)
        fill.setColorAt(1.0, bottom)
        p.fillPath(track_path, QBrush(fill))

        p.save()
        p.setClipPath(track_path)
        sheen = QLinearGradient(track.topLeft(), track.bottomLeft())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 44 + int(26 * hover)))
        sheen.setColorAt(0.55, QColor(255, 255, 255, 0))
        p.fillPath(track_path, QBrush(sheen))
        p.restore()
        p.setPen(QPen(QColor(0, 0, 0, 34), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(track_path)

        # ---- 滑块（按压时横向拉伸）----
        d = h - 6.0
        stretch = 4.5 * press
        knob_w = d + stretch
        knob_h = d
        x0 = 3.0 + (w - d - 6.0) * t
        kx = x0 - stretch / 2.0
        ky = (h - knob_h) / 2.0
        knob = QRectF(kx, ky, knob_w, knob_h)
        kr = knob_h / 2.0
        knob_path = QPainterPath()
        knob_path.addRoundedRect(knob, kr, kr)

        # 柔和投影
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 34), 2.2))
        p.save()
        p.translate(0, 1.4)
        p.drawPath(knob_path)
        p.restore()

        kg = QLinearGradient(knob.topLeft(), knob.bottomLeft())
        kg.setColorAt(0.0, QColor(255, 255, 255))
        kg.setColorAt(1.0, QColor(236, 239, 246))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(kg))
        p.drawPath(knob_path)
        p.setPen(QPen(QColor(0, 0, 0, 26), 0.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(knob_path)
        p.end()


class CheckButton(QAbstractButton):
    """iOS 风格圆形勾选：空心圆环 ↔ 蓝色渐变对勾，带弹性填充动画。"""

    def __init__(self, color_provider, parent: QWidget | None = None):
        super().__init__(parent)
        self._provider = color_provider
        self._progress = 0.0
        self._hover = 0.0
        self._syncing = False
        self._progress_anim: QPropertyAnimation | None = None
        self._hover_anim = QPropertyAnimation(self, b"hover_t", self)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(26, 26)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.toggled.connect(self._on_toggled)

    def setChecked(self, checked: bool):
        self._syncing = True
        super().setChecked(checked)
        self._syncing = False
        if self._progress_anim is not None:
            self._progress_anim.stop()
            self._progress_anim = None
        self._set_progress(1.0 if checked else 0.0)

    def _on_toggled(self, checked: bool):
        if self._syncing:
            return
        if self._progress_anim is not None:
            self._progress_anim.stop()
        target = 1.0 if checked else 0.0
        anim = QPropertyAnimation(self, b"progress", self)
        anim.setDuration(210 if checked else 150)
        anim.setStartValue(self._progress)
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._progress_anim = anim
        anim.start()

    def _get_progress(self) -> float:
        return self._progress

    def _set_progress(self, value: float):
        self._progress = max(0.0, min(1.0, float(value)))
        self.update()

    progress = Property(float, _get_progress, _set_progress)

    def _get_hover_t(self) -> float:
        return self._hover

    def _set_hover_t(self, value: float):
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hover_t = Property(float, _get_hover_t, _set_hover_t)

    def _animate_hover(self, target: float, ms: int):
        self._hover_anim.stop()
        self._hover_anim.setDuration(ms)
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def enterEvent(self, event):
        if self.isEnabled():
            self._animate_hover(1.0, 150)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate_hover(0.0, 180)
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._provider()
        if c.get("style") == "default":
            # 默认主题（原版 Material 圆形复选框）
            rect = QRectF(4, 4, 18, 18)
            if self.isChecked():
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(_parse_color(c["primary"])))
                p.drawEllipse(rect)
                pen = QPen(
                    _parse_color(c["on_primary"]),
                    2.0,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                path = QPainterPath()
                path.moveTo(9.0, 13.0)
                path.lineTo(11.8, 15.8)
                path.lineTo(16.8, 10.2)
                p.drawPath(path)
            else:
                active = self.underMouse() and self.isEnabled()
                color = _parse_color(c["primary"] if active else c["track_off"])
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(color, 2.0))
                p.drawEllipse(rect.adjusted(0.5, 0.5, -0.5, -0.5))
            p.end()
            return
        r = QRectF(3.0, 3.0, 20.0, 20.0)
        prog = self._progress
        hover = self._hover if self.isEnabled() else 0.0

        # 未选中：柔光底 + 圆环
        if prog < 0.999:
            if hover > 0.01:
                fill = _parse_color(c["surface_hover_alpha"])
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(_with_alpha(fill, fill.alpha() * hover)))
                p.drawEllipse(r.adjusted(1.0, 1.0, -1.0, -1.0))
            ring = _mix_color(
                _parse_color(c["track_off"]), _parse_color(c["primary"]), hover * 0.9
            )
            ring = _with_alpha(ring, ring.alpha() * (1.0 - prog))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(ring, 1.8))
            p.drawEllipse(r.adjusted(1.0, 1.0, -1.0, -1.0))

        # 已选中：蓝色渐变圆 + 高光 + 白色对勾
        if prog > 0.005:
            p.save()
            p.setOpacity(min(1.0, prog))
            scale = 0.86 + 0.14 * prog
            p.translate(r.center())
            p.scale(scale, scale)
            p.translate(-r.center())
            grad = QLinearGradient(r.topLeft(), r.bottomLeft())
            grad.setColorAt(0.0, _parse_color(c["primary_hover"]))
            grad.setColorAt(1.0, _parse_color(c["primary"]))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(grad))
            p.drawEllipse(r)
            hl = QRadialGradient(QPointF(r.center().x(), r.top() + 3.0), 15.0)
            hl.setColorAt(0.0, QColor(255, 255, 255, 96))
            hl.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setBrush(QBrush(hl))
            p.drawEllipse(r)
            pen = QPen(
                _parse_color(c["on_primary"]),
                2.0,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            path = QPainterPath()
            path.moveTo(8.6, 13.2)
            path.lineTo(11.5, 16.0)
            path.lineTo(17.0, 10.4)
            p.drawPath(path)
            p.restore()
        p.end()


class ElideLabel(QLabel):
    """单行省略号标签。"""

    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self._full = text

    def setText(self, text: str):
        self._full = text
        self._update_elide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elide()

    def _update_elide(self):
        fm = self.fontMetrics()
        super().setText(
            fm.elidedText(
                self._full, Qt.TextElideMode.ElideRight, max(20, self.width())
            )
        )


class HotkeyEdit(QAbstractButton):
    """全局快捷键录制控件：点击后按下组合键即可录制。"""

    hotkey_changed = Signal(str)

    def __init__(self, color_provider, hotkey: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self._provider = color_provider
        self._hotkey = hotkey
        self._recording = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedHeight(30)
        self.setMinimumWidth(120)

    def hotkey(self) -> str:
        return self._hotkey

    def set_hotkey(self, text: str):
        self._hotkey = text
        self.update()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self._recording = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent):
        if not self._recording:
            super().keyPressEvent(event)
            return
        if event.key() == Qt.Key.Key_Escape:
            self._recording = False
            self.update()
            event.accept()
            return
        mods = 0
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            mods |= MOD_CONTROL
        if event.modifiers() & Qt.KeyboardModifier.AltModifier:
            mods |= MOD_ALT
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            mods |= MOD_SHIFT
        if event.modifiers() & Qt.KeyboardModifier.MetaModifier:
            mods |= MOD_WIN
        vk = _qt_key_to_vk(event)
        if vk and mods:
            self._hotkey = format_hotkey(mods, vk)
            self._recording = False
            self.update()
            self.clearFocus()
            self.hotkey_changed.emit(self._hotkey)
        event.accept()

    def focusOutEvent(self, event):
        self._recording = False
        self.update()
        super().focusOutEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._provider()
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if c.get("style") == "default":
            self._paint_default(p, c, rect)
            p.end()
            return
        path = QPainterPath()
        path.addRoundedRect(rect, 10.0, 10.0)
        hover = self.underMouse() and not self._recording
        if self._recording:
            bg = _parse_color(c["primary_soft"])
            border = _parse_color(c["primary"])
        else:
            bg = _parse_color(c["input_focus"] if hover else c["input"])
            border = _parse_color(c["border_strong"] if hover else c["border"])
        p.fillPath(path, QBrush(bg))
        p.setPen(QPen(border, 1.3 if self._recording else 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        text = "请按下快捷键…" if self._recording else (self._hotkey or "未设置")
        p.setPen(QPen(_parse_color(c["primary"] if self._recording else c["text"])))
        font = self.font()
        font.setPixelSize(12)
        font.setWeight(
            QFont.Weight.DemiBold if self._recording else QFont.Weight.Medium
        )
        p.setFont(font)
        p.drawText(
            rect.adjusted(10, 0, -10, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            text,
        )
        p.end()

    def _paint_default(self, p: QPainter, c: dict, rect: QRectF):
        """默认主题（原版 Material 风格）：8px 圆角实底输入框 + 9pt 文本。"""
        bg = _parse_color(c["primary_soft"] if self._recording else c["surface_solid"])
        border = _parse_color(c["border_strong"] if self._recording else c["border"])
        p.setPen(QPen(border, 1.0))
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(rect, 8, 8)
        text = "请按下快捷键…" if self._recording else (self._hotkey or "未设置")
        color = _parse_color(c["primary"] if self._recording else c["text"])
        p.setPen(QPen(color))
        font = self.font()
        font.setPointSize(9)
        p.setFont(font)
        p.drawText(
            rect.adjusted(10, 0, -10, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            text,
        )


class DragController(QObject):
    """在滚动区域空白处拖动窗口。"""

    def __init__(self, window: QWidget):
        super().__init__(window)
        self._win = window
        self._start_global: QPoint | None = None
        self._window_start: QPoint | None = None

    def eventFilter(self, obj, event):
        t = event.type()
        if (
            t == QEvent.Type.MouseButtonPress
            and event.button() == Qt.MouseButton.LeftButton
        ):
            if not self._win.drag_locked():
                self._start_global = event.globalPosition().toPoint()
                self._window_start = self._win.pos()
            return False
        if t == QEvent.Type.MouseMove and self._start_global is not None:
            if event.buttons() & Qt.MouseButton.LeftButton:
                delta = event.globalPosition().toPoint() - self._start_global
                self._win.move(self._window_start + delta)
                return True
        if t == QEvent.Type.MouseButtonRelease:
            self._start_global = None
            self._window_start = None
        return False


class ResizeGrip(QWidget):
    """右下角拖动调整窗口大小（可被「锁定大小」禁用）。"""

    def __init__(self, window: QWidget):
        super().__init__(window)
        self._win = window
        self._start_global: QPoint | None = None
        self._start_size: QSize | None = None
        self.setFixedSize(16, 16)
        self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        self.setToolTip("拖动调整大小")

    def _locked(self) -> bool:
        return bool(self._win.cfg.settings.get("lock_size"))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._win.cfg.colors
        color = _parse_color(c["subtext"])
        color.setAlpha(205 if self.underMouse() else 140)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(color))
        for gx, gy in ((13, 13), (13, 8.5), (8.5, 13), (13, 4), (8.5, 8.5), (4, 13)):
            p.drawEllipse(QPointF(gx, gy), 1.15, 1.15)
        p.end()

    def mousePressEvent(self, event: QMouseEvent):
        if self._locked():
            event.ignore()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._start_global = event.globalPosition().toPoint()
            self._start_size = self._win.size()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._start_global is None or self._locked():
            return
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        delta = event.globalPosition().toPoint() - self._start_global
        new_w = max(
            self._win.minimumWidth(),
            min(self._win.maximumWidth(), self._start_size.width() + delta.x()),
        )
        new_h = max(
            self._win.minimumHeight(),
            min(self._win.maximumHeight(), self._start_size.height() + delta.y()),
        )
        self._win.resize(new_w, new_h)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._start_global = None
        self._start_size = None
        event.accept()


class RoundedPanel(QWidget):
    """圆角悬浮面板基类：自绘圆角背景 + 支持空白区域拖动。"""

    def __init__(self, window: QWidget, radius: float = DEFAULT_CORNER_RADIUS):
        super().__init__(window)
        self._win = window
        self._radius = radius
        self._drag_start: QPoint | None = None
        self._window_start: QPoint | None = None
        self._path_key = None
        self._path_cache: QPainterPath | None = None

    def _colors(self) -> dict:
        cfg = getattr(self._win, "cfg", None)
        return cfg.colors if cfg is not None else DARK_COLORS

    def _rounded_path(self) -> QPainterPath:
        w, h = self.width(), self.height()
        key = (w, h, round(self._radius, 2))
        if self._path_key != key or self._path_cache is None:
            rect = QRectF(0, 0, w, h).adjusted(0.5, 0.5, -0.5, -0.5)
            path = QPainterPath()
            path.addRoundedRect(rect, self._radius, self._radius)
            self._path_cache = path
            self._path_key = key
        return self._path_cache

    def set_radius(self, radius: float):
        self._radius = radius
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._colors()
        path = self._rounded_path()
        rect = QRectF(0, 0, self.width(), self.height())
        if c.get("style") == "default":
            # 默认主题（原版）：纯半透明底 + 细边框
            p.fillPath(path, QBrush(_parse_color(c["panel_alpha"])))
            p.setPen(QPen(_parse_color(c["border"]), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        else:
            _paint_glass_surface(p, path, rect, c)
        p.end()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton and not self._win.drag_locked():
            self._drag_start = event.globalPosition().toPoint()
            self._window_start = self._win.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._drag_start is not None and (
            event.buttons() & Qt.MouseButton.LeftButton
        ):
            delta = event.globalPosition().toPoint() - self._drag_start
            self._win.move(self._window_start + delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._drag_start = None
        self._window_start = None
        super().mouseReleaseEvent(event)


class GlassCard(QWidget):
    """设置页的分组玻璃卡片（比主面板更轻的一层玻璃，形成层次纵深）。"""

    def __init__(self, color_provider, radius: float = 18.0, parent: QWidget | None = None):
        super().__init__(parent)
        self._provider = color_provider
        self._radius = radius
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def paintEvent(self, event):
        c = self._provider()
        if c.get("style") == "default":
            # 默认主题（原版设置页为平铺列表）：卡片不绘制，设置项直接显示在主面板上
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        _paint_glass_surface(
            p,
            path,
            rect,
            c,
            fill_top=c["surface_alpha"],
            fill_bottom=c["surface_alpha"],
            sheen_strength=0.55,
            shadow_strength=0.35,
        )
        p.end()


# ---------------------------------------------------------------------------
# 顶部信息栏
# ---------------------------------------------------------------------------


class CountBadge(QWidget):
    """待办清单图标（不再显示红色数量角标）。"""

    def __init__(self, color_provider, size: int = 30):
        super().__init__()
        self._provider = color_provider
        self.setFixedSize(size, size)

    def set_count(self, count: int):
        pass  # 数量只通过文字「N个待办事项」展示

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._provider()
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        _draw_app_logo(p, rect, c)
        p.end()


class TopBar(RoundedPanel):
    """顶部信息栏（独立悬浮条）。"""

    def __init__(self, window: QWidget, color_provider):
        super().__init__(window, 0.0)
        self.setFixedHeight(56)
        self._provider = color_provider

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 6, 12, 6)
        lay.setSpacing(10)

        self._badge = CountBadge(color_provider, 32)
        self._badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(self._badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self._count_label = QLabel("0个待办事项")
        self._count_label.setObjectName("topbarCount")
        self._count_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        lay.addWidget(self._count_label, 0, Qt.AlignmentFlag.AlignVCenter)

        lay.addStretch(1)

        self.add_btn = IconButton(
            "plus", color_provider, tooltip="新建待办", size=34, tone="primary"
        )
        self.settings_btn = IconButton(
            "gear",
            color_provider,
            checkable=True,
            tooltip="设置",
            size=34,
            tone="glass",
        )
        lay.addWidget(self.add_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self.settings_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.add_btn.clicked.connect(window.reveal_add_input)
        self.settings_btn.toggled.connect(window.set_settings_open)

    def set_radii_for_radius(self, radius: float):
        self.set_radius(min(radius, 18.0))

    def update_count(self, count: int):
        self._badge.set_count(count)
        self._count_label.setText(f"{count}个待办事项")

    def apply_style(self):
        """按当前界面主题切换顶栏按钮外观：液态玻璃圆片 ↔ 默认主题实心图标。"""
        if self._provider().get("style") == "default":
            self.add_btn.set_icon("plus_filled")
            self.add_btn.configure_style("plain", True)
            self.settings_btn.set_icon("gear_filled")
            self.settings_btn.configure_style("plain", True)
        else:
            self.add_btn.set_icon("plus")
            self.add_btn.configure_style("primary", False)
            self.settings_btn.set_icon("gear")
            self.settings_btn.configure_style("glass", False)


# ---------------------------------------------------------------------------
# 待办行
# ---------------------------------------------------------------------------


class TodoRow(QFrame):
    """单条待办：液态玻璃卡片 + 悬停浮起 + 操作按钮渐显 + 编辑取消。"""

    toggled = Signal(str, bool)
    edit_requested = Signal(str, str)
    delete_requested = Signal(str)

    def __init__(self, todo: dict, color_provider, parent: QWidget | None = None):
        super().__init__(parent)
        self.todo = todo
        self._provider = color_provider
        self._editing = False
        self._hover = 0.0
        self._press = 0.0
        self._hover_anim = QPropertyAnimation(self, b"hover_t", self)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim = QPropertyAnimation(self, b"press_t", self)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setObjectName("todoRow")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(48)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 8, 6)
        lay.setSpacing(8)

        self.check = CheckButton(color_provider, self)
        lay.addWidget(self.check, 0, Qt.AlignmentFlag.AlignVCenter)

        self.title = ElideLabel(todo.get("title", ""), self)
        self.title.setObjectName("todoTitle")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        lay.addWidget(self.title, 1)

        self.editor = QLineEdit(self)
        self.editor.setObjectName("editInput")
        self.editor.setMaxLength(MAX_TODO_LENGTH)
        self.editor.setFixedHeight(32)
        self.editor.installEventFilter(self)
        self.editor.hide()
        lay.addWidget(self.editor, 1)

        # 悬停时渐显的操作按钮组
        self._actions = QWidget(self)
        self._actions.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground, True
        )
        act_lay = QHBoxLayout(self._actions)
        act_lay.setContentsMargins(0, 0, 0, 0)
        act_lay.setSpacing(2)
        self.edit_btn = IconButton(
            "pencil", color_provider, tooltip="编辑", size=26, muted=True
        )
        self.delete_btn = IconButton(
            "close", color_provider, tooltip="删除", size=26, danger=True, muted=True
        )
        act_lay.addWidget(self.edit_btn)
        act_lay.addWidget(self.delete_btn)
        self._actions.setFixedHeight(26)
        self._actions.hide()
        lay.addWidget(self._actions, 0, Qt.AlignmentFlag.AlignVCenter)

        self._actions_effect = QGraphicsOpacityEffect(self._actions)
        self._actions_effect.setOpacity(0.0)
        self._actions.setGraphicsEffect(self._actions_effect)
        self._actions_anim = QPropertyAnimation(
            self._actions_effect, b"opacity", self
        )
        self._actions_anim.setDuration(150)
        self._actions_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._actions_anim.finished.connect(self._on_actions_anim_finished)

        self.check.toggled.connect(
            lambda checked: self.toggled.emit(self.todo.get("id", ""), checked)
        )
        self.edit_btn.clicked.connect(self._begin_edit)
        self.delete_btn.clicked.connect(
            lambda: self.delete_requested.emit(self.todo.get("id", ""))
        )
        self.editor.returnPressed.connect(self._commit_edit)
        self.editor.editingFinished.connect(self._commit_edit)

        self.update_appearance()

    # ---- 动画属性 ----
    def _get_hover_t(self) -> float:
        return self._hover

    def _set_hover_t(self, value: float):
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hover_t = Property(float, _get_hover_t, _set_hover_t)

    def _get_press_t(self) -> float:
        return self._press

    def _set_press_t(self, value: float):
        self._press = max(0.0, min(1.0, float(value)))
        self.update()

    press_t = Property(float, _get_press_t, _set_press_t)

    @staticmethod
    def _animate(anim: QPropertyAnimation, current: float, target: float, ms: int):
        anim.stop()
        anim.setDuration(ms)
        anim.setStartValue(current)
        anim.setEndValue(target)
        anim.start()

    # ---- 悬停/按压 ----
    def enterEvent(self, event):
        self._animate(self._hover_anim, self._hover, 1.0, 160)
        if not self._editing:
            self._show_actions()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate(self._hover_anim, self._hover, 0.0, 200)
        self._animate(self._press_anim, self._press, 0.0, 120)
        if not self._editing:
            self._hide_actions()
        super().leaveEvent(event)

    def _show_actions(self):
        self._actions_anim.stop()
        self.edit_btn.show()
        self.delete_btn.show()
        self._actions.show()
        self._actions_anim.setStartValue(self._actions_effect.opacity())
        self._actions_anim.setEndValue(1.0)
        self._actions_anim.start()

    def _hide_actions(self):
        # 立即隐藏，避免隐藏中的按钮仍可被点击或残留在布局里
        self._actions_anim.stop()
        self._actions_effect.setOpacity(0.0)
        self.edit_btn.hide()
        self.delete_btn.hide()
        self._actions.hide()

    def _on_actions_anim_finished(self):
        if self._actions_effect.opacity() <= 0.01 and not self._editing:
            self.edit_btn.hide()
            self.delete_btn.hide()
            self._actions.hide()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._provider()
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        hover = self._hover if self.isEnabled() else 0.0
        press = self._press if self.isEnabled() else 0.0
        done = bool(self.todo.get("done"))

        if c.get("style") == "default":
            # 默认主题（原版 Material 风格）：12px 圆角平铺卡片，无高光/内阴影
            path = QPainterPath()
            path.addRoundedRect(rect, 12.0, 12.0)
            fill = _mix_color(
                _parse_color(c["surface_alpha"]),
                _parse_color(c["surface_hover_alpha"]),
                hover,
            )
            p.fillPath(path, QBrush(fill))
            border = _mix_color(
                _parse_color(c["border"]), _parse_color(c["border_strong"]), hover
            )
            p.setPen(QPen(border, 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            p.end()
            return

        radius = 16.0
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        fill = _mix_color(
            _parse_color(c["surface_alpha"]),
            _parse_color(c["surface_hover_alpha"]),
            hover,
        )
        if press > 0:
            fill = _mix_color(fill, _parse_color(c["surface_active"]), press * 0.4)
        if done:
            fill = _with_alpha(fill, fill.alpha() * 0.72)
        p.fillPath(path, QBrush(fill))

        # 顶部柔光（玻璃表面的高光渐变）
        p.save()
        p.setClipPath(path)
        sheen = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        top_alpha = c.get("card_sheen", 34) if isinstance(c.get("card_sheen"), int) else 34
        sheen.setColorAt(0.0, QColor(255, 255, 255, int(top_alpha * (0.55 + 0.45 * hover))))
        sheen.setColorAt(0.5, QColor(255, 255, 255, 0))
        p.fillRect(rect, sheen)
        p.restore()

        # 顶缘镜面细线
        p.save()
        p.setClipPath(path)
        p.translate(0, 1.0)
        hi = _parse_color(c["glass_border_hi"])
        hi = _with_alpha(hi, hi.alpha() * (0.42 + 0.4 * hover))
        p.setPen(QPen(hi, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.restore()

        border = _mix_color(
            _parse_color(c["border"]), _parse_color(c["border_strong"]), hover
        )
        if done:
            border = _with_alpha(border, border.alpha() * 0.7)
        p.setPen(QPen(border, 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()

    def update_appearance(self):
        done = bool(self.todo.get("done"))
        font = self.title.font()
        if font.strikeOut() != done:
            font.setStrikeOut(done)
            self.title.setFont(font)
        # 用动态属性 + QSS 切换颜色，避免逐控件 setStyleSheet 触发样式重算
        if self.title.property("done") != done:
            self.title.setProperty("done", done)
            style = self.title.style()
            if style is not None:
                style.unpolish(self.title)
                style.polish(self.title)
        self.check.blockSignals(True)
        self.check.setChecked(done)
        self.check.blockSignals(False)
        self.update()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton and not self._editing:
            self._animate(self._press_anim, self._press, 1.0, 90)
            self.toggled.emit(self.todo.get("id", ""), not bool(self.todo.get("done")))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._animate(self._press_anim, self._press, 0.0, 180)
        super().mouseReleaseEvent(event)

    def eventFilter(self, obj, event):
        if (
            obj is self.editor
            and event.type() == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
        ):
            self._cancel_edit()
            return True
        return super().eventFilter(obj, event)

    def _begin_edit(self):
        if self._editing:
            return
        self._editing = True
        self._actions_anim.stop()
        self._actions_effect.setOpacity(0.0)
        self.edit_btn.hide()
        self.delete_btn.hide()
        self._actions.hide()
        self.editor.setText(self.todo.get("title", ""))
        self.title.hide()
        self.editor.show()
        self.editor.setFocus(Qt.FocusReason.MouseFocusReason)
        self.editor.selectAll()

    def _commit_edit(self):
        if not self._editing:
            return
        self._editing = False
        text = self.editor.text().strip()
        old = str(self.todo.get("title", "")).strip()
        self.editor.hide()
        self.title.show()
        if text and text != old:
            self.todo["title"] = text
            self.title.setText(text)
            self.edit_requested.emit(self.todo.get("id", ""), text)
        else:
            self.update_appearance()
        if self.underMouse():
            self._show_actions()

    def _cancel_edit(self):
        if not self._editing:
            return
        self._editing = False
        self.editor.hide()
        self.title.show()
        self.update_appearance()
        if self.underMouse():
            self._show_actions()


# ---------------------------------------------------------------------------
# 主内容面板
# ---------------------------------------------------------------------------


class TodoListContainer(QWidget):
    """待办列表容器：无待办时在空白区域绘制空状态提示。"""

    def __init__(self, color_provider, parent: QWidget | None = None):
        super().__init__(parent)
        self._provider = color_provider
        self._empty = True

    def set_empty(self, empty: bool):
        if self._empty != empty:
            self._empty = empty
            self.update()

    def paintEvent(self, event):
        if not self._empty:
            return
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._provider()
        cx = w / 2.0
        cy = max(96.0, h * 0.34)
        d = 64.0
        circle = QRectF(cx - d / 2.0, cy - d / 2.0, d, d)
        path = QPainterPath()
        path.addEllipse(circle)
        p.fillPath(path, QBrush(_parse_color(c["surface_alpha"])))

        if c.get("style") != "default":
            p.save()
            p.setClipPath(path)
            sheen_alpha = c.get("card_sheen", 34)
            sheen_alpha = sheen_alpha if isinstance(sheen_alpha, int) else 34
            hl = QRadialGradient(QPointF(cx, circle.top() + 10), d * 0.82)
            hl.setColorAt(0.0, QColor(255, 255, 255, sheen_alpha + 24))
            hl.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillPath(path, QBrush(hl))
            p.restore()

        p.setPen(QPen(_parse_color(c["border"]), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        _draw_vector_icon(
            p, "check", circle.adjusted(16, 16, -16, -16), _parse_color(c["subtext"])
        )

        title_font = QFont(self.font())
        title_font.setPixelSize(14)
        title_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(title_font)
        title_color = _parse_color(c["text"])
        title_color.setAlpha(210)
        p.setPen(QPen(title_color))
        p.drawText(
            QRectF(8, cy + d / 2.0 + 14, w - 16, 22),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            "暂无待办",
        )

        sub_font = QFont(self.font())
        sub_font.setPixelSize(12)
        sub_font.setWeight(QFont.Weight.Normal)
        p.setFont(sub_font)
        sub_color = _parse_color(c["subtext"])
        sub_color.setAlpha(185)
        p.setPen(QPen(sub_color))
        p.drawText(
            QRectF(8, cy + d / 2.0 + 38, w - 16, 20),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            "写下想做的事，回车即可添加",
        )
        p.end()


class MainPanel(RoundedPanel):
    def __init__(self, window: QWidget, color_provider):
        super().__init__(window, 0.0)
        self._provider = color_provider

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self.title_label = QLabel("全部待办")
        self.title_label.setObjectName("mainTitle")
        self.title_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        self.settings_btn = IconButton(
            "gear",
            color_provider,
            checkable=True,
            tooltip="设置",
            size=30,
            tone="glass",
        )
        title_row.addWidget(self.title_label)
        title_row.addStretch(1)
        title_row.addWidget(self.settings_btn)
        lay.addLayout(title_row)

        self.settings_btn.toggled.connect(window.set_settings_open)

        self._input = QLineEdit(self)
        self._input.setObjectName("todoInput")
        self._input.setPlaceholderText("输入待办事项，按 Enter 保存")
        self._input.setMaxLength(MAX_TODO_LENGTH)
        self._input.setFixedHeight(44)
        self._input.setClearButtonEnabled(False)
        self._input.returnPressed.connect(window._add_from_input)
        lay.addWidget(self._input)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._list_container = TodoListContainer(color_provider)
        self._list_layout = QVBoxLayout(self._list_container)
        self._list_layout.setContentsMargins(0, 0, 6, 0)
        self._list_layout.setSpacing(8)
        self._list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._scroll.setWidget(self._list_container)
        self._scroll.viewport().setAutoFillBackground(False)
        self._scroll.viewport().setStyleSheet("background: transparent;")
        self._drag_controller = DragController(window)
        self._scroll.viewport().installEventFilter(self._drag_controller)
        lay.addWidget(self._scroll, 1)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        footer.addStretch(1)
        self.check_all_btn = FAB(
            "check", color_provider, tooltip="全部标记完成", size=44, tone="primary"
        )
        self.clear_completed_btn = FAB(
            "close",
            color_provider,
            tooltip="清除已完成",
            size=44,
            tone="neutral",
            danger_hover=True,
        )
        self._grip = ResizeGrip(window)
        footer.addWidget(self.check_all_btn, 0, Qt.AlignmentFlag.AlignBottom)
        footer.addWidget(self.clear_completed_btn, 0, Qt.AlignmentFlag.AlignBottom)
        footer.addSpacing(2)
        footer.addWidget(
            self._grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight
        )
        lay.addLayout(footer)

        self.check_all_btn.clicked.connect(window.mark_all_done)
        self.clear_completed_btn.clicked.connect(window.clear_completed)

    def set_radii_for_radius(self, radius: float):
        self.set_radius(radius)

    def apply_style(self):
        """按当前界面主题切换标题栏设置按钮外观。"""
        if self._provider().get("style") == "default":
            self.settings_btn.set_icon("gear_filled")
            self.settings_btn.configure_style("plain", True)
        else:
            self.settings_btn.set_icon("gear")
            self.settings_btn.configure_style("glass", False)

    @property
    def input(self) -> QLineEdit:
        return self._input

    @property
    def list_layout(self):
        return self._list_layout

    @property
    def list_container(self) -> TodoListContainer:
        return self._list_container

    @property
    def scroll(self) -> QScrollArea:
        return self._scroll


# ---------------------------------------------------------------------------
# 配色方案选择控件
# ---------------------------------------------------------------------------


class SchemeCard(QAbstractButton):
    """配色方案卡片：用该色系的背景/主色/辅助色/表面色/文字色绘制迷你预览。"""

    def __init__(self, scheme_id: str, color_provider, seed_provider, parent=None):
        super().__init__(parent)
        self.scheme_id = scheme_id
        self._provider = color_provider
        self._seed_provider = seed_provider
        self._hover = False
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(62)
        self.setMinimumWidth(84)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        spec = BUILTIN_COLOR_SCHEMES.get(scheme_id)
        if spec:
            self.setToolTip(f"{spec['name']}：{spec['desc']}")
        else:
            self.setToolTip("自定义颜色：主色、辅助色、背景、表面、文字、边框均可自由调整")

    def _set_hover(self, value: bool):
        if self._hover != value:
            self._hover = value
            self.update()

    def enterEvent(self, event):
        self._set_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._set_hover(False)
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._provider()
        seeds = self._seed_provider(self.scheme_id)
        w, h = self.width(), self.height()
        if w <= 8 or h <= 8:
            p.end()
            return
        selected = self.isChecked()
        hovered = self._hover and self.isEnabled()

        bg_hex = _normalize_hex(seeds.get("background")) or "#111318"
        surface_hex = _normalize_hex(seeds.get("surface")) or bg_hex
        text_hex = _ensure_contrast(
            seeds.get("text") or "#FFFFFF", [bg_hex, surface_hex], 4.5
        )
        primary_hex = _normalize_hex(seeds.get("primary")) or "#0A84FF"
        accent_hex = _ensure_contrast(primary_hex, [bg_hex], 3.0)
        bg = QColor(bg_hex)
        surface = QColor(surface_hex)
        primary = QColor(_ensure_contrast(primary_hex, [bg_hex], 3.0))
        secondary = QColor(
            _ensure_contrast(
                seeds.get("secondary") or primary_hex, [bg_hex], 2.0
            )
        )
        cur_border = _parse_color(c.get("border", "rgba(128, 128, 128, 60)"))

        rect = QRectF(1.25, 1.25, w - 2.5, h - 2.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 12.0, 12.0)
        p.fillPath(path, QBrush(bg))

        # 迷你界面示意：主色/辅助色圆点 + 右侧表面色小卡片
        p.save()
        p.setClipPath(path)
        d = 13.0
        cy = 15.0
        p.setPen(QPen(_with_alpha(cur_border, 150), 1.0))
        p.setBrush(QBrush(primary))
        p.drawEllipse(QRectF(10.0, cy - d / 2.0, d, d))
        p.setBrush(QBrush(secondary))
        p.drawEllipse(QRectF(10.0 + d * 0.68, cy - d / 2.0, d, d))
        pill_w = max(22.0, min(44.0, w * 0.30))
        pill = QRectF(w - 10.0 - pill_w, 8.0, pill_w, 14.0)
        pill_path = QPainterPath()
        pill_path.addRoundedRect(pill, 7.0, 7.0)
        p.setPen(QPen(_with_alpha(cur_border, 130), 1.0))
        p.setBrush(QBrush(_with_alpha(surface, 245)))
        p.drawPath(pill_path)
        p.restore()

        font = QFont(self.font())
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QPen(QColor(text_hex)))
        name = COLOR_SCHEME_LABELS.get(self.scheme_id, self.scheme_id)
        p.drawText(
            QRectF(10.0, 28.0, w - 20.0, h - 32.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            name,
        )

        if selected:
            _draw_vector_icon(
                p, "check", QRectF(w - 25.0, h - 23.0, 14.0, 14.0), QColor(accent_hex)
            )
            p.setPen(QPen(_parse_color(c["primary"]), 2.0))
        else:
            p.setPen(
                QPen(
                    _parse_color(c["border_strong"]) if hovered else cur_border,
                    1.5 if hovered else 1.0,
                )
            )
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


class ColorField(QAbstractButton):
    """单个自定义颜色变量：色块 + 名称 + 十六进制值，点击弹出取色器。"""

    def __init__(self, key: str, color_provider, value_provider, parent=None):
        super().__init__(parent)
        self.key = key
        self._provider = color_provider
        self._value_provider = value_provider
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(38)
        self.setMinimumWidth(118)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip(f"点击修改{SCHEME_FIELD_LABELS.get(key, key)}")

    def _set_hover(self, value: bool):
        if self._hover != value:
            self._hover = value
            self.update()

    def enterEvent(self, event):
        self._set_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._set_hover(False)
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._provider()
        raw = self._value_provider(self.key)
        w, h = self.width(), self.height()
        if w <= 16 or h <= 8:
            p.end()
            return
        hovered = self._hover and self.isEnabled()
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 10.0, 10.0)
        fill = _mix_color(
            _parse_color(c["surface_alpha"]),
            _parse_color(c["surface_hover_alpha"]),
            0.65 if hovered else 0.0,
        )
        if c.get("style") == "default":
            fill = _parse_color(c["surface_solid"])
        p.fillPath(path, QBrush(fill))
        border = _parse_color(c["border_strong"] if hovered else c["border"])
        p.setPen(QPen(border, 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

        sw = 18.0
        sx = 9.0
        sy = (h - sw) / 2.0
        swatch = QRectF(sx + 0.5, sy + 0.5, sw - 1.0, sw - 1.0)
        swatch_path = QPainterPath()
        swatch_path.addRoundedRect(swatch, 6.0, 6.0)
        p.fillPath(swatch_path, QBrush(_parse_color(raw or "#000000")))
        p.setPen(QPen(_parse_color(c["border_strong"]), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(swatch_path)

        label_font = QFont(self.font())
        label_font.setPixelSize(12)
        label_font.setWeight(QFont.Weight.Medium)
        p.setFont(label_font)
        p.setPen(QPen(_parse_color(c["text"])))
        lx = sx + sw + 8.0
        p.drawText(
            QRectF(lx, 0.0, max(10.0, w - lx - 62.0), h),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            SCHEME_FIELD_LABELS.get(self.key, self.key),
        )

        hex_font = QFont(self.font())
        hex_font.setFamilies(["Consolas", "Cascadia Mono", "Courier New"])
        hex_font.setPixelSize(11)
        p.setFont(hex_font)
        p.setPen(QPen(_parse_color(c["subtext"])))
        p.drawText(
            QRectF(w - 64.0, 0.0, 56.0, h),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            str(raw or ""),
        )
        p.end()


# ---------------------------------------------------------------------------
# 设置面板
# ---------------------------------------------------------------------------


class SettingsPanel(RoundedPanel):
    """iOS 分组卡片式设置页：外观与质感 / 窗口行为 / 全局快捷键。"""

    def __init__(self, window: QWidget):
        super().__init__(window, 0.0)
        self._win = window
        self._provider = lambda: window.cfg.colors
        # 默认主题下隐藏分组标题与分隔线，还原平铺列表；液态玻璃下显示分组卡片
        self._group_titles: list[QLabel] = []
        self._separators: list[QWidget] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(8)
        self._back_btn = IconButton(
            "chevron_left", self._provider, tooltip="返回待办", size=32, tone="glass"
        )
        title = QLabel("设置")
        title.setObjectName("mainTitle")
        self._title_label = title
        head.addWidget(self._back_btn)
        head.addWidget(title)
        head.addStretch(1)
        lay.addLayout(head)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        content = QWidget()
        v = QVBoxLayout(content)
        v.setContentsMargins(0, 2, 6, 2)
        v.setSpacing(12)
        self._scroll.setWidget(content)
        self._scroll.viewport().setAutoFillBackground(False)
        self._scroll.viewport().setStyleSheet("background: transparent;")
        lay.addWidget(self._scroll, 1)

        # ---- 开关 ----
        self._ui_style_switch = self._make_switch(
            self._on_ui_style_changed,
            window.cfg.settings.get("ui_style", DEFAULT_UI_STYLE) == "liquid",
        )
        self._ui_style_switch.setToolTip("开启：iOS 液态玻璃；关闭：经典默认主题")
        self._theme_switch = self._make_switch(
            self._on_theme_changed, window.cfg.settings.get("theme") == "dark"
        )
        self._topmost_switch = self._make_switch(
            self._on_topmost_changed, window.cfg.settings.get("topmost")
        )
        self._topbar_switch = self._make_switch(
            self._on_topbar_changed, window.cfg.settings.get("show_top_bar")
        )
        self._lock_position_switch = self._make_switch(
            self._on_lock_position_changed, window.cfg.settings.get("lock_position")
        )
        self._lock_size_switch = self._make_switch(
            self._on_lock_size_changed, window.cfg.settings.get("lock_size")
        )
        self._autostart_switch = self._make_switch(
            self._on_autostart_changed, window.cfg.settings.get("autostart")
        )
        self._tray_switch = self._make_switch(
            self._on_start_tray_changed, window.cfg.settings.get("start_in_tray")
        )
        self._close_tray_switch = self._make_switch(
            self._on_close_tray_changed, window.cfg.settings.get("close_to_tray")
        )

        # ---- 配色方案：5 套内置色系 + 自定义 ----
        self._scheme_cards: dict[str, SchemeCard] = {}
        self._scheme_box = QWidget()
        self._scheme_box.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        sb = QVBoxLayout(self._scheme_box)
        sb.setContentsMargins(2, 8, 2, 8)
        sb.setSpacing(8)
        scheme_head = QHBoxLayout()
        scheme_head.setContentsMargins(0, 0, 0, 0)
        scheme_head.setSpacing(8)
        scheme_head.addWidget(self._row_label("配色方案"), 0, Qt.AlignmentFlag.AlignVCenter)
        scheme_head.addStretch(1)
        self._scheme_value = QLabel(COLOR_SCHEME_LABELS[window.cfg.color_scheme()])
        self._scheme_value.setObjectName("opacityValue")
        scheme_head.addWidget(self._scheme_value, 0, Qt.AlignmentFlag.AlignVCenter)
        sb.addLayout(scheme_head)
        sgrid = QGridLayout()
        sgrid.setContentsMargins(0, 0, 0, 0)
        sgrid.setHorizontalSpacing(8)
        sgrid.setVerticalSpacing(8)
        for idx, sid in enumerate(COLOR_SCHEME_IDS):
            card = SchemeCard(sid, self._provider, self._scheme_seeds)
            card.clicked.connect(lambda checked=False, s=sid: self._on_scheme_clicked(s))
            self._scheme_cards[sid] = card
            sgrid.addWidget(card, idx // 3, idx % 3)
        for col in range(3):
            sgrid.setColumnStretch(col, 1)
        sb.addLayout(sgrid)

        # ---- 自定义配色编辑器（选中「自定义」时展开）----
        self._custom_editor = QWidget()
        self._custom_editor.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground, True
        )
        ce = QVBoxLayout(self._custom_editor)
        ce.setContentsMargins(2, 8, 2, 8)
        ce.setSpacing(8)
        chead = QHBoxLayout()
        chead.setContentsMargins(0, 0, 0, 0)
        chead.setSpacing(8)
        self._custom_mode_label = QLabel("自定义颜色")
        self._custom_mode_label.setObjectName("groupTitle")
        self._reset_custom_btn = QPushButton("恢复默认")
        self._reset_custom_btn.setObjectName("linkButton")
        self._reset_custom_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reset_custom_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._reset_custom_btn.clicked.connect(self._on_reset_custom)
        chead.addWidget(self._custom_mode_label, 0, Qt.AlignmentFlag.AlignVCenter)
        chead.addStretch(1)
        chead.addWidget(self._reset_custom_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        ce.addLayout(chead)
        cgrid = QGridLayout()
        cgrid.setContentsMargins(0, 0, 0, 0)
        cgrid.setHorizontalSpacing(8)
        cgrid.setVerticalSpacing(8)
        self._color_fields: dict[str, ColorField] = {}
        for idx, key in enumerate(SCHEME_KEYS):
            field = ColorField(key, self._provider, self._custom_value)
            field.clicked.connect(
                lambda checked=False, k=key: self._pick_custom_color(k)
            )
            self._color_fields[key] = field
            cgrid.addWidget(field, idx // 2, idx % 2)
        cgrid.setColumnStretch(0, 1)
        cgrid.setColumnStretch(1, 1)
        ce.addLayout(cgrid)
        self._contrast_note = QLabel("")
        self._contrast_note.setObjectName("contrastNote")
        self._contrast_note.setWordWrap(True)
        ce.addWidget(self._contrast_note)
        self._custom_editor.setVisible(window.cfg.color_scheme() == CUSTOM_SCHEME_ID)

        # ---- 滑块 ----
        self._opacity_value = QLabel(f"{int(window.cfg.settings.get('opacity'))}%")
        self._opacity_value.setObjectName("opacityValue")
        self._opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self._opacity_slider.setRange(40, 100)
        self._opacity_slider.setValue(int(window.cfg.settings.get("opacity")))
        self._opacity_slider.setFixedHeight(22)
        self._opacity_slider.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self._opacity_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self._opacity_slider.valueChanged.connect(self._on_opacity_changed)

        self._radius_value = QLabel(
            f"{int(window.cfg.settings.get('corner_radius'))}px"
        )
        self._radius_value.setObjectName("opacityValue")
        self._radius_slider = QSlider(Qt.Orientation.Horizontal)
        self._radius_slider.setRange(8, 40)
        self._radius_slider.setValue(int(window.cfg.settings.get("corner_radius")))
        self._radius_slider.setFixedHeight(22)
        self._radius_slider.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self._radius_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self._radius_slider.valueChanged.connect(self._on_radius_changed)

        # ---- 快捷键 ----
        self._show_hotkey_edit = HotkeyEdit(
            self._provider, window.cfg.settings.get("show_hotkey"), self
        )
        self._show_hotkey_edit.hotkey_changed.connect(self._on_show_hotkey_changed)
        self._new_hotkey_edit = HotkeyEdit(
            self._provider, window.cfg.settings.get("new_todo_hotkey"), self
        )
        self._new_hotkey_edit.hotkey_changed.connect(self._on_new_hotkey_changed)

        # ---- 分组卡片：外观与质感 ----
        group, body = self._make_group("外观与质感")
        self._add_row(
            body, self._make_switch_row("液态玻璃主题", self._ui_style_switch), True
        )
        self._add_row(body, self._make_switch_row("深色模式", self._theme_switch))
        self._add_row(body, self._scheme_box)
        self._custom_editor_sep = self._add_row(body, self._custom_editor)
        self._add_row(body, self._make_switch_row("显示顶部信息栏", self._topbar_switch))
        self._add_row(
            body,
            self._make_slider_row(
                "磨砂透明度", self._opacity_value, self._opacity_slider
            ),
        )
        self._add_row(
            body,
            self._make_slider_row(
                "窗体圆角大小", self._radius_value, self._radius_slider
            ),
        )
        v.addLayout(group)

        # ---- 分组卡片：窗口行为 ----
        group, body = self._make_group("窗口行为")
        self._add_row(body, self._make_switch_row("桌面置顶", self._topmost_switch), True)
        self._add_row(
            body,
            self._make_switch_row("锁定位置（禁止拖动）", self._lock_position_switch),
        )
        self._add_row(
            body,
            self._make_switch_row("锁定大小（禁止缩放）", self._lock_size_switch),
        )
        self._add_row(body, self._make_switch_row("开机自启", self._autostart_switch))
        self._add_row(
            body, self._make_switch_row("启动时隐藏到托盘", self._tray_switch)
        )
        self._add_row(
            body, self._make_switch_row("关闭时最小化到托盘", self._close_tray_switch)
        )
        v.addLayout(group)

        # ---- 分组卡片：全局快捷键 ----
        group, body = self._make_group("全局快捷键")
        self._add_row(
            body,
            self._make_hotkey_row("唤起组件", self._show_hotkey_edit),
            True,
        )
        self._add_row(
            body, self._make_hotkey_row("新建待办", self._new_hotkey_edit)
        )
        v.addLayout(group)

        self._github_btn = QPushButton("GitHub 项目仓库  ↗")
        self._github_btn.setObjectName("githubButton")
        self._github_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._github_btn.setFixedHeight(38)
        self._github_btn.clicked.connect(self._open_github)
        v.addWidget(self._github_btn)

        self._version_label = QLabel(f"版本 v{APP_VERSION}")
        self._version_label.setObjectName("versionLabel")
        self._version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self._version_label)
        v.addStretch(1)

        self._back_btn.clicked.connect(lambda: self._win.set_settings_open(False))

    # ---- 分组与行构建 ----
    def _make_group(self, title_text: str):
        wrap = QVBoxLayout()
        wrap.setContentsMargins(0, 0, 0, 0)
        wrap.setSpacing(6)
        if title_text:
            head = QLabel(title_text)
            head.setObjectName("groupTitle")
            wrap.addWidget(head)
            self._group_titles.append(head)
        card = GlassCard(self._provider, radius=18.0)
        body = QVBoxLayout(card)
        body.setContentsMargins(14, 4, 14, 4)
        body.setSpacing(0)
        wrap.addWidget(card)
        return wrap, body

    def _add_row(self, body: QVBoxLayout, row: QWidget, first: bool = False):
        sep_wrap = None
        if not first:
            sep_wrap = QWidget()
            sep_wrap.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            sh = QHBoxLayout(sep_wrap)
            sh.setContentsMargins(2, 0, 2, 0)
            sh.setSpacing(0)
            sep = QFrame()
            sep.setObjectName("groupSeparator")
            sep.setFixedHeight(1)
            sh.addWidget(sep)
            self._separators.append(sep_wrap)
            body.addWidget(sep_wrap)
        body.addWidget(row)
        return sep_wrap

    @staticmethod
    def _row_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("settingLabel")
        return label

    def _make_switch_row(self, text: str, switch: QWidget) -> QWidget:
        row = QWidget()
        row.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        row.setFixedHeight(44)
        h = QHBoxLayout(row)
        h.setContentsMargins(2, 0, 2, 0)
        h.setSpacing(10)
        h.addWidget(self._row_label(text), 0, Qt.AlignmentFlag.AlignVCenter)
        h.addStretch(1)
        h.addWidget(switch, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    def _make_slider_row(
        self, text: str, value_label: QLabel, slider: QSlider
    ) -> QWidget:
        row = QWidget()
        row.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        v = QVBoxLayout(row)
        v.setContentsMargins(2, 8, 2, 8)
        v.setSpacing(6)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        top.addWidget(self._row_label(text), 0, Qt.AlignmentFlag.AlignVCenter)
        top.addStretch(1)
        top.addWidget(value_label, 0, Qt.AlignmentFlag.AlignVCenter)
        v.addLayout(top)
        v.addWidget(slider)
        return row

    def _make_hotkey_row(self, text: str, edit: HotkeyEdit) -> QWidget:
        row = QWidget()
        row.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        row.setFixedHeight(44)
        h = QHBoxLayout(row)
        h.setContentsMargins(2, 0, 2, 0)
        h.setSpacing(10)
        h.addWidget(self._row_label(text), 0, Qt.AlignmentFlag.AlignVCenter)
        h.addStretch(1)
        h.addWidget(edit, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    def _make_switch(self, handler, default: bool) -> MaterialSwitch:
        switch = MaterialSwitch(
            lambda: self._win.cfg.colors, checked=default, parent=self
        )
        switch.toggled.connect(handler)
        return switch

    def set_radii_for_radius(self, radius: float):
        self.set_radius(radius)

    def apply_style(self):
        """按当前界面主题切换设置页外观：液态玻璃分组卡片 ↔ 默认主题平铺列表。"""
        default = self._win.cfg.colors.get("style") == "default"
        custom_active = self._win.cfg.color_scheme() == CUSTOM_SCHEME_ID
        for label in self._group_titles:
            label.setVisible(not default)
        for sep in self._separators:
            focus = sep is not self._custom_editor_sep or custom_active
            sep.setVisible(not default and focus)
        if default:
            self._back_btn.set_icon("close")
            self._back_btn.configure_style("plain", False)
        else:
            self._back_btn.set_icon("chevron_left")
            self._back_btn.configure_style("glass", False)
        name = "sectionLabel" if default else "mainTitle"
        if self._title_label.objectName() != name:
            self._title_label.setObjectName(name)
            st = self._title_label.style()
            if st is not None:
                st.unpolish(self._title_label)
                st.polish(self._title_label)
        self.update()

    def sync_from_cfg(self):
        cfg = self._win.cfg
        pairs = [
            (
                self._ui_style_switch,
                cfg.settings.get("ui_style", DEFAULT_UI_STYLE) == "liquid",
            ),
            (self._theme_switch, cfg.settings.get("theme") == "dark"),
            (self._topmost_switch, cfg.settings.get("topmost")),
            (self._topbar_switch, cfg.settings.get("show_top_bar")),
            (self._lock_position_switch, cfg.settings.get("lock_position")),
            (self._lock_size_switch, cfg.settings.get("lock_size")),
            (self._autostart_switch, cfg.settings.get("autostart")),
            (self._tray_switch, cfg.settings.get("start_in_tray")),
            (self._close_tray_switch, cfg.settings.get("close_to_tray")),
        ]
        for switch, value in pairs:
            switch.blockSignals(True)
            switch.setChecked(value)
            switch.blockSignals(False)
        self._opacity_slider.blockSignals(True)
        self._opacity_slider.setValue(int(cfg.settings.get("opacity")))
        self._opacity_slider.blockSignals(False)
        self._opacity_value.setText(f"{int(cfg.settings.get('opacity'))}%")
        self._radius_slider.blockSignals(True)
        self._radius_slider.setValue(int(cfg.settings.get("corner_radius")))
        self._radius_slider.blockSignals(False)
        self._radius_value.setText(f"{int(cfg.settings.get('corner_radius'))}px")
        self._show_hotkey_edit.set_hotkey(cfg.settings.get("show_hotkey"))
        self._new_hotkey_edit.set_hotkey(cfg.settings.get("new_todo_hotkey"))
        self._sync_scheme_ui()

    # ---- 配色方案 ----
    def _scheme_seeds(self, scheme_id: str) -> dict:
        cfg = self._win.cfg
        mode = cfg.theme_mode()
        if scheme_id == CUSTOM_SCHEME_ID:
            return cfg.custom_seed(mode)
        spec = BUILTIN_COLOR_SCHEMES.get(scheme_id)
        if spec is None:
            return BUILTIN_COLOR_SCHEMES[DEFAULT_COLOR_SCHEME]["seeds"][mode]
        return spec["seeds"][mode]

    def _custom_value(self, key: str) -> str:
        return self._win.cfg.custom_seed().get(key, "#000000")

    def _on_scheme_clicked(self, scheme_id: str):
        self._win.set_color_scheme(scheme_id)
        self._sync_scheme_ui()

    def _on_reset_custom(self):
        self._win.reset_custom_colors()

    def _pick_custom_color(self, key: str):
        label = SCHEME_FIELD_LABELS.get(key, key)
        current = _parse_color(self._custom_value(key))
        color = QColorDialog.getColor(current, self, f"选择{label}")
        if color.isValid():
            self._win.set_custom_color(key, color.name())

    def _sync_scheme_ui(self):
        cfg = self._win.cfg
        scheme = cfg.color_scheme()
        for sid, card in self._scheme_cards.items():
            card.blockSignals(True)
            card.setChecked(sid == scheme)
            card.blockSignals(False)
            card.update()
        self._scheme_value.setText(COLOR_SCHEME_LABELS.get(scheme, scheme))
        show_custom = scheme == CUSTOM_SCHEME_ID
        self._custom_editor.setVisible(show_custom)
        if self._custom_editor_sep is not None:
            self._custom_editor_sep.setVisible(show_custom)
        mode_text = "深色" if cfg.theme_mode() == "dark" else "浅色"
        self._custom_mode_label.setText(f"自定义颜色 · {mode_text}模式")
        for field in self._color_fields.values():
            field.update()
        self._refresh_contrast_note()

    def _refresh_contrast_note(self):
        cfg = self._win.cfg
        c = cfg.colors
        if cfg.color_scheme() != CUSTOM_SCHEME_ID or "background" not in c:
            self._contrast_note.setText("")
            return
        bg = c["background"]
        surface = c.get("surface", bg)
        text_ratio = min(
            _contrast_ratio(c["text"], bg), _contrast_ratio(c["text"], surface)
        )
        primary_ratio = _contrast_ratio(c["primary"], bg)
        button_ratio = _contrast_ratio(c["on_primary"], c["primary"])
        raw = cfg.custom_seed()
        adjusted = []
        if _normalize_hex(raw.get("text")) != _normalize_hex(c["text"]):
            adjusted.append("文字色")
        if _normalize_hex(raw.get("primary")) != _normalize_hex(c["primary"]):
            adjusted.append("主色")
        if _normalize_hex(raw.get("secondary")) != _normalize_hex(c["secondary"]):
            adjusted.append("辅助色")
        lines = [
            f"对比度 · 文字 {text_ratio:.1f}:1 · 主色 {primary_ratio:.1f}:1 · 按钮 {button_ratio:.1f}:1"
        ]
        if adjusted:
            lines.append(
                f"已自动微调{'、'.join(adjusted)}以保证可读性（文字 ≥ 4.5:1，主色与按钮 ≥ 3:1）"
            )
        else:
            lines.append("满足 WCAG AA：文字 ≥ 4.5:1，主色与按钮 ≥ 3:1")
        self._contrast_note.setText("\n".join(lines))

    # ---- 设置回调 ----
    def _on_ui_style_changed(self, checked: bool):
        self._win.set_ui_style("liquid" if checked else "default")

    def _on_theme_changed(self, checked: bool):
        self._win.set_theme("dark" if checked else "light")

    def _on_topmost_changed(self, checked: bool):
        self._win.set_topmost(checked)

    def _on_topbar_changed(self, checked: bool):
        self._win.set_setting("show_top_bar", checked)
        self._win._update_top_bar_visibility()

    def _on_lock_position_changed(self, checked: bool):
        self._win.set_setting("lock_position", checked)

    def _on_lock_size_changed(self, checked: bool):
        self._win.set_setting("lock_size", checked)
        self._win._update_resize_cursor()

    def _on_autostart_changed(self, checked: bool):
        self._win.set_autostart(checked)

    def _on_start_tray_changed(self, checked: bool):
        self._win.set_setting("start_in_tray", checked)

    def _on_close_tray_changed(self, checked: bool):
        self._win.set_setting("close_to_tray", checked)

    def _on_opacity_changed(self, value: int):
        self._opacity_value.setText(f"{value}%")
        self._win.set_opacity(value)

    def _on_radius_changed(self, value: int):
        self._radius_value.setText(f"{value}px")
        self._win.set_corner_radius(value)

    def _on_show_hotkey_changed(self, text: str):
        self._win.set_hotkey("show_hotkey", text)

    def _on_new_hotkey_changed(self, text: str):
        self._win.set_hotkey("new_todo_hotkey", text)

    def _open_github(self):
        QDesktopServices.openUrl(QUrl(GITHUB_REPO_URL))


# ---------------------------------------------------------------------------
# QSS
# ---------------------------------------------------------------------------


def build_qss(c: dict) -> str:
    return f"""
    * {{
        outline: none;
    }}
    QWidget {{
        background: transparent;
        color: {c['text']};
        font-family: "Segoe UI Variable Display", "Segoe UI", "Microsoft YaHei UI", "PingFang SC", "Noto Sans SC", sans-serif;
        font-size: 13px;
    }}
    QToolTip {{
        background-color: {c['surface_solid']};
        color: {c['text']};
        border: 1px solid {c['border_strong']};
        border-radius: 8px;
        padding: 6px 10px;
        font-size: 12px;
    }}
    QLabel#topbarCount {{
        color: {c['text']};
        font-size: 13px;
        font-weight: 600;
    }}
    QLabel#mainTitle {{
        font-size: 17px;
        font-weight: 700;
    }}
    QLabel#sectionLabel {{
        font-size: 15px;
        font-weight: 600;
    }}
    QLabel#groupTitle {{
        color: {c['subtext']};
        font-size: 12px;
        font-weight: 600;
        padding-left: 4px;
    }}
    QLabel#settingLabel {{
        color: {c['text']};
        font-size: 13px;
        font-weight: 500;
    }}
    QLabel#opacityValue {{
        color: {c['primary']};
        font-size: 12px;
        font-weight: 600;
        min-width: 30px;
        padding: 2px 8px;
        background-color: {c['primary_soft']};
        border-radius: 9px;
    }}
    QLineEdit#todoInput {{
        background-color: {c['input']};
        border: 1px solid {c['border']};
        border-radius: 14px;
        padding: 0px 16px;
        font-size: 14px;
        color: {c['text']};
        selection-background-color: {c['primary']};
        selection-color: {c['on_primary']};
    }}
    QLineEdit#todoInput:hover {{
        border: 1px solid {c['border_strong']};
    }}
    QLineEdit#todoInput:focus {{
        border: 1px solid {c['primary']};
        background-color: {c['input_focus']};
    }}
    QLineEdit#editInput {{
        background-color: {c['input_focus']};
        border: 1px solid {c['primary']};
        border-radius: 10px;
        padding: 4px 10px;
        color: {c['text']};
        font-size: 13px;
        selection-background-color: {c['primary']};
        selection-color: {c['on_primary']};
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 6px;
        margin: 4px 0 4px 0;
    }}
    QScrollBar::handle:vertical {{
        background: {c['scroll']};
        border-radius: 3px;
        min-height: 32px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {c['primary']};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0;
        background: none;
    }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: none;
    }}
    QFrame#groupSeparator {{
        background-color: {c['separator']};
        border: none;
    }}
    QLabel#todoTitle {{
        font-size: 14px;
        font-weight: 500;
        color: {c['text']};
    }}
    QLabel#todoTitle[done="true"] {{
        color: {c['subtext']};
        font-weight: 400;
    }}
    QPushButton#githubButton {{
        background-color: {c['surface_alpha']};
        color: {c['primary']};
        border: 1px solid {c['border']};
        border-radius: 19px;
        padding: 0 14px;
        font-size: 13px;
        font-weight: 600;
    }}
    QPushButton#githubButton:hover {{
        background-color: {c['primary_soft']};
        border: 1px solid {c['primary']};
    }}
    QPushButton#githubButton:pressed {{
        background-color: {c['primary']};
        color: {c['on_primary']};
    }}
    QLabel#versionLabel {{
        color: {c['subtext']};
        font-size: 11px;
        padding: 2px 0;
    }}
    QPushButton#linkButton {{
        background-color: {c['primary_soft']};
        border: none;
        color: {c['primary_hover']};
        font-size: 12px;
        font-weight: 600;
        padding: 4px 10px;
        border-radius: 8px;
    }}
    QPushButton#linkButton:hover {{
        background-color: {c['primary']};
        color: {c['on_primary']};
    }}
    QLabel#contrastNote {{
        color: {c['subtext']};
        font-size: 11px;
        line-height: 1.5;
        padding: 0 2px;
    }}
    QSlider {{
        background: transparent;
    }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: {c['track_off']};
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c['primary']}, stop:1 {c.get('secondary', c['primary_hover'])});
        border-radius: 2px;
    }}
    QSlider::add-page:horizontal {{
        background: {c['track_off']};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: #FFFFFF;
        border: 1px solid rgba(0, 0, 0, 44);
        width: 18px;
        height: 18px;
        margin: -7px 0;
        border-radius: 9px;
    }}
    QSlider::handle:horizontal:hover {{
        border: 2px solid {c['primary']};
    }}
    QMenu {{
        background-color: {c['surface_solid']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 10px;
        padding: 6px;
    }}
    QMenu::item {{
        background: transparent;
        padding: 7px 18px;
        border-radius: 7px;
    }}
    QMenu::item:selected {{
        background-color: {c['surface_hover']};
    }}
    QMenu::separator {{
        height: 1px;
        background: {c['border']};
        margin: 4px 6px;
    }}
    QMessageBox {{
        background-color: {c['surface_solid']};
    }}
    QMessageBox QLabel {{
        color: {c['text']};
    }}
    QMessageBox QPushButton {{
        background-color: {c['primary']};
        color: {c['on_primary']};
        border: none;
        border-radius: 9px;
        padding: 7px 18px;
        min-width: 60px;
    }}
    """


# ---------------------------------------------------------------------------
# 轻提示 Toast（底部居中胶囊，自动淡入淡出）
# ---------------------------------------------------------------------------


class Toast(QWidget):
    """窗口内轻提示：液态玻璃胶囊 + 自动淡出，不拦截鼠标事件。"""

    def __init__(self, window: QWidget):
        super().__init__(window)
        self._win = window
        self._text = ""
        self._hold_ms = 1500
        self._fading_in = True
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.finished.connect(self._on_anim_finished)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()

    @staticmethod
    def _font() -> QFont:
        font = QFont()
        font.setFamilies(
            [
                "Segoe UI Variable Display",
                "Segoe UI",
                "Microsoft YaHei UI",
                "PingFang SC",
            ]
        )
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        return font

    def show_message(self, text: str, hold_ms: int = 1500):
        self._text = str(text)
        fm = QFontMetrics(self._font())
        width = max(76, fm.horizontalAdvance(self._text) + 36)
        self.setFixedSize(int(width), 32)
        self._hold_ms = hold_ms
        self._timer.stop()
        self._layout_in_window()
        self.show()
        self.raise_()
        self.update()
        self._start_fade(1.0, 180, fading_in=True)

    def _start_fade(self, target: float, ms: int, fading_in: bool):
        self._fading_in = fading_in
        self._anim.stop()
        self._anim.setDuration(ms)
        self._anim.setStartValue(self._effect.opacity())
        self._anim.setEndValue(target)
        self._anim.start()

    def _on_anim_finished(self):
        if self._fading_in:
            self._timer.start(self._hold_ms)
        else:
            self.hide()

    def _fade_out(self):
        self._start_fade(0.0, 240, fading_in=False)

    def _layout_in_window(self):
        w = self._win.width()
        h = self._win.height()
        x = max(0, (w - self.width()) // 2)
        y = max(0, h - self.height() - 74)
        self.move(x, y)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self._win.cfg.colors
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = rect.height() / 2.0
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        solid = _parse_color(c["surface_solid"])
        if c.get("style") == "default":
            # 默认主题：纯色胶囊 + 细描边
            p.fillPath(path, QBrush(_with_alpha(solid, 242)))
            p.setPen(QPen(_parse_color(c["border_strong"]), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        else:
            _paint_glass_surface(
                p,
                path,
                rect,
                c,
                fill_top=_with_alpha(solid, 232),
                fill_bottom=_with_alpha(solid, 218),
                sheen_strength=0.55,
                shadow_strength=0.4,
            )
        p.setFont(self._font())
        p.setPen(QPen(_parse_color(c["text"])))
        p.drawText(
            rect.adjusted(12, 0, -12, 0),
            Qt.AlignmentFlag.AlignCenter,
            self._text,
        )
        p.end()


# ---------------------------------------------------------------------------
# 主窗口
# ---------------------------------------------------------------------------


class MainWindow(QWidget):
    def __init__(self, cfg: Config):
        super().__init__()
        self.cfg = cfg
        self._really_quit = False
        self._tray_notice_shown = False
        self._tray_available = False
        self._tray: QSystemTrayIcon | None = None
        self._tray_theme: object | None = None
        self._page_fade_anim: QPropertyAnimation | None = None
        self._animate_next_row = False
        self._toast: Toast | None = None
        self._geometry_save_timer = QTimer(self)
        self._geometry_save_timer.setSingleShot(True)
        self._geometry_save_timer.setInterval(450)
        self._geometry_save_timer.timeout.connect(self._save_geometry)
        self._effects_timer = QTimer(self)
        self._effects_timer.setSingleShot(True)
        self._effects_timer.setInterval(140)
        self._effects_timer.timeout.connect(self._apply_win_effects)
        # 设置项（透明度/圆角）去抖落盘
        self._settings_save_timer = QTimer(self)
        self._settings_save_timer.setSingleShot(True)
        self._settings_save_timer.setInterval(300)
        self._settings_save_timer.timeout.connect(self.cfg.save_settings)
        # 待办行控件缓存与延迟操作合并
        self._rows: dict[str, TodoRow] = {}
        self._pending_toggles: dict[str, bool] = {}
        self._pending_deletes: set[str] = set()
        self._toggle_flush_timer = QTimer(self)
        self._toggle_flush_timer.setSingleShot(True)
        self._toggle_flush_timer.setInterval(0)
        self._toggle_flush_timer.timeout.connect(self._flush_pending_toggles)
        self._last_error_notice = 0.0
        self._notices_pending: list[str] = list(cfg.notices)

        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowSystemMenuHint
        )
        self.setWindowFlags(flags)
        if cfg.settings.get("topmost"):
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(APP_DISPLAY_NAME)
        self.setWindowIcon(_make_icon(cfg.colors))
        self.setMinimumSize(340, 460)
        self.setMaximumSize(560, 820)

        geometry = cfg.settings.get("geometry")
        if isinstance(geometry, list) and len(geometry) == 4:
            try:
                w = max(self.minimumWidth(), min(self.maximumWidth(), int(geometry[2])))
                h = max(
                    self.minimumHeight(), min(self.maximumHeight(), int(geometry[3]))
                )
                self.setGeometry(int(geometry[0]), int(geometry[1]), w, h)
            except (TypeError, ValueError):
                self.resize(400, 620)
        else:
            self.resize(400, 620)

        self._build_ui()
        self.apply_theme()
        self._setup_tray()
        self.cfg.on_error = self._on_storage_error
        self._restore_geometry_if_needed()
        self.setWindowOpacity(int(cfg.settings.get("opacity")) / 100.0)
        self._sync_controls()

        if cfg.settings.get("autostart"):
            ok, _ = set_autostart(True)
            if not ok:
                cfg.settings["autostart"] = False
                cfg.save_settings()
                self._sync_controls()

        if self._notices_pending:
            QTimer.singleShot(0, self._flush_notices)

    # -------------------------------------------------------------- 数据提示
    def _on_storage_error(self, message: str):
        """存储失败提示（节流，避免滑块/连续操作时弹窗轰炸）。"""
        now = time.monotonic()
        if now - self._last_error_notice < 8.0:
            return
        self._last_error_notice = now
        if self._tray is not None:
            self._tray.showMessage(
                APP_DISPLAY_NAME,
                message,
                QSystemTrayIcon.MessageIcon.Warning,
                5000,
            )
        elif self.isVisible():
            QMessageBox.warning(self, APP_DISPLAY_NAME, message)

    def _flush_notices(self):
        """展示启动加载阶段发现的数据异常（如文件损坏已备份）。"""
        if not self._notices_pending:
            return
        text = "\n".join(self._notices_pending)
        self._notices_pending.clear()
        if self._tray is not None and not self.isVisible():
            self._tray.showMessage(
                APP_DISPLAY_NAME,
                text,
                QSystemTrayIcon.MessageIcon.Warning,
                8000,
            )
        else:
            QMessageBox.warning(self, APP_DISPLAY_NAME, text)

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(
            WINDOW_OUTER_MARGIN,
            WINDOW_OUTER_MARGIN,
            WINDOW_OUTER_MARGIN,
            WINDOW_OUTER_MARGIN,
        )
        outer.setSpacing(14)

        provider = lambda: self.cfg.colors

        self._top_bar = TopBar(self, provider)
        outer.addWidget(self._top_bar)

        self._main_panel = MainPanel(self, provider)
        self._settings = SettingsPanel(self)
        self._stack = QStackedWidget(self)
        self._stack.addWidget(self._main_panel)  # 页面 0：待办视图
        self._stack.addWidget(self._settings)  # 页面 1：设置视图
        outer.addWidget(self._stack, 1)

        self._toast = Toast(self)

        self._update_top_bar_visibility()

    # -------------------------------------------------------------- 主题
    def apply_theme(self):
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_qss(self.cfg.colors))
        icon = _make_icon(self.cfg.colors)
        self.setWindowIcon(icon)
        if app:
            app.setWindowIcon(icon)
        self._apply_input_palette()
        self._update_radii()
        self._top_bar.apply_style()
        self._main_panel.apply_style()
        self._settings.apply_style()
        self._top_bar.update()
        self._main_panel.update()
        self._main_panel.list_container.update()
        self._settings.update()
        self._sync_controls()
        self._refresh_todos()
        # 自定义绘制控件（玻璃卡片、按钮、开关等）读取主题 token 实时上色，需整体重绘
        for child in self.findChildren(QWidget):
            child.update()
        if self._toast is not None:
            self._toast.update()
        if self.isVisible():
            self._effects_timer.start(0)

    def _apply_input_palette(self):
        c = self.cfg.colors
        edit = self._main_panel.input
        pal = edit.palette()
        ph = _parse_color(c["subtext"])
        ph.setAlpha(170)
        pal.setColor(QPalette.ColorRole.PlaceholderText, ph)
        edit.setPalette(pal)

    def _update_radii(self):
        radius = float(self.cfg.settings.get("corner_radius", DEFAULT_CORNER_RADIUS))
        self._top_bar.set_radii_for_radius(radius)
        self._main_panel.set_radii_for_radius(radius)
        self._settings.set_radii_for_radius(radius)

    def toggle_theme(self):
        self.set_theme("light" if self.cfg.settings.get("theme") == "dark" else "dark")

    def set_theme(self, theme: str):
        if theme not in ("dark", "light"):
            return
        self.cfg.settings["theme"] = theme
        self.cfg.save_settings()
        self.apply_theme()

    def set_ui_style(self, style: str):
        """切换界面主题：liquid（iOS 液态玻璃）/ default（原版默认主题）。"""
        style = "default" if style == "default" else DEFAULT_UI_STYLE
        if style == self.cfg.settings.get("ui_style", DEFAULT_UI_STYLE):
            return
        self.cfg.settings["ui_style"] = style
        self.cfg.save_settings()
        self.apply_theme()
        self._show_toast(f"已切换为{UI_STYLE_LABELS[style]}")

    def set_color_scheme(self, scheme_id: str):
        """切换配色方案：5 套内置色系或「自定义」。"""
        if scheme_id not in COLOR_SCHEME_IDS:
            return
        cfg = self.cfg
        prev = cfg.color_scheme()
        if scheme_id == prev:
            self.apply_theme()
            return
        if scheme_id == CUSTOM_SCHEME_ID:
            cfg.ensure_custom_from(prev)
        cfg.settings["color_scheme"] = scheme_id
        cfg.save_settings()
        self.apply_theme()
        self._show_toast(f"已切换配色：{COLOR_SCHEME_LABELS[scheme_id]}")

    def set_custom_color(self, key: str, value: str):
        """覆盖自定义配色中的单个颜色变量（仅当前深浅模式），立即生效并落盘。"""
        if key not in SCHEME_KEYS:
            return
        hexv = _normalize_hex(value)
        if hexv is None:
            return
        cfg = self.cfg
        mode = cfg.theme_mode()
        seed = cfg.custom_seed(mode)
        if seed.get(key) == hexv and cfg.color_scheme() == CUSTOM_SCHEME_ID:
            return
        seed[key] = hexv
        data = cfg.settings.get("custom_colors")
        if not isinstance(data, dict):
            data = _default_custom_colors()
        data[mode] = seed
        cfg.settings["custom_colors"] = data
        cfg.settings["color_scheme"] = CUSTOM_SCHEME_ID
        cfg.save_settings()
        self.apply_theme()

    def reset_custom_colors(self):
        """把当前深浅模式的自定义配色恢复为经典色系默认值。"""
        cfg = self.cfg
        mode = cfg.theme_mode()
        data = cfg.settings.get("custom_colors")
        if not isinstance(data, dict):
            data = _default_custom_colors()
        data[mode] = dict(
            BUILTIN_COLOR_SCHEMES[DEFAULT_COLOR_SCHEME]["seeds"][mode]
        )
        cfg.settings["custom_colors"] = data
        cfg.save_settings()
        self.apply_theme()
        self._show_toast("已恢复默认自定义颜色")

    # -------------------------------------------------------------- 设置
    def set_setting(self, key: str, value):
        self.cfg.settings[key] = value
        self.cfg.save_settings()
        self._sync_controls()

    def set_topmost(self, enabled: bool):
        self.set_setting("topmost", bool(enabled))
        self._apply_topmost_flag()

    def _apply_topmost_flag(self):
        wants = bool(self.cfg.settings.get("topmost"))
        has = bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        if wants == has:
            return
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, wants)
        if was_visible:
            self.show()
            self.setWindowOpacity(int(self.cfg.settings.get("opacity")) / 100.0)

    def set_opacity(self, value: int):
        value = max(40, min(100, int(value)))
        self.cfg.settings["opacity"] = value
        self.setWindowOpacity(value / 100.0)
        # 拖动过程中只写内存 + 去抖落盘，不做全量控件同步
        self._settings_save_timer.start()

    def set_corner_radius(self, value: int):
        value = max(8, min(40, int(value)))
        self.cfg.settings["corner_radius"] = value
        self._update_radii()
        if self.isVisible():
            self._effects_timer.start()
        self._settings_save_timer.start()

    def set_hotkey(self, key: str, text: str):
        self.cfg.settings[key] = str(text)
        self.cfg.save_settings()
        self._register_hotkeys()
        self._show_toast(f"快捷键已更新为 {text}")

    def set_autostart(self, enabled: bool):
        ok, error = set_autostart(bool(enabled))
        if ok:
            self.cfg.settings["autostart"] = bool(enabled)
            self.cfg.save_settings()
            self._sync_controls()
        else:
            self._sync_controls()
            if not self.isVisible():
                self.show_main_window()
            QMessageBox.warning(self, APP_DISPLAY_NAME, f"开机自启设置失败：\n{error}")

    def set_settings_open(self, open_: bool):
        page = self._settings if open_ else self._main_panel
        switching = self._stack.currentWidget() is not page
        self._stack.setCurrentIndex(1 if open_ else 0)
        if open_:
            self._settings.sync_from_cfg()
        for btn in (self._top_bar.settings_btn, self._main_panel.settings_btn):
            btn.blockSignals(True)
            btn.set_active(bool(open_))
            btn.blockSignals(False)
        if switching and self.isVisible():
            self._animate_page_in(page)
        if self.isVisible():
            self._effects_timer.start(0)

    def _animate_page_in(self, widget: QWidget, duration: int = 220):
        """页面切换时的淡入过渡，避免生硬地整页替换。"""
        prev = self._page_fade_anim
        if prev is not None:
            try:
                prev.stop()
            except RuntimeError:
                pass
            self._page_fade_anim = None
        for page in (self._main_panel, self._settings):
            if page is not widget and page.graphicsEffect() is not None:
                page.setGraphicsEffect(None)
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(0.0)
        widget.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(duration)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _cleanup():
            if widget.graphicsEffect() is effect:
                widget.setGraphicsEffect(None)

        anim.finished.connect(_cleanup)
        self._page_fade_anim = anim
        anim.start()

    def _show_toast(self, text: str):
        if self._toast is not None:
            self._toast.show_message(text)

    def settings_open(self) -> bool:
        return self._stack.currentWidget() is self._settings

    def drag_locked(self) -> bool:
        return bool(self.cfg.settings.get("lock_position"))

    def _update_resize_cursor(self):
        locked = bool(self.cfg.settings.get("lock_size"))
        self._main_panel._grip.setCursor(
            Qt.CursorShape.ArrowCursor if locked else Qt.CursorShape.SizeFDiagCursor
        )

    def _update_top_bar_visibility(self):
        show = bool(self.cfg.settings.get("show_top_bar", True))
        self._top_bar.setVisible(show)
        self._main_panel.settings_btn.setVisible(not show)
        if self.isVisible():
            self._effects_timer.start(0)

    def _open_github(self):
        QDesktopServices.openUrl(QUrl(GITHUB_REPO_URL))

    # -------------------------------------------------------------- 待办
    def reveal_add_input(self):
        self.show_main_window()
        if self.settings_open():
            self.set_settings_open(False)
        self._main_panel.input.setFocus(Qt.FocusReason.OtherFocusReason)
        self._main_panel.input.selectAll()

    def _add_from_input(self):
        text = self._main_panel.input.text().strip()
        if not text:
            self._main_panel.input.setFocus()
            return
        self._add_todo_text(text)
        self._main_panel.input.clear()
        self._main_panel.input.setFocus()

    def _add_todo_text(self, text: str):
        text = text.strip()[:MAX_TODO_LENGTH]
        if not text:
            return
        todo = {
            "id": uuid.uuid4().hex[:14],
            "title": text,
            "done": False,
            "created_at": _now_iso(),
            "completed_at": None,
            "updated_at": _now_iso(),
        }
        self.cfg.todos.insert(0, todo)
        self.cfg.save_todos()
        self._animate_next_row = True
        self._sync_row_order()
        self._animate_next_row = False
        self._main_panel.scroll.verticalScrollBar().setValue(0)
        self._show_toast("已添加待办")

    def _sorted_todos(self):
        pending = [t for t in self.cfg.todos if not t.get("done")]
        completed = [t for t in self.cfg.todos if t.get("done")]
        pending.sort(key=lambda t: t.get("created_at", ""), reverse=True)
        completed.sort(
            key=lambda t: t.get("completed_at", "") or t.get("created_at", ""),
            reverse=True,
        )
        return pending + completed

    def _create_row(self, todo: dict) -> TodoRow:
        row = TodoRow(todo, lambda: self.cfg.colors)
        row.toggled.connect(self._on_row_toggled)
        row.edit_requested.connect(self._on_row_edited)
        row.delete_requested.connect(self._on_row_deleted)
        if self._animate_next_row:
            self._animate_next_row = False
            effect = QGraphicsOpacityEffect(row)
            effect.setOpacity(0.0)
            row.setGraphicsEffect(effect)
            anim = QPropertyAnimation(effect, b"opacity", row)
            anim.setDuration(240)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)

            def _cleanup(r=row, e=effect):
                try:
                    if r.graphicsEffect() is e:
                        r.setGraphicsEffect(None)
                except RuntimeError:
                    pass

            anim.finished.connect(_cleanup)
            row._reveal_anim = anim
            anim.start()
        return row

    def _refresh_todos(self):
        """主题切换/初始化：复用现有行，只刷新排序与外观。"""
        self._sync_row_order()

    def _sync_row_order(self):
        """按当前排序结果增量维护行控件：只新增/删除/移动必要的行，不重建已有行。"""
        layout = self._main_panel.list_layout
        ordered = self._sorted_todos()
        wanted = [str(t.get("id", "")) for t in ordered]
        wanted_set = set(wanted)

        # 移除已不存在的待办对应的行
        for tid in [k for k in self._rows if k not in wanted_set]:
            row = self._rows.pop(tid)
            layout.removeWidget(row)
            row.hide()
            row.setParent(None)
            row.deleteLater()

        # 新增缺少的行
        for todo in ordered:
            tid = str(todo.get("id", ""))
            if tid not in self._rows:
                self._rows[tid] = self._create_row(todo)

        # 移动行到目标位置（insertWidget 仅移动现有控件，不销毁重建）
        for index, tid in enumerate(wanted):
            row = self._rows[tid]
            item = layout.itemAt(index)
            if item is None or item.widget() is not row:
                layout.removeWidget(row)
                layout.insertWidget(index, row)
                row.show()
            row.update_appearance()

        # 末尾保留一个 stretch，把行压到顶部
        last = layout.itemAt(layout.count() - 1) if layout.count() else None
        if last is None or last.widget() is not None:
            layout.addStretch(1)
        self._refresh_summary()

    def _on_row_toggled(self, todo_id: str, done: bool):
        # 合并同一轮事件循环内的连续点击，避免重复整表刷新与写盘
        self._pending_toggles[todo_id] = bool(done)
        self._toggle_flush_timer.start()

    def _flush_pending_toggles(self):
        if not self._pending_toggles:
            return
        pending, self._pending_toggles = self._pending_toggles, {}
        changed = False
        for todo in self.cfg.todos:
            tid = todo.get("id")
            if tid in pending:
                done = pending[tid]
                if bool(todo.get("done")) != done:
                    todo["done"] = done
                    todo["completed_at"] = _now_iso() if done else None
                    todo["updated_at"] = _now_iso()
                    changed = True
        if changed:
            self.cfg.save_todos()
            self._sync_row_order()

    def _on_row_edited(self, todo_id: str, title: str):
        for todo in self.cfg.todos:
            if todo.get("id") == todo_id:
                todo["title"] = title
                todo["updated_at"] = _now_iso()
                break
        self.cfg.save_todos()

    def _on_row_deleted(self, todo_id: str):
        if todo_id in self._pending_deletes:
            return
        self._pending_deletes.add(todo_id)
        QTimer.singleShot(0, lambda tid=todo_id: self._apply_delete(tid))

    def _apply_delete(self, todo_id: str):
        self._pending_deletes.discard(todo_id)
        self._pending_toggles.pop(todo_id, None)
        before = len(self.cfg.todos)
        self.cfg.todos = [t for t in self.cfg.todos if t.get("id") != todo_id]
        if len(self.cfg.todos) == before:
            return
        self.cfg.save_todos()
        self._sync_row_order()

    def mark_all_done(self):
        if not self.cfg.todos:
            self._show_toast("暂无待办事项")
            return
        changed = 0
        for todo in self.cfg.todos:
            if not todo.get("done"):
                todo["done"] = True
                todo["completed_at"] = _now_iso()
                todo["updated_at"] = _now_iso()
                changed += 1
        if changed:
            self.cfg.save_todos()
            self._sync_row_order()
            self._show_toast(f"已全部完成 · {changed} 项")
        else:
            self._show_toast("所有待办都已完成")

    def clear_completed(self):
        done_count = sum(1 for t in self.cfg.todos if t.get("done"))
        if not done_count:
            self._show_toast("没有已完成的事项")
            return
        self.cfg.todos = [t for t in self.cfg.todos if not t.get("done")]
        self._pending_toggles = {
            k: v for k, v in self._pending_toggles.items() if not v
        }
        self.cfg.save_todos()
        self._sync_row_order()
        self._show_toast(f"已清除 {done_count} 项已完成")

    def _refresh_summary(self):
        total = len(self.cfg.todos)
        done = sum(1 for t in self.cfg.todos if t.get("done"))
        self._top_bar.update_count(total - done)
        self._main_panel.list_container.set_empty(total == 0)

    # -------------------------------------------------------------- 控件同步
    def _sync_controls(self):
        self._refresh_summary()
        self._update_resize_cursor()
        self._sync_tray()
        self._settings.sync_from_cfg()

    # -------------------------------------------------------------- 托盘
    def has_tray(self) -> bool:
        return self._tray_available

    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self._tray_available = False
            return
        self._tray_available = True
        self._tray = QSystemTrayIcon(_make_icon(self.cfg.colors), self)
        self._tray.setToolTip(APP_DISPLAY_NAME)
        self._tray_menu = QMenu()

        self._tray_show_action = QAction("显示主窗口", self._tray_menu)
        self._tray_show_action.triggered.connect(self.show_main_window)
        self._tray_menu.addAction(self._tray_show_action)

        self._tray_add_action = QAction("新建待办", self._tray_menu)
        self._tray_add_action.triggered.connect(self._focus_new_todo)
        self._tray_menu.addAction(self._tray_add_action)

        self._tray_menu.addSeparator()

        self._tray_topmost_action = QAction("窗口置顶", self._tray_menu)
        self._tray_topmost_action.setCheckable(True)
        self._tray_topmost_action.triggered.connect(self.set_topmost)
        self._tray_menu.addAction(self._tray_topmost_action)

        self._tray_autostart_action = QAction("开机自启", self._tray_menu)
        self._tray_autostart_action.setCheckable(True)
        self._tray_autostart_action.triggered.connect(self.set_autostart)
        self._tray_menu.addAction(self._tray_autostart_action)

        self._tray_github_action = QAction("GitHub 项目仓库", self._tray_menu)
        self._tray_github_action.triggered.connect(self._open_github)
        self._tray_menu.addAction(self._tray_github_action)

        self._tray_menu.addSeparator()
        self._tray_quit_action = QAction("退出", self._tray_menu)
        self._tray_quit_action.triggered.connect(self._quit_app)
        self._tray_menu.addAction(self._tray_quit_action)

        self._tray.setContextMenu(self._tray_menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()

    def _on_tray_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            self.show_main_window()

    def _sync_tray(self):
        if self._tray is None:
            return
        signature = (
            self.cfg.settings.get("theme"),
            self.cfg.settings.get("ui_style", DEFAULT_UI_STYLE),
            self.cfg.color_scheme(),
            json.dumps(
                self.cfg.settings.get("custom_colors", {}),
                sort_keys=True,
                ensure_ascii=False,
            ),
        )
        if self._tray_theme != signature:
            self._tray.setIcon(_make_icon(self.cfg.colors))
            self._tray_theme = signature
        self._tray_topmost_action.blockSignals(True)
        self._tray_topmost_action.setChecked(bool(self.cfg.settings.get("topmost")))
        self._tray_topmost_action.blockSignals(False)
        self._tray_autostart_action.blockSignals(True)
        self._tray_autostart_action.setChecked(bool(self.cfg.settings.get("autostart")))
        self._tray_autostart_action.blockSignals(False)

    def show_main_window(self):
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()
        self.setWindowOpacity(int(self.cfg.settings.get("opacity")) / 100.0)

    def _focus_new_todo(self):
        self.reveal_add_input()

    def _toggle_visible_from_hotkey(self):
        if self.isVisible() and not self.isMinimized():
            self.hide_to_tray()
        else:
            self.show_main_window()

    def hide_to_tray(self):
        if self._tray_available:
            self._save_geometry()
            self.hide()
            if not self._tray_notice_shown:
                self._tray.showMessage(
                    APP_DISPLAY_NAME,
                    "应用仍在系统托盘运行。\n双击托盘图标可重新打开窗口。",
                    QSystemTrayIcon.MessageIcon.Information,
                    2200,
                )
                self._tray_notice_shown = True
            return True
        return False

    def minimize_or_tray(self):
        if not self.hide_to_tray():
            self.showMinimized()

    def _quit_app(self):
        self._really_quit = True
        self._save_geometry()
        self._unregister_hotkeys()
        if self._tray is not None:
            self._tray.hide()
        QApplication.instance().quit()

    # -------------------------------------------------------------- 热键
    def _register_hotkeys(self):
        if not _is_native_windows():
            return
        hwnd = int(self.winId())
        self._unregister_hotkeys()
        register_hotkey(hwnd, HOTKEY_ID_SHOW, self.cfg.settings.get("show_hotkey"))
        register_hotkey(
            hwnd, HOTKEY_ID_NEW_TODO, self.cfg.settings.get("new_todo_hotkey")
        )

    def _unregister_hotkeys(self):
        if not _is_native_windows():
            return
        try:
            hwnd = int(self.winId())
            unregister_hotkey(hwnd, HOTKEY_ID_SHOW)
            unregister_hotkey(hwnd, HOTKEY_ID_NEW_TODO)
        except Exception:
            pass

    # -------------------------------------------------------------- 窗口事件
    def _restore_geometry_if_needed(self):
        geometry = self.cfg.settings.get("geometry")
        if isinstance(geometry, list) and len(geometry) == 4:
            try:
                w = max(self.minimumWidth(), min(self.maximumWidth(), int(geometry[2])))
                h = max(
                    self.minimumHeight(), min(self.maximumHeight(), int(geometry[3]))
                )
                self.setGeometry(int(geometry[0]), int(geometry[1]), w, h)
            except (TypeError, ValueError):
                pass
        self._ensure_window_visible()

    def _ensure_window_visible(self):
        frame = self.frameGeometry()
        for screen in QGuiApplication.screens():
            avail = screen.availableGeometry()
            intersection = frame.intersected(avail)
            if intersection.width() >= 120 and intersection.height() >= 80:
                return
        screen = QGuiApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            x = avail.x() + max(0, (avail.width() - self.width()) // 2)
            y = avail.y() + max(0, (avail.height() - self.height()) // 2)
            self.move(x, y)

    def _save_geometry(self):
        if self._settings_save_timer.isActive():
            self._settings_save_timer.stop()
        self.cfg.settings["geometry"] = [
            self.x(),
            self.y(),
            self.width(),
            self.height(),
        ]
        self.cfg.save_settings()

    def _build_panel_region(self):
        """返回所有可见圆角面板的并集 HRGN（物理像素）。"""
        dpr = self.devicePixelRatioF()
        radius = float(self.cfg.settings.get("corner_radius", DEFAULT_CORNER_RADIUS))
        candidates = []
        if self._top_bar.isVisible():
            candidates.append((self._top_bar, min(radius, 18.0)))
        current = self._stack.currentWidget()
        candidates.append((current, radius))
        rects = []
        for panel, r in candidates:
            if not panel.isVisible():
                continue
            pos = panel.mapTo(self, QPoint(0, 0))
            w = round(panel.width() * dpr)
            h = round(panel.height() * dpr)
            if w <= 0 or h <= 0:
                continue
            rects.append(
                (round(pos.x() * dpr), round(pos.y() * dpr), w, h, round(r * dpr))
            )
        return _make_rounded_region(rects)

    def _apply_win_effects(self):
        if not (_is_native_windows() and self.isVisible()):
            return
        try:
            region = self._build_panel_region()
            if not region:
                return
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            # 1) 窗口形状裁剪为各圆角面板的并集：圆角外与中间空隙完全透明，点击可穿透
            user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
            user32.SetWindowRgn.restype = ctypes.c_int
            if not user32.SetWindowRgn(wintypes.HWND(hwnd), region, 1):
                _gdi32().DeleteObject(region)
                return
            # 2) 仅在面板区域做磨砂模糊（region 已被系统接管，此处仅引用）
            WindowsEffects.apply_region_blur(hwnd, region)
        except Exception:
            logger.debug("应用窗口特效失败", exc_info=True)

    def showEvent(self, event):
        super().showEvent(event)
        self._effects_timer.start(0)

    def closeEvent(self, event: QCloseEvent):
        if self._really_quit:
            self._save_geometry()
            event.accept()
            return
        if self.cfg.settings.get("close_to_tray") and self.hide_to_tray():
            event.ignore()
            return
        self._save_geometry()
        self._unregister_hotkeys()
        event.accept()
        QApplication.instance().quit()

    def moveEvent(self, event):
        super().moveEvent(event)
        self._geometry_save_timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._geometry_save_timer.start()
        if self._toast is not None and self._toast.isVisible():
            self._toast._layout_in_window()
            self._toast.raise_()
        if self.isVisible():
            self._effects_timer.start()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            self._main_panel.input.clear()
            self._main_panel.input.clearFocus()
            event.accept()
            return
        super().keyPressEvent(event)

    def nativeEvent(self, event_type, message):
        if _is_native_windows():
            try:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY:
                    hotkey_id = int(msg.wParam)
                    if hotkey_id == HOTKEY_ID_SHOW:
                        self._toggle_visible_from_hotkey()
                        return True, 0
                    if hotkey_id == HOTKEY_ID_NEW_TODO:
                        self._focus_new_todo()
                        return True, 0
            except Exception:
                logger.debug("处理 nativeEvent 失败", exc_info=True)
        return super().nativeEvent(event_type, message)


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------


def main() -> int:
    _set_windows_app_id()
    if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"):
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )

    raw_argv = list(sys.argv)
    force_show = "--show" in raw_argv
    start_hidden = ("--hidden" in raw_argv or "--tray" in raw_argv) and not force_show
    argv = [a for a in raw_argv if a not in ("--hidden", "--tray", "--show")]

    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_DISPLAY_NAME)
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)

    # 单实例检测：已有实例在运行时，把本次启动意图转发过去并退出本实例
    if _notify_existing_instance(raw_argv):
        return 0

    guard = SingleInstanceServer()
    if not guard.listen():
        # 竞态下另一实例抢先监听：再通知一次并退出
        _notify_existing_instance(raw_argv)
        return 0

    cfg = Config()
    if cfg.settings.get("start_in_tray") and not force_show:
        start_hidden = True

    window = MainWindow(cfg)
    guard.setParent(window)
    guard.show_requested.connect(window.show_main_window)
    window._sync_tray()
    if _is_native_windows():
        window._register_hotkeys()

    if start_hidden and not window._tray_available:
        start_hidden = False

    if not start_hidden:
        window.show()
    else:
        pass

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
