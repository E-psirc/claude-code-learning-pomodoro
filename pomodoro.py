#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
桌面番茄钟 - Pomodoro Timer
暗色主题 + 圆形进度环，参考 modern pomodoro 设计。
支持 25 分钟工作 + 5 分钟休息的经典番茄工作法。
"""

import tkinter as tk
from tkinter import messagebox
import time
import threading
import math
import os
import sys
import json

# ===================== 常量 =====================
APP_NAME = "番茄钟"
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".pomodoro-timer")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

DEFAULT_WORK_MINUTES = 25
DEFAULT_BREAK_MINUTES = 5
DEFAULT_LONG_BREAK_MINUTES = 15
DEFAULT_SESSIONS_BEFORE_LONG = 4

# ---- 配色方案（暗色主题）----
C = {
    "bg":             "#181722",   # 主背景 - 暖调深炭
    "surface":        "#24233A",   # 卡片/面板背景
    "ring_track":     "#2C2B44",   # 进度环底色（轨道）
    "ring_work":      "#E8785A",   # 工作时间 - 暖珊瑚橙
    "ring_break":     "#5AB8A0",   # 休息时间 - 薄荷绿
    "ring_long_break":"#5A9EE8",   # 长休息 - 柔和蓝
    "text_primary":   "#EBEAF0",   # 主文字
    "text_secondary": "#928FA5",   # 副文字
    "text_muted":     "#5A5870",   # 弱化文字
    "btn_start_bg":   "#E8785A",   # 开始按钮背景
    "btn_start_fg":   "#FFFFFF",   # 开始按钮文字
    "btn_text":       "#B0ADC0",   # 文字按钮颜色
    "dot_active":     "#E8785A",   # 已完成番茄圆点
    "dot_inactive":   "#34324A",   # 未完成番茄圆点
    "dot_current":    "#5A5870",   # 当前进行中的圆点
    "divider":        "#2C2B44",   # 分割线
}


# ===================== 配置管理 =====================
def load_config():
    defaults = {
        "work_minutes": DEFAULT_WORK_MINUTES,
        "break_minutes": DEFAULT_BREAK_MINUTES,
        "long_break_minutes": DEFAULT_LONG_BREAK_MINUTES,
        "sessions_before_long": DEFAULT_SESSIONS_BEFORE_LONG,
        "always_on_top": True,
    }
    try:
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            defaults.update(saved)
    except Exception:
        pass
    return defaults


def save_config(config):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
    except Exception:
        pass


# ===================== 音效 =====================
def play_beep():
    """跨平台播放提示音"""
    try:
        if sys.platform == "win32":
            import winsound
            for _ in range(3):
                winsound.Beep(1000, 200)
                time.sleep(0.1)
        else:
            print("\a", end="", flush=True)
    except Exception:
        print("\a", end="", flush=True)


# ===================== 圆形进度环 =====================
class CircularProgressRing:
    """在 Canvas 上绘制圆形进度环，带发光末端圆点"""

    def __init__(self, canvas, cx, cy, radius, width):
        self.canvas = canvas
        self.cx = cx
        self.cy = cy
        self.radius = radius
        self.width = width
        self._track_id = None
        self._progress_id = None
        self._dot_id = None

        self._draw_track()

    def _draw_track(self):
        """绘制底色圆环"""
        r = self.radius
        w = self.width
        x1, y1 = self.cx - r, self.cy - r
        x2, y2 = self.cx + r, self.cy + r
        self._track_id = self.canvas.create_arc(
            x1, y1, x2, y2,
            outline=C["ring_track"],
            width=w,
            style="arc",
            start=90,
            extent=359.999,  # 接近整圆（360° 在 tkinter 中等于 0°）
        )

    def set_progress(self, fraction, color):
        """
        更新进度弧
        fraction: 0.0 ~ 1.0, 1.0 表示满（顺时针从 12 点方向开始）
        """
        # 删除旧弧和圆点
        if self._progress_id is not None:
            self.canvas.delete(self._progress_id)
        if self._dot_id is not None:
            self.canvas.delete(self._dot_id)

        if fraction <= 0:
            self._progress_id = None
            self._dot_id = None
            return

        r = self.radius
        w = self.width
        x1, y1 = self.cx - r, self.cy - r
        x2, y2 = self.cx + r, self.cy + r

        # tkinter arc: start=90 即 12 点方向, extent 逆时针为负
        # fraction=1.0 → extent = -359.999 (几乎整圆)
        extent = -fraction * 359.999

        self._progress_id = self.canvas.create_arc(
            x1, y1, x2, y2,
            outline=color,
            width=w,
            style="arc",
            start=90,
            extent=extent,
        )

        # 确保进度弧在底色之上
        self.canvas.tag_lower(self._track_id, self._progress_id)

        # ---- 末端发光圆点 ----
        if fraction > 0.005:
            angle_deg = 90 - fraction * 360  # 从12点顺时针
            angle_rad = math.radians(angle_deg)
            dx = r * math.cos(angle_rad)
            dy = -r * math.sin(angle_rad)
            dot_r = w * 0.85  # 发光圆点略大于环宽
            self._dot_id = self.canvas.create_oval(
                self.cx + dx - dot_r, self.cy + dy - dot_r,
                self.cx + dx + dot_r, self.cy + dy + dot_r,
                fill=color, outline="",
            )


# ===================== 主应用 =====================
class PomodoroTimer:
    def __init__(self, root):
        self.root = root
        self.config = load_config()

        # 状态
        self.is_work = True
        self.is_running = False
        self.remaining_seconds = self.config["work_minutes"] * 60
        self.total_seconds = self.remaining_seconds
        self.completed_sessions = 0

        # 窗口
        self.root.title(APP_NAME)
        self.root.configure(bg=C["bg"])
        self.root.resizable(False, False)
        self.root.geometry("340x600")

        if self.config.get("always_on_top", True):
            self.root.attributes("-topmost", True)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self._ring = None
        self._build_ui()
        self._draw_ring()
        self._update_display()

        # 每秒更新
        self._ticker()

    # ---------- UI 构建 ----------
    def _build_ui(self):
        pad_x = 24

        # ---- 顶部标题 ----
        self.title_label = tk.Label(
            self.root,
            text="POMODORO",
            font=("Segoe UI", 12, "bold"),
            fg=C["text_muted"],
            bg=C["bg"],
        )
        self.title_label.pack(pady=(32, 14))

        # ---- Canvas 区域（圆形计时器） ----
        canvas_size = 280
        self.canvas = tk.Canvas(
            self.root,
            width=canvas_size,
            height=canvas_size,
            bg=C["bg"],
            highlightthickness=0,
        )
        self.canvas.pack()

        # 计时器文字（在 Canvas 中央）
        cx, cy = canvas_size // 2, canvas_size // 2
        self.timer_text = self.canvas.create_text(
            cx, cy - 6,
            text="25:00",
            font=("Segoe UI", 46, "bold"),
            fill=C["text_primary"],
            anchor="center",
        )
        self.status_text = self.canvas.create_text(
            cx, cy + 36,
            text="Focus Time",
            font=("Segoe UI", 11),
            fill=C["text_secondary"],
            anchor="center",
        )

        # ---- 分割线 ----
        divider = tk.Frame(self.root, bg=C["divider"], height=1)
        divider.pack(fill=tk.X, padx=pad_x, pady=(22, 18))

        # ---- 信息区 ----
        info_frame = tk.Frame(self.root, bg=C["bg"])
        info_frame.pack(fill=tk.X, padx=pad_x)

        self.phase_label = tk.Label(
            info_frame,
            text="Focus Time  ·  25:00",
            font=("Segoe UI", 14, "bold"),
            fg=C["text_primary"],
            bg=C["bg"],
        )
        self.phase_label.pack(anchor="w")

        self.round_label = tk.Label(
            info_frame,
            text="Round 1 / 4",
            font=("Segoe UI", 10),
            fg=C["text_muted"],
            bg=C["bg"],
        )
        self.round_label.pack(anchor="w", pady=(4, 0))

        # ---- 番茄圆点 ----
        self.dots_frame = tk.Frame(self.root, bg=C["bg"])
        self.dots_frame.pack(pady=(18, 20))

        self.dot_canvases = []
        self._build_dots()

        # ---- 控制按钮 ----
        ctrl_frame = tk.Frame(self.root, bg=C["bg"])
        ctrl_frame.pack(fill=tk.X, padx=pad_x, pady=(8, 12))

        # 跳过按钮（左侧）
        self.skip_btn = tk.Label(
            ctrl_frame,
            text="Skip",
            font=("Segoe UI", 10),
            fg=C["btn_text"],
            bg=C["bg"],
            cursor="hand2",
        )
        self.skip_btn.pack(side=tk.LEFT)
        self.skip_btn.bind("<Button-1>", lambda e: self.skip_session())
        self.skip_btn.bind("<Enter>", lambda e: self.skip_btn.config(fg=C["text_primary"]))
        self.skip_btn.bind("<Leave>", lambda e: self.skip_btn.config(fg=C["btn_text"]))

        # 开始/暂停 圆形按钮（居中）
        btn_size = 60
        self.control_btn_canvas = tk.Canvas(
            ctrl_frame,
            width=btn_size, height=btn_size,
            bg=C["bg"],
            highlightthickness=0,
            cursor="hand2",
        )
        self.control_btn_canvas.pack(side=tk.LEFT, expand=True)
        self.control_btn_canvas.bind("<Button-1>", lambda e: self.toggle_timer())

        # 重置按钮（右侧）
        self.reset_btn = tk.Label(
            ctrl_frame,
            text="Reset",
            font=("Segoe UI", 10),
            fg=C["btn_text"],
            bg=C["bg"],
            cursor="hand2",
        )
        self.reset_btn.pack(side=tk.RIGHT)
        self.reset_btn.bind("<Button-1>", lambda e: self.reset_timer())
        self.reset_btn.bind("<Enter>", lambda e: self.reset_btn.config(fg=C["text_primary"]))
        self.reset_btn.bind("<Leave>", lambda e: self.reset_btn.config(fg=C["btn_text"]))

        # ---- 底部设置区 ----
        bottom_frame = tk.Frame(self.root, bg=C["bg"])
        bottom_frame.pack(fill=tk.X, padx=pad_x, pady=(0, 16), side=tk.BOTTOM)

        self.always_on_top_var = tk.BooleanVar(
            value=self.config.get("always_on_top", True)
        )

        settings_btn = tk.Label(
            bottom_frame,
            text="Settings",
            font=("Segoe UI", 9),
            fg=C["text_muted"],
            bg=C["bg"],
            cursor="hand2",
        )
        settings_btn.pack(side=tk.LEFT)
        settings_btn.bind("<Button-1>", lambda e: self.open_settings())

        self.top_indicator = tk.Label(
            bottom_frame,
            text="📌" if self.config.get("always_on_top", True) else "",
            font=("Segoe UI", 9),
            fg=C["text_muted"],
            bg=C["bg"],
            cursor="hand2",
        )
        self.top_indicator.pack(side=tk.RIGHT)
        self.top_indicator.bind("<Button-1>", lambda e: self._toggle_always_on_top())

    # ---------- 圆形进度环 ----------
    def _draw_ring(self):
        """创建/重建圆形进度环"""
        if self._ring is not None:
            for item in self._ring:
                self.canvas.delete(item)

        canvas_size = 280
        cx, cy = canvas_size // 2, canvas_size // 2

        # 进度环
        self._ring = CircularProgressRing(
            self.canvas,
            cx=cx, cy=cy,
            radius=106,
            width=5,
        )

    def _active_color(self):
        """当前阶段对应的颜色"""
        if self.is_work:
            return C["ring_work"]
        elif self._is_long_break():
            return C["ring_long_break"]
        else:
            return C["ring_break"]

    # ---------- 逻辑 ----------
    def _ticker(self):
        """每秒更新"""
        if self.is_running and self.remaining_seconds > 0:
            self.remaining_seconds -= 1
            self._update_display()
            if self.remaining_seconds == 0:
                self._on_timer_finish()

        self.root.after(1000, self._ticker)

    def _update_display(self):
        """更新全部 UI"""
        mins, secs = divmod(self.remaining_seconds, 60)

        # 计时器文字
        self.canvas.itemconfig(self.timer_text, text=f"{mins:02d}:{secs:02d}")

        # 进度环
        progress = (
            self.remaining_seconds / self.total_seconds
            if self.total_seconds > 0 else 0
        )
        if self._ring:
            self._ring.set_progress(progress, self._active_color())

        # 状态文字（环内下方）
        if not self.is_running and self.remaining_seconds == self.total_seconds:
            status = "Ready"
        elif self.is_running:
            status = "Focusing…" if self.is_work else "On Break…"
        else:
            status = "Paused"

        self.canvas.itemconfig(self.status_text, text=status)

        # 阶段标签
        if self.is_work:
            phase_name = "Focus Time"
        elif self._is_long_break():
            phase_name = "Long Break"
        else:
            phase_name = "Short Break"

        total_mins = self.total_seconds // 60
        self.phase_label.config(text=f"{phase_name}  ·  {total_mins}:00")

        # 轮次
        sessions_before = self.config["sessions_before_long"]
        self.round_label.config(
            text=f"Round {(self.completed_sessions % sessions_before) + 1} / {sessions_before}"
        )

        # 控制按钮（圆形）
        self._draw_control_button()

        # 番茄圆点
        self._draw_dots()

        # 窗口标题
        status_icon = "⏳" if self.is_running else "▶"
        self.root.title(f"{APP_NAME} - {mins:02d}:{secs:02d} {status_icon}")

    def _build_dots(self):
        """构建圆点 Canvas"""
        for dot in self.dot_canvases:
            dot.destroy()
        self.dot_canvases = []
        max_dots = self.config["sessions_before_long"]
        for i in range(max_dots):
            dot = tk.Canvas(
                self.dots_frame,
                width=16, height=16,
                bg=C["bg"],
                highlightthickness=0,
            )
            dot.pack(side=tk.LEFT, padx=4)
            self.dot_canvases.append(dot)

    def _draw_control_button(self):
        """绘制圆形开始/暂停按钮"""
        cv = self.control_btn_canvas
        cv.delete("all")
        size = 60
        cx = cy = size // 2
        radius = 23

        color = self._active_color()

        if self.is_running:
            # 暂停图标：圆形底色
            cv.create_oval(
                cx - radius, cy - radius,
                cx + radius, cy + radius,
                fill=color, outline="",
            )
            # 双竖线
            bar_w = 5
            bar_h = 14
            gap = 4
            cv.create_rectangle(
                cx - gap - bar_w, cy - bar_h // 2,
                cx - gap, cy + bar_h // 2,
                fill="white", outline="",
            )
            cv.create_rectangle(
                cx + gap, cy - bar_h // 2,
                cx + gap + bar_w, cy + bar_h // 2,
                fill="white", outline="",
            )
        else:
            # 播放图标：三角形
            cv.create_oval(
                cx - radius, cy - radius,
                cx + radius, cy + radius,
                fill=color, outline="",
            )
            # 三角形（略右移以视觉居中）
            tri_size = 13
            offset = 1  # 视觉补偿
            pts = [
                cx - tri_size // 3 + offset, cy - tri_size // 2,
                cx - tri_size // 3 + offset, cy + tri_size // 2,
                cx + tri_size * 2 // 3 + offset, cy,
            ]
            cv.create_polygon(pts, fill="white", outline="")

    def _draw_dots(self):
        """绘制完成的番茄圆点"""
        total = self.config["sessions_before_long"]
        # 调整圆点数量
        while len(self.dot_canvases) < total:
            # 动态增加不够的情况（实际上在 __init__ 已创建够）
            pass

        completed = self.completed_sessions % total

        for i, dot_cv in enumerate(self.dot_canvases):
            if i >= total:
                dot_cv.pack_forget()
                continue
            dot_cv.pack(side=tk.LEFT, padx=4)
            dot_cv.delete("all")
            r = 6
            cx = cy = 8
            if i < completed:
                fill = C["dot_active"]
            elif i == completed and self.is_work:
                fill = C["dot_active"]  # 当前轮
            else:
                fill = C["dot_inactive"]
            dot_cv.create_oval(
                cx - r, cy - r, cx + r, cy + r,
                fill=fill, outline="",
            )

    def toggle_timer(self):
        """开始/暂停"""
        self.is_running = not self.is_running
        self._update_display()

    def reset_timer(self):
        """重置当前阶段"""
        self.is_running = False
        if self.is_work:
            self.remaining_seconds = self.config["work_minutes"] * 60
        elif self._is_long_break():
            self.remaining_seconds = self.config["long_break_minutes"] * 60
        else:
            self.remaining_seconds = self.config["break_minutes"] * 60
        self.total_seconds = self.remaining_seconds
        self._update_display()

    def _is_long_break(self):
        return (
            not self.is_work
            and self.completed_sessions > 0
            and self.completed_sessions % self.config["sessions_before_long"] == 0
        )

    def skip_session(self):
        """跳过当前阶段"""
        if self.is_running:
            self.is_running = False
        self._switch_phase()

    def _on_timer_finish(self):
        """计时结束"""
        self.is_running = False
        play_beep()

        threading.Thread(target=play_beep, daemon=True).start()

        if self.is_work:
            self.completed_sessions += 1
            msg = f"A pomodoro is done!\n{self.completed_sessions} completed.\nTake a break~"
        else:
            msg = "Break is over!\nStart a new pomodoro~"

        self.root.after(100, lambda: self._show_completion(msg))
        self._switch_phase()

    def _show_completion(self, msg):
        """弹出完成提示"""
        self.root.lift()
        self.root.focus_force()
        messagebox.showinfo("Pomodoro", msg)
        self.root.focus_force()

    def _switch_phase(self):
        """切换工作/休息"""
        self.is_work = not self.is_work

        if self.is_work:
            self.remaining_seconds = self.config["work_minutes"] * 60
        elif self._is_long_break():
            self.remaining_seconds = self.config["long_break_minutes"] * 60
        else:
            self.remaining_seconds = self.config["break_minutes"] * 60

        self.total_seconds = self.remaining_seconds
        self._update_display()

    def _toggle_always_on_top(self):
        """切换置顶"""
        on_top = not self.config.get("always_on_top", True)
        self.root.attributes("-topmost", on_top)
        self.config["always_on_top"] = on_top
        self.always_on_top_var.set(on_top)
        self.top_indicator.config(text="📌" if on_top else "")
        save_config(self.config)

    def open_settings(self):
        """打开设置"""
        was_running = self.is_running
        self.is_running = False

        settings = SettingsWindow(self.root, self.config)
        self.root.wait_window(settings.window)

        self.config.update(settings.get_config())
        save_config(self.config)

        # 应用新配置
        if self.is_work:
            self.remaining_seconds = self.config["work_minutes"] * 60
        elif self._is_long_break():
            self.remaining_seconds = self.config["long_break_minutes"] * 60
        else:
            self.remaining_seconds = self.config["break_minutes"] * 60
        self.total_seconds = self.remaining_seconds

        # 重建圆点
        self._rebuild_dots()
        self._update_display()

        if was_running:
            self.is_running = True

    def _rebuild_dots(self):
        """重建番茄圆点（设置变更后）"""
        self._build_dots()
        self._draw_dots()

    def on_close(self):
        """关闭窗口"""
        save_config(self.config)
        self.root.destroy()


# ===================== 设置窗口 =====================
class SettingsWindow:
    def __init__(self, parent, config):
        self.config = dict(config)
        self.result = dict(config)

        self.window = tk.Toplevel(parent)
        self.window.title("Settings")
        self.window.configure(bg=C["surface"])
        self.window.resizable(False, False)
        self.window.geometry("320x380")
        self.window.transient(parent)
        self.window.grab_set()

        # 居中
        self.window.update_idletasks()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        ww, wh = 320, 380
        x = px + (pw - ww) // 2
        y = py + (ph - wh) // 2
        self.window.geometry(f"{ww}x{wh}+{x}+{y}")

        self._build()

    def _build(self):
        frame = tk.Frame(self.window, bg=C["surface"], padx=24, pady=24)
        frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            frame,
            text="Settings",
            font=("Segoe UI", 16, "bold"),
            fg=C["text_primary"],
            bg=C["surface"],
        ).pack(anchor=tk.W, pady=(0, 18))

        self.work_var = tk.IntVar(value=self.config["work_minutes"])
        self.break_var = tk.IntVar(value=self.config["break_minutes"])
        self.long_var = tk.IntVar(value=self.config["long_break_minutes"])
        self.sessions_var = tk.IntVar(value=self.config["sessions_before_long"])

        self._add_spinner(frame, "Focus Time (min)", self.work_var, 1, 120)
        self._add_spinner(frame, "Short Break (min)", self.break_var, 1, 60)
        self._add_spinner(frame, "Long Break (min)", self.long_var, 1, 60)
        self._add_spinner(frame, "Long Break Interval", self.sessions_var, 1, 20)

        # 分割线
        tk.Frame(frame, bg=C["divider"], height=1).pack(fill=tk.X, pady=(16, 12))

        # 说明
        tk.Label(
            frame,
            text="Long break triggers after completing\nthe specified number of pomodoros.",
            font=("Segoe UI", 8),
            fg=C["text_muted"],
            bg=C["surface"],
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 18))

        # 按钮
        btn_row = tk.Frame(frame, bg=C["surface"])
        btn_row.pack(fill=tk.X)

        cancel = tk.Label(
            btn_row,
            text="Cancel",
            font=("Segoe UI", 10),
            fg=C["text_muted"],
            bg=C["surface"],
            cursor="hand2",
        )
        cancel.pack(side=tk.LEFT)
        cancel.bind("<Button-1>", lambda e: self.window.destroy())

        save_lbl = tk.Label(
            btn_row,
            text="Save",
            font=("Segoe UI", 10, "bold"),
            fg=C["ring_work"],
            bg=C["surface"],
            cursor="hand2",
        )
        save_lbl.pack(side=tk.RIGHT)
        save_lbl.bind("<Button-1>", lambda e: self._save())

    def _add_spinner(self, parent, label, var, lo, hi):
        row = tk.Frame(parent, bg=C["surface"])
        row.pack(fill=tk.X, pady=5)

        tk.Label(
            row, text=label,
            font=("Segoe UI", 10),
            fg=C["text_primary"],
            bg=C["surface"],
        ).pack(side=tk.LEFT)

        ctrl = tk.Frame(row, bg=C["surface"])
        ctrl.pack(side=tk.RIGHT)

        btn_opts = {
            "font": ("Segoe UI", 12, "bold"),
            "fg": C["text_primary"],
            "bg": C["ring_track"],
            "activebackground": C["ring_track"],
            "relief": tk.FLAT,
            "cursor": "hand2",
            "borderwidth": 0,
            "width": 2,
        }

        tk.Button(ctrl, text="−", command=lambda: var.get() > lo and var.set(var.get() - 1), **btn_opts).pack(side=tk.LEFT)
        tk.Label(
            ctrl, textvariable=var,
            font=("Segoe UI", 13, "bold"),
            fg=C["text_primary"], bg=C["surface"],
            width=3,
        ).pack(side=tk.LEFT, padx=10)
        tk.Button(ctrl, text="+", command=lambda: var.get() < hi and var.set(var.get() + 1), **btn_opts).pack(side=tk.LEFT)

    def _save(self):
        self.result["work_minutes"] = self.work_var.get()
        self.result["break_minutes"] = self.break_var.get()
        self.result["long_break_minutes"] = self.long_var.get()
        self.result["sessions_before_long"] = self.sessions_var.get()
        self.window.destroy()

    def get_config(self):
        return self.result


# ===================== 入口 =====================
def main():
    root = tk.Tk()
    app = PomodoroTimer(root)

    # 居中
    root.update_idletasks()
    w, h = root.winfo_width(), root.winfo_height()
    x = (root.winfo_screenwidth() - w) // 2
    y = (root.winfo_screenheight() - h) // 2
    root.geometry(f"+{x}+{y}")

    root.mainloop()


if __name__ == "__main__":
    main()
