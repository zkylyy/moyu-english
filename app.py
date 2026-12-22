# -*- coding: utf-8 -*-
"""
ToastFish Plus — 摸鱼英语精致圆角版 (Windows 10/11 原生圆角卡片 + 迷你停靠胶囊)

核心交互升级：
1. 真正圆角深色通知卡片（无倒计时限制，鼠标移入查看，移出卡片范围后平滑淡出并收起为右下角迷你胶囊）
2. 移出后再次显示的 3 种丝滑方式：
   - 鼠标移到右下角迷你胶囊（🐟）上悬停/点击 -> 立刻重新展开刚才没看完的卡片（或下一条）
   - 随时按全局快捷键 Alt + S -> 秒弹/收起学习卡片
   - 卡片右上角支持「⏭ 换一条」连刷模式
3. 全局老板键 Alt + Q -> 连迷你胶囊一起彻底隐身并暂停推送
4. 短句跟读 + 雅思/四六级/托福词库 + 艾宾浩斯遗忘曲线 + AI 场景例句
"""

import ctypes
import ctypes.wintypes
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Dict, Optional

from ai_helper import generate_ai_example
from srs_engine import SRSEngine, WORDBOOKS
from tts_audio import speak_async

# 现代深邃午夜蓝-炭黑配色（Linear / Arc / Raycast 质感）
CHROMA = "#010203"  # 透明色键（实现 Win10 原生平滑圆角窗口）
BG_MAIN = "#0F1117"
BG_CARD = "#171A24"
BG_SUBCARD = "#1F2332"
BG_INPUT = "#252A3C"
BG_HOVER = "#30364D"
BORDER = "#2F354B"
BORDER_LIGHT = "#3E4663"

FG_PRIMARY = "#F8FAFC"
FG_SECONDARY = "#CBD5E1"
FG_MUTED = "#8B95B0"

ACCENT = "#60A5FA"
ACCENT_SOLID = "#3B82F6"
ACCENT_BG = "#172542"
GREEN = "#34D399"
GREEN_BG = "#122B23"
GREEN_HOVER = "#194034"
AMBER = "#FBBF24"
AMBER_BG = "#2E2312"
AMBER_HOVER = "#423319"
RED = "#F87171"
RED_BG = "#2F161C"
RED_HOVER = "#47212A"
PURPLE = "#C084FC"
PURPLE_BG = "#261B3D"
PURPLE_HOVER = "#372657"


def _enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _draw_rounded_rect(canvas: tk.Canvas, x1, y1, x2, y2, r=12, **kwargs):
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    points = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **kwargs)


class PillButton(tk.Canvas):
    """精致圆角胶囊按钮，带悬停微光过渡"""

    def __init__(
        self,
        parent,
        text: str,
        command: Callable,
        bg: str = BG_INPUT,
        hover_bg: str = BG_HOVER,
        fg: str = FG_PRIMARY,
        border: str = "",
        parent_bg: str = BG_CARD,
        font=("Microsoft YaHei UI", 8, "bold"),
        padx: int = 12,
        pady: int = 5,
        radius: int = 9,
        width: Optional[int] = None,
        height: Optional[int] = None,
    ):
        self._bg = bg
        self._hover_bg = hover_bg
        self._fg = fg
        self._border = border or bg
        self._radius = radius
        self._cmd = command
        self._text = text
        self._font = font

        # 估算文字尺寸
        tmp = tk.Label(parent, text=text, font=font)
        tw = tmp.winfo_reqwidth()
        th = tmp.winfo_reqheight()
        tmp.destroy()

        w = width or (tw + padx * 2)
        h = height or (th + pady * 2)
        super().__init__(parent, width=w, height=h, bg=parent_bg, highlightthickness=0, bd=0, cursor="hand2")
        self._btn_w = w
        self._btn_h = h

        self._rect = _draw_rounded_rect(self, 1, 1, w - 1, h - 1, r=radius, fill=bg, outline=self._border, width=1)
        self._txt = self.create_text(w / 2, h / 2, text=text, fill=fg, font=font)

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def _on_enter(self, _e):
        self.itemconfig(self._rect, fill=self._hover_bg)

    def _on_leave(self, _e):
        self.itemconfig(self._rect, fill=self._bg)

    def _on_click(self, _e):
        if self._cmd:
            self._cmd()

    def set_text(self, text: str):
        self._text = text
        self.itemconfig(self._txt, text=text)


class MiniDock:
    """
    右下角常驻迷你悬浮小胶囊：
    - 卡片收起后自动显示，平时半透明低调停靠在右下角
    - 鼠标悬停 220ms 或轻轻点击 -> 立刻展开当前学习卡片（再也不怕移出找不到！）
    """

    def __init__(self, app: "ToastFishPlusApp"):
        self.app = app
        self.hover_job = None
        self.visible = False
        self._drag_start = None
        self._dragging = False

        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", CHROMA)
        self.win.attributes("-alpha", 0.72)
        self.win.configure(bg=CHROMA)

        self.w, self.h = 74, 34
        self.canvas = tk.Canvas(self.win, width=self.w, height=self.h, bg=CHROMA, highlightthickness=0, cursor="hand2")
        self.canvas.pack()

        self.pill = _draw_rounded_rect(
            self.canvas, 1, 1, self.w - 1, self.h - 1, r=16, fill=BG_CARD, outline=BORDER_LIGHT, width=1
        )
        self.dot = self.canvas.create_oval(12, 13, 20, 21, fill=ACCENT, outline="")
        self.lbl = self.canvas.create_text(44, 17, text="Note", fill=FG_SECONDARY, font=("Segoe UI", 9, "bold"))

        self.canvas.bind("<Enter>", self._on_enter)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Button-3>", self._on_right_click)  # 右键直接呼出主控台

        self._place()
        self.win.withdraw()

    def _place(self):
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        x, y = self.app.get_anchor_pos(self.w, self.h, sw, sh)
        self.win.geometry(f"{self.w}x{self.h}+{x}+{y}")

    def show(self, has_pending: bool = False):
        if self.app.boss_hidden:
            return
        self.canvas.itemconfig(self.dot, fill=AMBER if has_pending else ACCENT)
        self._place()
        self.win.deiconify()
        self.win.attributes("-alpha", 0.72)
        self.visible = True

    def hide(self):
        self._cancel_hover()
        self.win.withdraw()
        self.visible = False

    def _cancel_hover(self):
        if self.hover_job:
            try:
                self.win.after_cancel(self.hover_job)
            except Exception:
                pass
            self.hover_job = None

    def _on_enter(self, _e):
        if self._dragging:
            return
        self.win.attributes("-alpha", 0.98)
        self.canvas.itemconfig(self.pill, fill=BG_SUBCARD, outline=ACCENT)
        self._cancel_hover()
        # 鼠标轻放上去 320ms 自动弹出卡片（留一点时间给直接按住拖动）
        self.hover_job = self.win.after(320, self._trigger_open)

    def _on_leave(self, _e):
        if self._dragging:
            return
        self._cancel_hover()
        self.win.attributes("-alpha", 0.72)
        self.canvas.itemconfig(self.pill, fill=BG_CARD, outline=BORDER_LIGHT)

    def _on_press(self, e):
        self._cancel_hover()
        self._drag_start = (e.x_root, e.y_root, self.win.winfo_x(), self.win.winfo_y())
        self._dragging = False

    def _on_motion(self, e):
        if not self._drag_start:
            return
        dx = e.x_root - self._drag_start[0]
        dy = e.y_root - self._drag_start[1]
        if abs(dx) > 4 or abs(dy) > 4:
            self._dragging = True
            self._cancel_hover()
            sw = self.win.winfo_screenwidth()
            sh = self.win.winfo_screenheight()
            nx = max(6, min(sw - self.w - 6, self._drag_start[2] + dx))
            ny = max(6, min(sh - self.h - 46, self._drag_start[3] + dy))
            self.win.geometry(f"{self.w}x{self.h}+{nx}+{ny}")

    def _on_release(self, _e):
        if self._dragging:
            self._dragging = False
            self._drag_start = None
            # 记住用户拖放的新锚点（以右下角对齐基准保存）
            self.app.save_anchor_pos(self.win.winfo_x() + self.w, self.win.winfo_y() + self.h)
            return
        self._drag_start = None
        self._trigger_open()

    def _on_right_click(self, _e):
        self._cancel_hover()
        self.app.restore_main_window()

    def _trigger_open(self):
        self.hover_job = None
        self.app.reopen_or_next_popup()


