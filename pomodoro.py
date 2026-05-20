#!/usr/bin/env python3
"""番茄钟 — Desktop Pomodoro Timer"""

import tkinter as tk
import winsound


class PomodoroApp:
    # ── Mode definitions ──────────────────────────────────────────────────────
    MODES = {
        "work":        {"label": "专注工作",   "color": "#FF6B6B"},
        "short_break": {"label": "短暂休息",   "color": "#51CF66"},
        "long_break":  {"label": "长时间休息", "color": "#339AF0"},
    }

    # ── Theme ─────────────────────────────────────────────────────────────────
    BG      = "#1A1A2E"
    SURFACE = "#16213E"
    FG      = "#E8E8F0"
    FG_DIM  = "#6E6E8E"
    RING_BG = "#252540"
    CS      = 280    # canvas size in px
    ARC_W   = 16     # ring stroke width

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("番茄钟")
        self.root.geometry("380x610")
        self.root.resizable(False, False)
        self.root.configure(bg=self.BG)
        self._center_window(380, 610)

        # Configurable durations (minutes)
        self.cfg = {"work": 25, "short_break": 5, "long_break": 15, "sets": 4}

        # Runtime state
        self.mode      = "work"
        self.time_left = 25 * 60
        self.running   = False
        self.sessions  = 0      # completed work sessions
        self._aid      = None   # after() handle

        self._build_ui()
        self._refresh()

        # Keyboard shortcuts
        self.root.bind("<space>",  lambda _: self._toggle())
        self.root.bind("<Return>", lambda _: self._toggle())
        self.root.bind("<Escape>", lambda _: self._reset())

    # ─────────────────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────────────────

    def _center_window(self, w, h):
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.root.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")

    def _make_btn(self, parent, text, bg, fg, cmd, font_size=11, padx=18):
        return tk.Button(
            parent, text=text,
            font=("Microsoft YaHei", font_size),
            bg=bg, fg=fg,
            relief="flat", padx=padx, pady=9,
            cursor="hand2", command=cmd,
            activebackground=bg, activeforeground=fg,
        )

    # ─────────────────────────────────────────────────────────────────────────
    # UI construction
    # ─────────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        # Header
        hdr = tk.Frame(self.root, bg=self.BG)
        hdr.pack(fill="x", padx=24, pady=(24, 10))
        tk.Label(hdr, text="🍅  番茄钟",
                 font=("Microsoft YaHei", 18, "bold"),
                 bg=self.BG, fg=self.FG).pack(side="left")
        tk.Button(hdr, text="⚙",
                  font=("Microsoft YaHei", 14),
                  bg=self.BG, fg=self.FG_DIM,
                  relief="flat", cursor="hand2",
                  command=self._open_settings,
                  activebackground=self.BG, activeforeground=self.FG,
                  ).pack(side="right", pady=2)

        # Mode tabs
        tabs = tk.Frame(self.root, bg=self.BG)
        tabs.pack()
        self._mode_btns: dict = {}
        for key, data in self.MODES.items():
            btn = tk.Button(
                tabs, text=data["label"],
                font=("Microsoft YaHei", 9),
                bg=self.SURFACE, fg=self.FG_DIM,
                relief="flat", padx=12, pady=5,
                cursor="hand2",
                command=lambda k=key: self._switch_mode(k, manual=True),
            )
            btn.pack(side="left", padx=3)
            self._mode_btns[key] = btn

        # Circular ring canvas
        self.cv = tk.Canvas(self.root,
                            width=self.CS, height=self.CS,
                            bg=self.BG, highlightthickness=0)
        self.cv.pack(pady=14)
        self._build_ring()

        # Session dots
        dot_frame = tk.Frame(self.root, bg=self.BG)
        dot_frame.pack()
        tk.Label(dot_frame, text="本轮进度",
                 font=("Microsoft YaHei", 8),
                 bg=self.BG, fg=self.FG_DIM).pack()
        self.dot_cv = tk.Canvas(dot_frame, width=160, height=22,
                                bg=self.BG, highlightthickness=0)
        self.dot_cv.pack(pady=(4, 0))

        # Control buttons
        ctrl = tk.Frame(self.root, bg=self.BG)
        ctrl.pack(pady=18)
        self._btn_reset = self._make_btn(ctrl, "重置", self.SURFACE, self.FG_DIM, self._reset)
        self._btn_reset.pack(side="left", padx=5)
        self._btn_start = self._make_btn(ctrl, "开始", "#FF6B6B", "white",
                                         self._toggle, font_size=13, padx=28)
        self._btn_start.pack(side="left", padx=5)
        self._btn_skip = self._make_btn(ctrl, "跳过", self.SURFACE, self.FG_DIM, self._skip)
        self._btn_skip.pack(side="left", padx=5)

        # Stats
        self._lbl_stats = tk.Label(self.root,
                                   text="今日已完成: 0 个番茄 🍅",
                                   font=("Microsoft YaHei", 9),
                                   bg=self.BG, fg=self.FG_DIM)
        self._lbl_stats.pack(pady=(2, 22))

        # Keyboard hint
        tk.Label(self.root,
                 text="空格键: 开始/暂停   Esc: 重置",
                 font=("Microsoft YaHei", 8),
                 bg=self.BG, fg="#3A3A5C").pack(pady=(0, 8))

    # ─────────────────────────────────────────────────────────────────────────
    # Ring canvas
    # ─────────────────────────────────────────────────────────────────────────

    def _build_ring(self):
        s, p, w = self.CS, 22, self.ARC_W
        cx = cy = s // 2

        # Grey background track
        self.cv.create_oval(p, p, s - p, s - p,
                            outline=self.RING_BG, width=w)

        # Coloured progress arc (extent updated each tick)
        self._arc_id = self.cv.create_arc(
            p, p, s - p, s - p,
            start=90, extent=-359.99,
            outline=self.MODES[self.mode]["color"],
            width=w, style="arc",
        )

        # Large time digits
        self._txt_time = self.cv.create_text(
            cx, cy - 18,
            text="25:00",
            font=("Microsoft YaHei", 46, "bold"),
            fill=self.FG,
        )

        # Small mode label beneath the digits
        self._txt_mode = self.cv.create_text(
            cx, cy + 30,
            text=self.MODES[self.mode]["label"],
            font=("Microsoft YaHei", 12),
            fill=self.MODES[self.mode]["color"],
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Display refresh  (called every second and on state changes)
    # ─────────────────────────────────────────────────────────────────────────

    def _refresh(self):
        data  = self.MODES[self.mode]
        color = data["color"]
        total = self.cfg[self.mode] * 60

        m, s  = divmod(self.time_left, 60)
        ts    = f"{m:02d}:{s:02d}"

        # Canvas text
        self.cv.itemconfig(self._txt_time, text=ts)
        self.cv.itemconfig(self._txt_mode, text=data["label"], fill=color)

        # Arc shrinks as time elapses
        frac   = self.time_left / total if total else 0
        extent = (-359.99 * frac) if frac > 0.0001 else -0.01
        self.cv.itemconfig(self._arc_id, extent=extent, outline=color)

        # Mode tab highlights
        for k, btn in self._mode_btns.items():
            btn.configure(
                bg=(color if k == self.mode else self.SURFACE),
                fg=("white" if k == self.mode else self.FG_DIM),
            )

        # Start button tint matches current mode
        self._btn_start.configure(bg=color, activebackground=color)

        # Session progress dots
        self._draw_dots(color)

        # Window title bar
        self.root.title(f"{ts} — 番茄钟")

    def _draw_dots(self, color: str):
        self.dot_cv.delete("all")
        n, sz, gap = self.cfg["sets"], 12, 10
        tw = n * sz + (n - 1) * gap
        ox = (160 - tw) // 2
        done = self.sessions % n   # sessions completed in current cycle

        for i in range(n):
            x0     = ox + i * (sz + gap)
            filled = i < done
            self.dot_cv.create_oval(
                x0, 5, x0 + sz, 5 + sz,
                fill=(color if filled else ""),
                outline=(color if filled else self.FG_DIM),
                width=2,
            )

    # ─────────────────────────────────────────────────────────────────────────
    # Timer controls
    # ─────────────────────────────────────────────────────────────────────────

    def _toggle(self):
        if self.running:
            self._pause()
        else:
            self._start()

    def _start(self):
        self.running = True
        self._btn_start.configure(text="暂停")
        self._tick()

    def _pause(self):
        self.running = False
        self._btn_start.configure(text="继续")
        if self._aid:
            self.root.after_cancel(self._aid)
            self._aid = None

    def _reset(self):
        self._pause()
        self.time_left = self.cfg[self.mode] * 60
        self._btn_start.configure(text="开始")
        self._refresh()

    def _skip(self):
        self._pause()
        self._on_complete()

    def _tick(self):
        if not self.running:
            return
        if self.time_left > 0:
            self.time_left -= 1
            self._refresh()
            self._aid = self.root.after(1000, self._tick)
        else:
            self._on_complete()

    def _on_complete(self):
        self.running = False
        self._btn_start.configure(text="开始")
        self._beep()

        if self.mode == "work":
            self.sessions += 1
            self._lbl_stats.configure(
                text=f"今日已完成: {self.sessions} 个番茄 🍅")
            next_mode = (
                "long_break"
                if self.sessions % self.cfg["sets"] == 0
                else "short_break"
            )
        else:
            next_mode = "work"

        self._switch_mode(next_mode, manual=False)

    def _switch_mode(self, mode: str, manual: bool):
        if manual:
            self._pause()
        self.mode      = mode
        self.time_left = self.cfg[mode] * 60
        self._btn_start.configure(text="开始")
        self._refresh()

    def _beep(self):
        try:
            winsound.PlaySound("SystemExclamation",
                               winsound.SND_ALIAS | winsound.SND_ASYNC)
        except Exception:
            pass

    # ─────────────────────────────────────────────────────────────────────────
    # Settings dialog
    # ─────────────────────────────────────────────────────────────────────────

    def _open_settings(self):
        existing = getattr(self, "_settings_win", None)
        if existing is not None and existing.winfo_exists():
            existing.lift()
            return

        win = tk.Toplevel(self.root)
        win.title("设置")
        win.geometry("310x310")
        win.resizable(False, False)
        win.configure(bg=self.BG)
        win.transient(self.root)
        win.grab_set()
        mx, my = self.root.winfo_x(), self.root.winfo_y()
        win.geometry(f"310x310+{mx + 35}+{my + 60}")
        self._settings_win = win

        tk.Label(win, text="设  置",
                 font=("Microsoft YaHei", 13, "bold"),
                 bg=self.BG, fg=self.FG).pack(pady=(20, 14))

        rows = [
            ("专注时长 (分钟)", "work",        1, 120),
            ("短休时长 (分钟)", "short_break", 1,  60),
            ("长休时长 (分钟)", "long_break",  1,  60),
            ("长休前番茄数",    "sets",        1,  10),
        ]
        ivars: dict = {}
        for label, key, lo, hi in rows:
            row = tk.Frame(win, bg=self.BG)
            row.pack(fill="x", padx=28, pady=6)
            tk.Label(row, text=label,
                     font=("Microsoft YaHei", 10),
                     bg=self.BG, fg=self.FG,
                     anchor="w", width=15).pack(side="left")
            v = tk.IntVar(value=self.cfg[key])
            tk.Spinbox(row, from_=lo, to=hi, textvariable=v,
                       width=5, font=("Microsoft YaHei", 10),
                       bg=self.SURFACE, fg=self.FG,
                       buttonbackground=self.SURFACE,
                       highlightthickness=0, relief="flat").pack(side="right")
            ivars[key] = v

        def _save():
            for k, v in ivars.items():
                self.cfg[k] = max(1, v.get())
            self._reset()
            win.destroy()

        color = self.MODES[self.mode]["color"]
        tk.Button(win, text="保存设置",
                  font=("Microsoft YaHei", 11),
                  bg=color, fg="white",
                  relief="flat", padx=24, pady=8,
                  cursor="hand2", command=_save).pack(pady=18)

    # ─────────────────────────────────────────────────────────────────────────
    # Entry point
    # ─────────────────────────────────────────────────────────────────────────

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    PomodoroApp().run()