class ToastPopup:
    """右下角真正圆角深色精致卡片：无倒计时，移出即优雅淡出回收到迷你胶囊"""

    WIDTH = 412

    def __init__(self, app: "ToastFishPlusApp", item: Dict):
        self.app = app
        self.item = item
        self.cfg = app.engine.get_config()
        self.has_entered = False
        self.leave_job = None
        self.closed = False
        self.alpha = 0.0
        self._drag_start = None
        self._dragging = False

        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", CHROMA)
        self.win.attributes("-alpha", 0.0)
        self.win.configure(bg=CHROMA)

        # 主题强调色
        if item.get("is_review"):
            self.theme_fg, self.theme_bg, badge_text = AMBER, AMBER_BG, f"🔁 复习 · 第{item.get('reps', 0) + 1}次"
        elif item.get("is_phrase"):
            self.theme_fg, self.theme_bg, badge_text = PURPLE, PURPLE_BG, "🔥 短句跟读"
        else:
            self.theme_fg, self.theme_bg, badge_text = ACCENT, ACCENT_BG, "✨ 新词"

        # 背景画布（绘制圆角外框 + 顶部彩条）
        self.bg_canvas = tk.Canvas(self.win, bg=CHROMA, highlightthickness=0, bd=0)
        self.bg_canvas.pack(fill="both", expand=True)

        # 内部内容容器
        self.card = tk.Frame(self.bg_canvas, bg=BG_CARD, padx=18, pady=15)
        self.card_win = self.bg_canvas.create_window(2, 5, window=self.card, anchor="nw", width=self.WIDTH - 4)

        # --- 顶栏：胶囊徽章 + 词性 + 换一条 + 关闭（按住顶栏可自由拖动位置） ---
        top = tk.Frame(self.card, bg=BG_CARD, cursor="fleur")
        top.pack(fill="x")
        self._bind_drag(top)
        self._bind_drag(self.card)

        tk.Label(
            top,
            text=badge_text,
            bg=self.theme_bg,
            fg=self.theme_fg,
            font=("Microsoft YaHei UI", 8, "bold"),
            padx=9,
            pady=2,
        ).pack(side="left")

        tag_str = item.get("pos") or item.get("book", "")
        if tag_str:
            tk.Label(
                top,
                text=f"  {tag_str}",
                bg=BG_CARD,
                fg=FG_MUTED,
                font=("Microsoft YaHei UI", 8),
            ).pack(side="left")

        close_btn = tk.Label(
            top, text="✕", bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 10), cursor="hand2", padx=6, pady=1
        )
        close_btn.pack(side="right")
        close_btn.bind("<Enter>", lambda _e: close_btn.config(fg=FG_PRIMARY))
        close_btn.bind("<Leave>", lambda _e: close_btn.config(fg=FG_MUTED))
        close_btn.bind("<Button-1>", lambda _e: self.fade_out_and_close(keep_current=True))

        next_btn = tk.Label(
            top, text="⏭ 换一条", bg=BG_CARD, fg=FG_MUTED, font=("Microsoft YaHei UI", 8), cursor="hand2", padx=6, pady=1
        )
        next_btn.pack(side="right", padx=(0, 4))
        next_btn.bind("<Enter>", lambda _e: next_btn.config(fg=ACCENT))
        next_btn.bind("<Leave>", lambda _e: next_btn.config(fg=FG_MUTED))
        next_btn.bind("<Button-1>", lambda _e: self.app.show_next_new_popup())

        self.is_starred = self.app.engine.is_bookmarked(item["book"], item["word"])
        self.star_btn = tk.Label(
            top,
            text="⭐ 已标记" if self.is_starred else "☆ 标记",
            bg=AMBER_BG if self.is_starred else BG_CARD,
            fg=AMBER if self.is_starred else FG_MUTED,
            font=("Microsoft YaHei UI", 8, "bold" if self.is_starred else "normal"),
            cursor="hand2",
            padx=7,
            pady=1,
        )
        self.star_btn.pack(side="right", padx=(0, 4))
        self.star_btn.bind("<Button-1>", lambda _e: self._toggle_star())

        # --- 可划词选中的主词 / 短句 ---
        self._selectable_widgets = []
        self._selected_text = ""
        word_size = 13 if item.get("is_phrase") else 18
        self.word_txt = self._make_selectable_text(
            self.card,
            item["word"],
            bg=BG_CARD,
            fg=FG_PRIMARY,
            font=("Segoe UI", word_size, "bold"),
            width_px=self.WIDTH - 40,
        )
        self.word_txt.pack(fill="x", pady=(10, 4))

        # --- 音标 + 圆角胶囊按钮行 ---
        audio_row = tk.Frame(self.card, bg=BG_CARD)
        audio_row.pack(fill="x", pady=(0, 10))

        if item.get("phonetic"):
            tk.Label(
                audio_row,
                text=item["phonetic"],
                bg=BG_CARD,
                fg="#7DD3FC",
                font=("Segoe UI", 9),
            ).pack(side="left", padx=(0, 10))

        accent = self.cfg.get("accent", "2")
        PillButton(
            audio_row, "🔊 朗读", lambda: speak_async(item["word"], accent=accent, slow=False),
            bg=BG_INPUT, hover_bg=BG_HOVER, fg=FG_SECONDARY, parent_bg=BG_CARD, padx=10, pady=4, radius=10
        ).pack(side="left", padx=(0, 6))

        PillButton(
            audio_row, "🐢 慢速", lambda: speak_async(item["word"], accent=accent, slow=True),
            bg=BG_INPUT, hover_bg=BG_HOVER, fg=FG_SECONDARY, parent_bg=BG_CARD, padx=10, pady=4, radius=10
        ).pack(side="left", padx=(0, 6))

        PillButton(
            audio_row, "✨ AI例句", self._on_ai_click,
            bg=PURPLE_BG, hover_bg=PURPLE_HOVER, fg=PURPLE, parent_bg=BG_CARD, padx=10, pady=4, radius=10
        ).pack(side="left")

        # --- 中文释义 ---
        tk.Label(
            self.card,
            text=item.get("tran_cn", ""),
            bg=BG_CARD,
            fg="#E2E8F0",
            font=("Microsoft YaHei UI", 10),
            anchor="w",
            justify="left",
            wraplength=self.WIDTH - 44,
        ).pack(fill="x", pady=(0, 10))

        # --- 例句 / 跟读提示卡片 ---
        extra_lines = []
        if item.get("is_phrase") and item.get("tip"):
            extra_lines.append(f"💡 {item['tip']}")
        else:
            if item.get("phrase"):
                p_cn = f"  ·  {item['phrase_cn']}" if item.get("phrase_cn") else ""
                extra_lines.append(f"📌 {item['phrase']}{p_cn}")
            if item.get("sentence"):
                extra_lines.append(f"💬 {item['sentence']}")
                if item.get("sentence_cn"):
                    extra_lines.append(f"     {item['sentence_cn']}")

        if extra_lines:
            quote_wrap = tk.Frame(self.card, bg=BG_SUBCARD)
            quote_wrap.pack(fill="x", pady=(0, 10))
            tk.Frame(quote_wrap, bg=self.theme_fg, width=3).pack(side="left", fill="y")
            quote_inner = tk.Frame(quote_wrap, bg=BG_SUBCARD, padx=10, pady=8)
            quote_inner.pack(side="left", fill="x", expand=True)
            self.quote_txt = self._make_selectable_text(
                quote_inner,
                "\n".join(extra_lines),
                bg=BG_SUBCARD,
                fg=FG_MUTED,
                font=("Microsoft YaHei UI", 8),
                width_px=self.WIDTH - 76,
            )
            self.quote_txt.pack(fill="x")

        # --- AI 扩展区（始终显示在底部按钮上方，同样支持划词高亮！） ---
        self.ai_wrap = tk.Frame(self.card, bg=PURPLE_BG)
        tk.Frame(self.ai_wrap, bg=PURPLE, width=3).pack(side="left", fill="y")
        ai_inner = tk.Frame(self.ai_wrap, bg=PURPLE_BG, padx=10, pady=8)
        ai_inner.pack(side="left", fill="x", expand=True)
        self.ai_txt = self._make_selectable_text(
            ai_inner,
            "",
            bg=PURPLE_BG,
            fg="#F3E8FF",
            font=("Microsoft YaHei UI", 8),
            width_px=self.WIDTH - 76,
        )
        self.ai_txt.pack(fill="x")

        # --- 划词快捷工具条（选中任意单词/短语后自动弹出，类似截图里的浮窗） ---
        self.sel_bar = tk.Frame(self.card, bg="#1E2438", padx=8, pady=5, highlightbackground=ACCENT, highlightthickness=1)
        self.sel_preview = tk.Label(
            self.sel_bar, text="", bg="#1E2438", fg="#93C5FD", font=("Segoe UI", 8, "bold")
        )
        self.sel_preview.pack(side="left", padx=(0, 8))

        self._sel_hl_btn = self._sel_action_btn(self.sel_bar, "🖍 标记高亮", AMBER, AMBER_BG, self._on_sel_highlight)
        self._sel_hl_btn.pack(side="left", padx=2)
        self._sel_action_btn(self.sel_bar, "🔊 朗读", FG_PRIMARY, BG_INPUT, self._on_sel_speak).pack(side="left", padx=2)
        self._sel_action_btn(self.sel_bar, "🔍 查词", ACCENT, ACCENT_BG, self._on_sel_lookup).pack(side="left", padx=2)
        self._sel_action_btn(self.sel_bar, "📋 复制", FG_SECONDARY, BG_INPUT, self._on_sel_copy).pack(side="left", padx=2)

        # --- 状态反馈 / 查词结果行 ---
        self.feedback_lbl = tk.Label(
            self.card,
            text="",
            bg=BG_CARD,
            fg=GREEN,
            font=("Microsoft YaHei UI", 8, "bold"),
            anchor="w",
            justify="left",
            wraplength=self.WIDTH - 44,
        )

        # --- 底部圆角艾宾浩斯按钮栏 ---
        self.btn_bar = tk.Frame(self.card, bg=BG_CARD)
        self.btn_bar.pack(fill="x", pady=(4, 2))
        btn_bar = self.btn_bar
        btn_w = 114
        PillButton(
            btn_bar, "✅ 认识", lambda: self._rate("know"),
            bg=GREEN_BG, hover_bg=GREEN_HOVER, fg=GREEN, parent_bg=BG_CARD,
            font=("Microsoft YaHei UI", 9, "bold"), width=btn_w, height=34, radius=10
        ).pack(side="left", padx=(0, 8))

        PillButton(
            btn_bar, "🤔 模糊", lambda: self._rate("fuzzy"),
            bg=AMBER_BG, hover_bg=AMBER_HOVER, fg=AMBER, parent_bg=BG_CARD,
            font=("Microsoft YaHei UI", 9, "bold"), width=btn_w, height=34, radius=10
        ).pack(side="left", padx=4)

        PillButton(
            btn_bar, "❌ 不认识", lambda: self._rate("forget"),
            bg=RED_BG, hover_bg=RED_HOVER, fg=RED, parent_bg=BG_CARD,
            font=("Microsoft YaHei UI", 9, "bold"), width=btn_w, height=34, radius=10
        ).pack(side="right")

        # 底部极细交互提示
        tk.Label(
            self.card,
            text="🖱 可直接划词高亮/查词 · 按住顶栏可拖动 · 移出自动收起 · Alt+S 秒呼",
            bg=BG_CARD,
            fg="#525A73",
            font=("Microsoft YaHei UI", 7),
        ).pack(anchor="center", pady=(6, 0))

        self._apply_saved_highlights()
        self.win.bind("<Enter>", self._on_mouse_enter)
        self.win.bind("<Leave>", self._on_mouse_leave)

        self._redraw_frame_and_place()
        self._fade_in()

        if self.cfg.get("auto_speak") == "1" and self.cfg.get("muted") != "1":
            speak_async(item["word"], accent=accent, slow=False)

    def _redraw_frame_and_place(self):
        self.win.update_idletasks()
        h = self.card.winfo_reqheight() + 10
        w = self.WIDTH
        self.bg_canvas.config(width=w, height=h)
        self.bg_canvas.delete("bg_shape")
        # 圆角卡片外框
        _draw_rounded_rect(
            self.bg_canvas, 1, 1, w - 1, h - 1, r=16, fill=BG_CARD, outline=BORDER_LIGHT, width=1, tags="bg_shape"
        )
        # 顶部精致彩光指示条（居中圆润细条）
        _draw_rounded_rect(
            self.bg_canvas, 22, 2, w - 22, 5, r=2, fill=self.theme_fg, outline="", tags="bg_shape"
        )
        self.bg_canvas.tag_lower("bg_shape")

        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        x, y = self.app.get_anchor_pos(w, h, sw, sh)
        self.win.geometry(f"{w}x{h}+{x}+{y}")

    def _bind_drag(self, widget):
        widget.bind("<ButtonPress-1>", self._on_drag_start, add="+")
        widget.bind("<B1-Motion>", self._on_drag_motion, add="+")
        widget.bind("<ButtonRelease-1>", self._on_drag_end, add="+")

    def _on_drag_start(self, e):
        self._drag_start = (e.x_root, e.y_root, self.win.winfo_x(), self.win.winfo_y())
        self._dragging = True
        if self.leave_job:
            try:
                self.win.after_cancel(self.leave_job)
            except Exception:
                pass
            self.leave_job = None

    def _on_drag_motion(self, e):
        if not self._drag_start:
            return
        dx = e.x_root - self._drag_start[0]
        dy = e.y_root - self._drag_start[1]
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        w = self.win.winfo_width()
        h = self.win.winfo_height()
        nx = max(6, min(sw - w - 6, self._drag_start[2] + dx))
        ny = max(6, min(sh - h - 46, self._drag_start[3] + dy))
        self.win.geometry(f"+{nx}+{ny}")

    def _on_drag_end(self, _e):
        if not self._drag_start:
            return
        self._dragging = False
        self._drag_start = None
        w = self.win.winfo_width()
        h = self.win.winfo_height()
        self.app.save_anchor_pos(self.win.winfo_x() + w, self.win.winfo_y() + h)

    def _fade_in(self):
        if self.closed:
            return
        self.alpha = min(0.97, self.alpha + 0.34)
        try:
            self.win.attributes("-alpha", self.alpha)
        except Exception:
            return
        if self.alpha < 0.97:
            self.win.after(12, self._fade_in)

    def fade_out_and_close(self, keep_current: bool = True):
        # 直接干脆隐藏，消除淡出拖沓感
        self.close(keep_current=keep_current)

    def _pointer_inside(self) -> bool:
        try:
            px, py = self.win.winfo_pointerxy()
            wx = self.win.winfo_rootx()
            wy = self.win.winfo_rooty()
            ww = self.win.winfo_width()
            wh = self.win.winfo_height()
            return (wx <= px <= wx + ww) and (wy <= py <= wy + wh)
        except Exception:
            return False

    def _on_mouse_enter(self, _e):
        self.has_entered = True
        if self.leave_job:
            try:
                self.win.after_cancel(self.leave_job)
            except Exception:
                pass
            self.leave_job = None

    def _on_mouse_leave(self, _e):
        if self.closed or not self.has_entered or self._dragging:
            return
        if self.leave_job:
            try:
                self.win.after_cancel(self.leave_job)
            except Exception:
                pass
        # 仅保留 40ms 防止经过内部按钮边界误触，真正移出后立刻隐藏无延迟
        self.leave_job = self.win.after(40, self._check_and_close_on_leave)

    def _check_and_close_on_leave(self):
        self.leave_job = None
        if self.closed:
            return
        if not self._pointer_inside():
            self.close(keep_current=True)

    def _make_selectable_text(self, parent, text: str, bg: str, fg: str, font, width_px: int) -> tk.Text:
        t = tk.Text(
            parent,
            bg=bg,
            fg=fg,
            font=font,
            bd=0,
            highlightthickness=0,
            wrap="word",
            cursor="xterm",
            selectbackground="#2E5AAC",
            selectforeground="#FFFFFF",
            inactiveselectbackground="#2E5AAC",
            padx=0,
            pady=0,
            height=1,
        )
        t.tag_configure("hl", background="#594112", foreground="#FDE68A")
        self._set_text_content(t, text, width_px)
        t.bind("<ButtonRelease-1>", lambda e, w=t: self._on_text_select(w), add="+")
        t.bind("<Key>", lambda e: "break" if not (e.state & 0x4 and e.keysym.lower() == "c") else None)
        self._selectable_widgets.append((t, width_px))
        return t

    def _set_text_content(self, t: tk.Text, text: str, width_px: int):
        t.config(state="normal")
        t.delete("1.0", "end")
        t.insert("1.0", text)
        # 精确估算行数（兼顾中英文宽度）
        import tkinter.font as tkfont
        f = tkfont.Font(font=t.cget("font"))
        avg_char = max(6, f.measure("a"))
        lines = 0
        for para in (text or " ").split("\n"):
            w = f.measure(para)
            lines += max(1, (w + width_px - 1) // max(40, width_px))
        t.config(height=max(1, lines))
        t.config(state="disabled")

    def _sel_action_btn(self, parent, text: str, fg: str, bg: str, cmd):
        b = tk.Label(
            parent, text=text, bg=bg, fg=fg, font=("Microsoft YaHei UI", 8, "bold"), padx=6, pady=2, cursor="hand2"
        )
        b.bind("<Button-1>", lambda _e: cmd())
        return b

    def _on_text_select(self, widget: tk.Text):
        try:
            sel = widget.get("sel.first", "sel.last").strip()
        except tk.TclError:
            sel = ""
        if not sel or len(sel) > 80:
            if self.sel_bar.winfo_ismapped():
                self.sel_bar.pack_forget()
                self._redraw_frame_and_place()
            return
        self._selected_text = sel
        short = sel if len(sel) <= 18 else sel[:17] + "…"
        self.sel_preview.config(text=f"「{short}」")
        saved = self.app.engine.get_highlights(self.item["book"], self.item["word"])
        is_hl = sel in saved
        self._sel_hl_btn.config(text="🖍 取消高亮" if is_hl else "🖍 标记高亮")
        if not self.sel_bar.winfo_ismapped():
            self.sel_bar.pack(before=self.btn_bar, fill="x", pady=(0, 8))
            self._redraw_frame_and_place()

    def _apply_saved_highlights(self):
        phrases = self.app.engine.get_highlights(self.item["book"], self.item["word"])
        for t, _ in self._selectable_widgets:
            t.tag_remove("hl", "1.0", "end")
            for p in phrases:
                if not p:
                    continue
                start = "1.0"
                while True:
                    idx = t.search(p, start, stopindex="end", nocase=True)
                    if not idx:
                        break
                    end = f"{idx}+{len(p)}c"
                    t.tag_add("hl", idx, end)
                    start = end

    def _show_feedback(self, msg: str, color: str = GREEN):
        self.feedback_lbl.config(text=msg, fg=color)
        if not self.feedback_lbl.winfo_ismapped():
            self.feedback_lbl.pack(before=self.btn_bar, fill="x", pady=(0, 6))
        self._redraw_frame_and_place()

    def _on_sel_highlight(self):
        sel = self._selected_text
        if not sel:
            return
        added = self.app.engine.toggle_highlight(self.item["book"], self.item["word"], sel)
        self._apply_saved_highlights()
        self._sel_hl_btn.config(text="🖍 取消高亮" if added else "🖍 标记高亮")
        self._show_feedback(
            f"🖍 已永久高亮「{sel}」（下次复习自动保留）" if added else f"已取消高亮「{sel}」",
            AMBER if added else FG_MUTED,
        )

    def _on_sel_speak(self):
        if self._selected_text:
            speak_async(self._selected_text, accent=self.cfg.get("accent", "2"), slow=False)

    def _on_sel_copy(self):
        if self._selected_text:
            self.win.clipboard_clear()
            self.win.clipboard_append(self._selected_text)
            self._show_feedback(f"📋 已复制「{self._selected_text}」", ACCENT)

    def _on_sel_lookup(self):
        sel = self._selected_text
        if not sel:
            return
        local = self.app.engine.lookup_word_local(sel)
        if local:
            self._show_feedback(f"🔍 {local}", "#93C5FD")
            return
        self._show_feedback(f"🔍 正在查询「{sel}」...", "#93C5FD")

        def _worker():
            res = generate_ai_example(sel, "短语或生词速查", self.cfg)
            first_line = res.replace("\n", " | ")
            if not self.closed:
                self.win.after(0, lambda: self._show_feedback(f"🔍 {first_line}", "#E9D5FF"))

        threading.Thread(target=_worker, daemon=True).start()

    def _toggle_star(self):
        self.is_starred = self.app.engine.toggle_bookmark(self.item["book"], self.item["word"])
        if self.is_starred:
            self.star_btn.config(text="⭐ 已标记", bg=AMBER_BG, fg=AMBER, font=("Microsoft YaHei UI", 8, "bold"))
            self._show_feedback("⭐ 已加入「我的标记本」，可随时集中复习", AMBER)
        else:
            self.star_btn.config(text="☆ 标记", bg=BG_CARD, fg=FG_MUTED, font=("Microsoft YaHei UI", 8, "normal"))
            self._show_feedback("已取消标记", FG_MUTED)

    def _rate(self, rating: str):
        hint = self.app.engine.record_result(self.item["book"], self.item["word"], rating)
        self.app.refresh_stats()
        self.app.current_item = None  # 已完成该词评价，下次展开直接取新词
        self._show_feedback(f"✔ 已记录：{hint}", GREEN)
        self.win.after(520, lambda: self.fade_out_and_close(keep_current=False))

    def _on_ai_click(self):
        scene = self.cfg.get("ai_scene", "雅思6.5 + 美股/职场日常")
        cached = self.app.engine.get_ai_cache(self.item["word"], scene)
        if cached:
            self._show_ai_text(cached)
            return

        self._show_ai_text("正在生成场景例句...")

        def _worker():
            res = generate_ai_example(self.item["word"], self.item.get("tran_cn", ""), self.cfg)
            if not res.startswith("未配置") and not res.startswith("AI "):
                self.app.engine.save_ai_cache(self.item["word"], scene, res)
            if not self.closed:
                self.win.after(0, lambda: self._show_ai_text(res))

        threading.Thread(target=_worker, daemon=True).start()

    def _show_ai_text(self, text: str):
        if self.closed:
            return
        self._set_text_content(self.ai_txt, f"✨ {text}", self.WIDTH - 76)
        if not self.ai_wrap.winfo_ismapped():
            self.ai_wrap.pack(before=self.btn_bar, fill="x", pady=(0, 10))
        self._apply_saved_highlights()
        self._redraw_frame_and_place()

    def close(self, keep_current: bool = True):
        if self.closed:
            return
        self.closed = True
        try:
            self.win.destroy()
        except Exception:
            pass
        if self.app.active_popup is self:
            self.app.active_popup = None
        if not self.app.boss_hidden and self.app.running:
            self.app.dock.show(has_pending=keep_current and (self.app.current_item is not None))


class ToastFishPlusApp:
    def __init__(self):
        _enable_dpi_awareness()
        self.engine = SRSEngine()
        self.cfg = self.engine.get_config()
        self.active_popup: Optional[ToastPopup] = None
        self.current_item: Optional[Dict] = None  # 记住刚才没点评价就移出收起的卡片
        self.boss_hidden = False
        self.running = True
        self._scheduler_job = None

        self.root = tk.Tk()
        self.root.title("ToastFish Plus · 轻量词卡")
        self.root.geometry("450x575")
        self.root.resizable(False, False)
        self.root.configure(bg=BG_MAIN)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close_btn)

        self.dock = MiniDock(self)
        self._build_ui()
        self.refresh_stats()
        self._start_hotkeys_thread()
        self._schedule_next_popup()
        # 启动后即在右下角展示半透明迷你胶囊，随时悬停呼出
        self.dock.show(has_pending=False)

    def _build_ui(self):
        pad = tk.Frame(self.root, bg=BG_MAIN, padx=22, pady=20)
        pad.pack(fill="both", expand=True)

        # 顶栏
        hdr = tk.Frame(pad, bg=BG_MAIN)
        hdr.pack(fill="x", pady=(0, 16))
        tk.Label(
            hdr, text="🐟 ToastFish Plus", bg=BG_MAIN, fg=FG_PRIMARY, font=("Segoe UI", 16, "bold")
        ).pack(side="left")

        self.status_badge = tk.Label(
            hdr, text="● 运行中", bg=GREEN_BG, fg=GREEN, font=("Microsoft YaHei UI", 8, "bold"), padx=10, pady=3
        )
        self.status_badge.pack(side="right", pady=4)

        # 四宫格统计卡片
        stats_row = tk.Frame(pad, bg=BG_MAIN)
        stats_row.pack(fill="x", pady=(0, 14))

        self.stat_labels = {}
        items = [
            ("streak", "🔥 连胜", AMBER),
            ("today", "📚 今日", ACCENT),
            ("due", "⏰ 待复习", RED),
            ("mastered", "✅ 掌握", GREEN),
        ]
        for idx, (key, title, color) in enumerate(items):
            cell = tk.Frame(stats_row, bg=BG_CARD, padx=8, pady=11, highlightbackground=BORDER, highlightthickness=1)
            cell.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 4, 0 if idx == 3 else 4))
            stats_row.columnconfigure(idx, weight=1)
            val_lbl = tk.Label(cell, text="0", bg=BG_CARD, fg=color, font=("Segoe UI", 16, "bold"))
            val_lbl.pack()
            tk.Label(cell, text=title, bg=BG_CARD, fg=FG_MUTED, font=("Microsoft YaHei UI", 8)).pack(pady=(2, 0))
            self.stat_labels[key] = val_lbl

        # 设置卡片
        sec = tk.Frame(pad, bg=BG_CARD, padx=16, pady=14, highlightbackground=BORDER, highlightthickness=1)
        sec.pack(fill="x", pady=(0, 16))

        tk.Label(sec, text="学习模式 / 词库", bg=BG_CARD, fg=FG_MUTED, font=("Microsoft YaHei UI", 8)).pack(anchor="w")

        self.book_map = {label: code for code, label in WORDBOOKS}
        self.code_to_label = {code: label for code, label in WORDBOOKS}
        self.book_var = tk.StringVar(value=self.code_to_label.get(self.cfg["book"], WORDBOOKS[0][1]))

        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Dark.TCombobox",
            fieldbackground=BG_INPUT,
            background=BG_INPUT,
            foreground=FG_PRIMARY,
            bordercolor=BORDER,
            lightcolor=BG_INPUT,
            darkcolor=BG_INPUT,
            arrowcolor=FG_SECONDARY,
        )

        book_cb = ttk.Combobox(
            sec,
            textvariable=self.book_var,
            values=[label for _, label in WORDBOOKS],
            state="readonly",
            style="Dark.TCombobox",
            font=("Microsoft YaHei UI", 9),
        )
        book_cb.pack(fill="x", pady=(6, 12), ipady=3)
        book_cb.bind("<<ComboboxSelected>>", self._on_book_change)

        row_ctrl = tk.Frame(sec, bg=BG_CARD)
        row_ctrl.pack(fill="x", pady=(0, 10))
        tk.Label(row_ctrl, text="定时弹出间隔(秒):", bg=BG_CARD, fg=FG_SECONDARY, font=("Microsoft YaHei UI", 9)).pack(side="left")
        self.interval_var = tk.StringVar(value=self.cfg.get("interval_sec", "120"))
        tk.Entry(
            row_ctrl, textvariable=self.interval_var, width=7, bg=BG_INPUT, fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY, relief="flat", justify="center", font=("Segoe UI", 9)
        ).pack(side="left", padx=(8, 10), ipady=3)
        tk.Label(row_ctrl, text="✨ 移出即收起为胶囊", bg=BG_CARD, fg=FG_MUTED, font=("Microsoft YaHei UI", 8)).pack(side="right")

        row_opt = tk.Frame(sec, bg=BG_CARD)
        row_opt.pack(fill="x")
        self.auto_speak_var = tk.BooleanVar(value=self.cfg.get("auto_speak") == "1")
        tk.Checkbutton(
            row_opt, text="弹窗朗读", variable=self.auto_speak_var, command=self._save_quick_settings,
            bg=BG_CARD, fg=FG_SECONDARY, selectcolor=BG_INPUT, activebackground=BG_CARD,
            activeforeground=FG_PRIMARY, font=("Microsoft YaHei UI", 9)
        ).pack(side="left")

        self.auto_popup_var = tk.BooleanVar(value=self.cfg.get("auto_popup") == "1")
        tk.Checkbutton(
            row_opt, text="到点自动弹卡片", variable=self.auto_popup_var, command=self._save_quick_settings,
            bg=BG_CARD, fg=FG_SECONDARY, selectcolor=BG_INPUT, activebackground=BG_CARD,
            activeforeground=FG_PRIMARY, font=("Microsoft YaHei UI", 9)
        ).pack(side="left", padx=(6, 0))

        self.accent_var = tk.StringVar(value=self.cfg.get("accent", "2"))
        tk.Radiobutton(
            row_opt, text="美音", variable=self.accent_var, value="2", command=self._save_quick_settings,
            bg=BG_CARD, fg=FG_MUTED, selectcolor=BG_INPUT, activebackground=BG_CARD, font=("Microsoft YaHei UI", 9)
        ).pack(side="right")
        tk.Radiobutton(
            row_opt, text="英音", variable=self.accent_var, value="1", command=self._save_quick_settings,
            bg=BG_CARD, fg=FG_MUTED, selectcolor=BG_INPUT, activebackground=BG_CARD, font=("Microsoft YaHei UI", 9)
        ).pack(side="right", padx=(0, 8))

        # 圆角主按钮
        PillButton(
            pad, "▶  立即弹出一条学习卡片", self.show_next_new_popup,
            bg=ACCENT_SOLID, hover_bg="#2563EB", fg="#FFFFFF", parent_bg=BG_MAIN,
            font=("Microsoft YaHei UI", 10, "bold"), width=406, height=40, radius=11
        ).pack(pady=(0, 10))

        # 三功能快捷行
        sub = tk.Frame(pad, bg=BG_MAIN)
        sub.pack(fill="x", pady=(0, 10))
        self.mute_btn = PillButton(
            sub, "⏸ 暂停定时", self.toggle_mute,
            bg=BG_CARD, hover_bg=BG_HOVER, fg=FG_SECONDARY, border=BORDER, parent_bg=BG_MAIN,
            font=("Microsoft YaHei UI", 9), width=130, height=36, radius=10
        )
        self.mute_btn.pack(side="left")

        PillButton(
            sub, "⭐ 标记本", self.open_bookmarks_window,
            bg=AMBER_BG, hover_bg=AMBER_HOVER, fg=AMBER, border="#4A3818", parent_bg=BG_MAIN,
            font=("Microsoft YaHei UI", 9, "bold"), width=130, height=36, radius=10
        ).pack(side="left", padx=8)

        PillButton(
            sub, "✨ AI 设置", self.open_ai_settings,
            bg=PURPLE_BG, hover_bg=PURPLE_HOVER, fg=PURPLE, border="#3C2A63", parent_bg=BG_MAIN,
            font=("Microsoft YaHei UI", 9, "bold"), width=130, height=36, radius=10
        ).pack(side="right")

        PillButton(
            pad, "🫥 收起主窗口（留右下角 Note 胶囊随时悬停查看）", self.hide_main_keep_dock,
            bg=BG_SUBCARD, hover_bg=BG_HOVER, fg=FG_MUTED, border=BORDER, parent_bg=BG_MAIN,
            font=("Microsoft YaHei UI", 9), width=406, height=36, radius=10
        ).pack(pady=(0, 12))

        # 底部快捷键提示
        tk.Label(
            pad,
            text="⌨ Alt + S 随时秒呼/收起卡片   |   Alt + Q 快捷隐藏\n🖱 右键点击右下角 Note 胶囊可重新打开本设置窗口",
            bg=BG_MAIN,
            fg="#646D8A",
            font=("Microsoft YaHei UI", 8),
            justify="center",
        ).pack(anchor="center")

    def get_anchor_pos(self, w: int, h: int, sw: int, sh: int):
        """根据记住的右下角锚点计算窗口 (x, y)，并自动限制在屏幕可视区域内。"""
        cfg = self.engine.get_config()
        rx_s = (cfg.get("pos_x") or "").strip()
        ry_s = (cfg.get("pos_y") or "").strip()
        if rx_s and ry_s:
            try:
                rx, ry = int(rx_s), int(ry_s)
                x = max(6, min(sw - w - 6, rx - w))
                y = max(6, min(sh - h - 46, ry - h))
                return x, y
            except ValueError:
                pass
        return sw - w - 18, sh - h - 56

    def save_anchor_pos(self, right_x: int, bottom_y: int):
        self.engine.set_config("pos_x", str(int(right_x)))
        self.engine.set_config("pos_y", str(int(bottom_y)))
        self.cfg = self.engine.get_config()

    def _save_quick_settings(self):
        try:
            iv = max(10, int(self.interval_var.get().strip()))
        except ValueError:
            iv = 120
        self.engine.set_config("interval_sec", str(iv))
        self.engine.set_config("auto_speak", "1" if self.auto_speak_var.get() else "0")
        self.engine.set_config("auto_popup", "1" if self.auto_popup_var.get() else "0")
        self.engine.set_config("accent", self.accent_var.get())
        self.cfg = self.engine.get_config()

    def _on_book_change(self, _e=None):
        code = self.book_map.get(self.book_var.get(), "IELTS_3")
        self.engine.set_config("book", code)
        self.cfg = self.engine.get_config()
        self.current_item = None
        self.refresh_stats()

    def refresh_stats(self):
        book = self.engine.get_config().get("book", "IELTS_3")
        st = self.engine.get_stats(book)
        self.stat_labels["streak"].config(text=str(st["streak"]))
        self.stat_labels["today"].config(text=str(st["today_reviewed"]))
        self.stat_labels["due"].config(text=str(st["due_count"]))
        self.stat_labels["mastered"].config(text=str(st["mastered_count"]))

    def reopen_or_next_popup(self):
        """如果刚才移出时还没点认识/模糊/不认识，就重新显示刚才那条；否则拉一条新词。"""
        self._save_quick_settings()
        self.dock.hide()
        if self.active_popup and not self.active_popup.closed:
            return
        book = self.cfg.get("book", "IELTS_3")
        if self.current_item is None or self.current_item.get("book") != book:
            self.current_item = self.engine.get_next_item(book)
        self.active_popup = ToastPopup(self, self.current_item)

    def show_next_new_popup(self):
        """强制切换下一条新词/复习词"""
        self._save_quick_settings()
        self.dock.hide()
        if self.active_popup and not self.active_popup.closed:
            self.active_popup.close(keep_current=False)
            self.dock.hide()
        book = self.cfg.get("book", "IELTS_3")
        self.current_item = self.engine.get_next_item(book)
        self.active_popup = ToastPopup(self, self.current_item)

    def toggle_card_hotkey(self):
        """Alt + S：秒呼/收起学习卡片"""
        if self.boss_hidden:
            self.boss_hidden = False
        if self.active_popup and not self.active_popup.closed:
            self.active_popup.fade_out_and_close(keep_current=True)
        else:
            self.reopen_or_next_popup()

    def _schedule_next_popup(self):
        if self._scheduler_job:
            self.root.after_cancel(self._scheduler_job)
        self.cfg = self.engine.get_config()
        iv_ms = max(10, int(self.cfg.get("interval_sec", "120"))) * 1000
        self._scheduler_job = self.root.after(iv_ms, self._on_timer_fire)

    def _on_timer_fire(self):
        self.cfg = self.engine.get_config()
        if self.cfg.get("muted") != "1" and not self.boss_hidden:
            if not (self.active_popup and not self.active_popup.closed):
                if self.cfg.get("auto_popup") == "1":
                    self.reopen_or_next_popup()
                else:
                    # 默认不突然弹窗打扰：只把 Note 胶囊上的小圆点亮成琥珀色提醒有词待看
                    book = self.cfg.get("book", "IELTS_3")
                    if self.current_item is None or self.current_item.get("book") != book:
                        self.current_item = self.engine.get_next_item(book)
                    self.dock.show(has_pending=True)
        self._schedule_next_popup()

    def toggle_mute(self):
        cur = self.engine.get_config().get("muted") == "1"
        new_val = "0" if cur else "1"
        self.engine.set_config("muted", new_val)
        self.cfg = self.engine.get_config()
        if new_val == "1":
            self.mute_btn.set_text("▶ 恢复定时")
            self.status_badge.config(text="● 已暂停", bg=AMBER_BG, fg=AMBER)
        else:
            self.mute_btn.set_text("⏸ 暂停定时")
            self.status_badge.config(text="● 运行中", bg=GREEN_BG, fg=GREEN)

    def hide_main_keep_dock(self):
        self._save_quick_settings()
        self.root.withdraw()
        if not (self.active_popup and not self.active_popup.closed):
            self.dock.show(has_pending=(self.current_item is not None))

    def restore_main_window(self):
        self.boss_hidden = False
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def toggle_boss_mode(self):
        """Alt + Q：终极老板键，连迷你胶囊一起彻底隐藏，再按恢复"""
        if not self.boss_hidden:
            self.boss_hidden = True
            if self.active_popup and not self.active_popup.closed:
                self.active_popup.close(keep_current=True)
            self.dock.hide()
            self.root.withdraw()
        else:
            self.boss_hidden = False
            self.dock.show(has_pending=(self.current_item is not None))
            self.restore_main_window()

    def open_bookmarks_window(self):
        import os
        dlg = tk.Toplevel(self.root)
        dlg.title("⭐ 我的标记生词本")
        dlg.geometry("500x480")
        dlg.configure(bg=BG_MAIN)

        top = tk.Frame(dlg, bg=BG_MAIN, padx=16, pady=12)
        top.pack(fill="x")
        cnt_lbl = tk.Label(top, text="", bg=BG_MAIN, fg=AMBER, font=("Microsoft YaHei UI", 11, "bold"))
        cnt_lbl.pack(side="left")

        def _export():
            out_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "我的标记生词本.md")
            n = self.engine.export_bookmarks_md(out_file)
            messagebox.showinfo("导出成功", f"已导出 {n} 条标记单词/短句到：\n{out_file}")

        PillButton(
            top, "📤 导出笔记(.md)", _export, bg=ACCENT_BG, hover_bg="#23375E", fg=ACCENT,
            parent_bg=BG_MAIN, font=("Microsoft YaHei UI", 8, "bold"), padx=10, pady=5, radius=8
        ).pack(side="right")

        # 滚动列表区
        wrap = tk.Frame(dlg, bg=BG_MAIN, padx=16, pady=(0, 14))
        wrap.pack(fill="both", expand=True)
        canvas = tk.Canvas(wrap, bg=BG_MAIN, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=BG_MAIN)
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw", width=450)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        accent = self.engine.get_config().get("accent", "2")

        def _render():
            for w in inner.winfo_children():
                w.destroy()
            items = self.engine.list_bookmarks()
            cnt_lbl.config(text=f"⭐ 已标记 {len(items)} 条")
            if not items:
                tk.Label(
                    inner, text="还没有标记任何单词或短句。\n在弹出卡片右上角点「☆ 标记」即可收藏到这里！",
                    bg=BG_MAIN, fg=FG_MUTED, font=("Microsoft YaHei UI", 9), pady=40
                ).pack()
                return
            for it in items:
                row = tk.Frame(inner, bg=BG_CARD, padx=12, pady=9, highlightbackground=BORDER, highlightthickness=1)
                row.pack(fill="x", pady=(0, 8))

                left = tk.Frame(row, bg=BG_CARD)
                left.pack(side="left", fill="x", expand=True)
                title_t = f"{it['word']}  {it.get('phonetic', '')}".strip()
                tk.Label(left, text=title_t, bg=BG_CARD, fg=FG_PRIMARY, font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
                tk.Label(left, text=it.get("tran_cn", ""), bg=BG_CARD, fg=FG_MUTED, font=("Microsoft YaHei UI", 8), anchor="w", wraplength=300, justify="left").pack(fill="x")

                btns = tk.Frame(row, bg=BG_CARD)
                btns.pack(side="right")
                spk = tk.Label(btns, text="🔊", bg=BG_INPUT, fg=FG_SECONDARY, font=("Segoe UI", 9), padx=7, pady=3, cursor="hand2")
                spk.pack(side="left", padx=(0, 5))
                spk.bind("<Button-1>", lambda _e, wd=it["word"]: speak_async(wd, accent=accent, slow=False))

                rm = tk.Label(btns, text="移除", bg=RED_BG, fg=RED, font=("Microsoft YaHei UI", 8), padx=7, pady=3, cursor="hand2")
                rm.pack(side="left")
                rm.bind("<Button-1>", lambda _e, bk=it["book"], wd=it["word"]: (self.engine.toggle_bookmark(bk, wd), _render()))

        _render()

    def open_ai_settings(self):
        cfg = self.engine.get_config()
        dlg = tk.Toplevel(self.root)
        dlg.title("AI 场景例句设置（OpenAI 兼容接口）")
        dlg.configure(bg=BG_MAIN)
        dlg.resizable(True, True)
        dlg.minsize(450, 380)

        box = tk.Frame(dlg, bg=BG_MAIN, padx=20, pady=16)
        box.pack(fill="both", expand=True)

        fields = [
            ("API Base URL (如 DeepSeek / OpenAI):", "ai_api_base", cfg.get("ai_api_base", "")),
            ("API Key:", "ai_api_key", cfg.get("ai_api_key", "")),
            ("模型名 (如 deepseek-chat / gpt-4o-mini):", "ai_model", cfg.get("ai_model", "")),
            ("你的例句场景偏好:", "ai_scene", cfg.get("ai_scene", "")),
        ]
        vars_map = {}
        for label, key, val in fields:
            tk.Label(box, text=label, bg=BG_MAIN, fg=FG_MUTED, font=("Microsoft YaHei UI", 8)).pack(anchor="w")
            v = tk.StringVar(value=val)
            show_char = "*" if key == "ai_api_key" else ""
            tk.Entry(
                box, textvariable=v, show=show_char, bg=BG_INPUT, fg=FG_PRIMARY, insertbackground=FG_PRIMARY, relief="flat"
            ).pack(fill="x", pady=(4, 10), ipady=5)
            vars_map[key] = v

        def _save():
            for k, v in vars_map.items():
                self.engine.set_config(k, v.get().strip())
            self.cfg = self.engine.get_config()
            dlg.destroy()
            messagebox.showinfo("已保存", "AI 设置已保存！点击卡片上的「✨ AI例句」即可生效。")

        PillButton(
            box, "保存设置", _save, bg=ACCENT_SOLID, hover_bg="#2563EB", fg="#FFFFFF",
            parent_bg=BG_MAIN, font=("Microsoft YaHei UI", 9, "bold"), width=390, height=36, radius=10
        ).pack(pady=(6, 0))

    def _start_hotkeys_thread(self):
        def _listener():
            user32 = ctypes.windll.user32
            MOD_ALT = 0x0001
            VK_Q = 0x51
            VK_S = 0x53
            WM_HOTKEY = 0x0312
            r1 = user32.RegisterHotKey(None, 1, MOD_ALT, VK_Q)
            r2 = user32.RegisterHotKey(None, 2, MOD_ALT, VK_S)
            if not r1 and not r2:
                return
            msg = ctypes.wintypes.MSG()
            try:
                while self.running and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                    if msg.message == WM_HOTKEY:
                        if msg.wParam == 1:
                            self.root.after(0, self.toggle_boss_mode)
                        elif msg.wParam == 2:
                            self.root.after(0, self.toggle_card_hotkey)
            finally:
                if r1:
                    user32.UnregisterHotKey(None, 1)
                if r2:
                    user32.UnregisterHotKey(None, 2)

        threading.Thread(target=_listener, daemon=True).start()

    def _on_close_btn(self):
        if messagebox.askyesno("退出确认", "确定彻底退出 ToastFish Plus 吗？\n（点「否」收起到右下角 Note 迷你胶囊，随时悬停呼出）"):
            self.running = False
            if self.active_popup and not self.active_popup.closed:
                self.active_popup.close(keep_current=False)
            self.dock.hide()
            self.root.destroy()
        else:
            self.hide_main_keep_dock()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    ToastFishPlusApp().run()
