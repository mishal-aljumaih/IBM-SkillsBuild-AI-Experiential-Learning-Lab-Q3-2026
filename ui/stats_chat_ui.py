"""
stats_chat_ui.py — Step 8 of the Eye & Body Care Agent
-------------------------------------------------------
Compact, hospital-themed Stats & Insights Chat window built with Tkinter.

Features:
  • Hospital / clinical wellness color palette (ice-white, medical teal, mint)
  • Today's Vitals cards: Sitting Time, Eye Breaks, Move Breaks, Completion %
  • 7-Day Weekly Summary mini bar chart
  • Test Windows Notification button (native Windows Toast / Tray Balloon)
  • Test Break Popup button (triggers reminder_popup.py immediately)
  • Start / Stop Activity Sensor button (runs activity_sensor.py)
  • Insights Agent Chat (IBM Granite via Ollama, with automatic local fallback)
"""

import os
import sys
import json
import datetime
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from core import database
from core import care_coach_agent
from ui import reminder_popup
from ui import windows_notifier

# ---------------------------------------------------------------------------
# Royal Indigo & Champagne Gold Color Palette
# ---------------------------------------------------------------------------
COLORS = {
    "bg":            "#F8FAFC",   # Cool Alabaster
    "surface":       "#FFFFFF",   # Pure White
    "border":        "#C5A059",   # Champagne Gold subtle border
    "header_bg":     "#1E1B4B",   # Deep Indigo
    "header_fg":     "#FFFFFF",   # Pure White
    "header_sub":    "#F7F1E3",   # Warm Cream Gold
    "primary":       "#1E1B4B",   # Deep Indigo
    "primary_hover": "#2E2866",   # Dark Violet
    "teal":          "#2E2866",   # Dark Violet
    "teal_light":    "#F7F1E3",   # Warm Cream Gold
    "mint":          "#C5A059",   # Champagne Gold (accent / active)
    "mint_bg":       "#F7F1E3",   # Warm Cream Gold
    "amber":         "#C5A059",   # Champagne Gold
    "amber_bg":      "#F7F1E3",   # Warm Cream Gold
    "coral":         "#991B1B",   # Deep Crimson (stop / skip)
    "coral_bg":      "#FEE2E2",   # Soft Crimson
    "text":          "#0F172A",   # Dark Slate
    "muted":         "#475569",   # Muted Slate
    "chat_user_bg":  "#EEF2FF",   # Soft Indigo Tint
    "chat_bot_bg":   "#F7F1E3",   # Warm Cream Gold
}

FONT_FAMILY = "Segoe UI"


class CareDashboardApp:
    """Main Tkinter application for Stats, Controls, and Insights Chat."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Eye & Body Care — Clinical Wellness Dashboard")
        self.root.geometry("860x790")
        self.root.minsize(780, 710)
        self.root.configure(bg=COLORS["bg"])

        database.init_db()
        self.sensor_proc = None
        self._is_asking = False
        self.test_mode = database.get_setting("test_mode", "true").strip().lower() == "true"

        self._build_header()
        self._build_live_timer_bar()
        self._build_vitals_row()
        self._build_weekly_card()
        self._build_controls_bar()
        self._build_chat_card()

        self.refresh_stats()
        self._poll_live_timer()
        self._append_bot_message(
            "Hello! I am your Insights Agent. Ask me \"How long did I sit today?\", "
            "\"Weekly summary\", or click a quick question below.",
            source="ready",
        )

        # Auto-refresh stats every 15 seconds while open
        self._schedule_auto_refresh()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # -----------------------------------------------------------------------
    # UI Builders
    # -----------------------------------------------------------------------

    def _build_header(self):
        header = tk.Frame(self.root, bg=COLORS["header_bg"], padx=16, pady=12)
        header.pack(fill="x")

        left = tk.Frame(header, bg=COLORS["header_bg"])
        left.pack(side="left", fill="x", expand=True)

        title_lbl = tk.Label(
            left,
            text="✚  Eye & Body Care Agent",
            font=(FONT_FAMILY, 17, "bold"),
            bg=COLORS["header_bg"],
            fg=COLORS["header_fg"],
        )
        title_lbl.pack(anchor="w")

        sub_lbl = tk.Label(
            left,
            text="Clinical Wellness Monitor  •  Stats & AI Insights",
            font=(FONT_FAMILY, 11),
            bg=COLORS["header_bg"],
            fg=COLORS["header_sub"],
        )
        sub_lbl.pack(anchor="w")

        right = tk.Frame(header, bg=COLORS["header_bg"])
        right.pack(side="right")

        self.mode_btn = tk.Button(
            right,
            text=self._mode_label(),
            font=(FONT_FAMILY, 11, "bold"),
            bg=COLORS["amber_bg"] if self.test_mode else COLORS["teal_light"],
            fg=COLORS["primary"],
            activebackground="#EDE5D0",
            relief="flat",
            cursor="hand2",
            padx=10,
            pady=4,
            command=self.toggle_mode,
        )
        self.mode_btn.pack(side="left", padx=(0, 8))

        self.sensor_status_lbl = tk.Label(
            right,
            text="● Sensor: Stopped",
            font=(FONT_FAMILY, 11, "bold"),
            bg=COLORS["coral_bg"],
            fg=COLORS["coral"],
            padx=10,
            pady=4,
        )
        self.sensor_status_lbl.pack(side="left", padx=(0, 8))

        self.sensor_btn = tk.Button(
            right,
            text="▶ Start Sensor",
            font=(FONT_FAMILY, 11, "bold"),
            bg=COLORS["mint"],
            fg="#FFFFFF",
            activebackground=COLORS["primary_hover"],
            activeforeground="#FFFFFF",
            relief="flat",
            cursor="hand2",
            padx=12,
            pady=4,
            command=self.toggle_sensor,
        )
        self.sensor_btn.pack(side="left")

    def _build_live_timer_bar(self):
        bar = tk.Frame(
            self.root,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=14,
            pady=8,
        )
        bar.pack(fill="x", padx=14, pady=(10, 0))

        self.live_state_lbl = tk.Label(
            bar,
            text="● Capture: Stopped",
            font=(FONT_FAMILY, 11, "bold"),
            bg=COLORS["surface"],
            fg=COLORS["muted"],
        )
        self.live_state_lbl.pack(side="left")

        right = tk.Frame(bar, bg=COLORS["surface"])
        right.pack(side="right")

        self.live_eye_lbl = tk.Label(
            right,
            text="👁 Eye Break: --:--",
            font=(FONT_FAMILY, 11, "bold"),
            bg=COLORS["teal_light"],
            fg=COLORS["teal"],
            padx=10,
            pady=2,
        )
        self.live_eye_lbl.pack(side="left", padx=(0, 8))

        self.live_move_lbl = tk.Label(
            right,
            text="🚶 Move Break: --:--",
            font=(FONT_FAMILY, 11, "bold"),
            bg=COLORS["mint_bg"],
            fg=COLORS["primary"],
            padx=10,
            pady=2,
        )
        self.live_move_lbl.pack(side="left", padx=(0, 8))

        self.live_dnd_lbl = tk.Label(
            right,
            text="🔔 DND: OFF",
            font=(FONT_FAMILY, 10, "bold"),
            bg=COLORS["surface"],
            fg=COLORS["muted"],
        )
        self.live_dnd_lbl.pack(side="left")

    def _build_vitals_row(self):
        row = tk.Frame(self.root, bg=COLORS["bg"], padx=14, pady=10)
        row.pack(fill="x")

        for i in range(4):
            row.columnconfigure(i, weight=1, uniform="vital")

        self.vital_sitting = self._make_vital_card(row, 0, "Sitting Today", "0m", COLORS["primary"])
        self.vital_eye = self._make_vital_card(row, 1, "Eye Breaks", "0 / 0", COLORS["teal"])
        self.vital_move = self._make_vital_card(row, 2, "Move Breaks", "0 / 0", COLORS["mint"])
        self.vital_rate = self._make_vital_card(row, 3, "Completion", "100%", COLORS["amber"])

    def _make_vital_card(self, parent, col: int, label: str, value: str, accent: str) -> tk.Label:
        card = tk.Frame(
            parent,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        pad_right = 0 if col == 3 else 8
        card.grid(row=0, column=col, sticky="nsew", padx=(0, pad_right))

        # Thin top accent bar
        bar = tk.Frame(card, bg=accent, height=3)
        bar.pack(fill="x", pady=(0, 6))

        tk.Label(
            card,
            text=label,
            font=(FONT_FAMILY, 11),
            bg=COLORS["surface"],
            fg=COLORS["muted"],
        ).pack(anchor="w")

        val_lbl = tk.Label(
            card,
            text=value,
            font=(FONT_FAMILY, 20, "bold"),
            bg=COLORS["surface"],
            fg=COLORS["text"],
        )
        val_lbl.pack(anchor="w", pady=(2, 0))
        return val_lbl

    def _build_weekly_card(self):
        wrapper = tk.Frame(self.root, bg=COLORS["bg"], padx=14)
        wrapper.pack(fill="x")

        card = tk.Frame(
            wrapper,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        card.pack(fill="x")

        top = tk.Frame(card, bg=COLORS["surface"])
        top.pack(fill="x")

        tk.Label(
            top,
            text="7-Day Break Activity",
            font=(FONT_FAMILY, 12, "bold"),
            bg=COLORS["surface"],
            fg=COLORS["text"],
        ).pack(side="left")

        self.weekly_summary_lbl = tk.Label(
            top,
            text="",
            font=(FONT_FAMILY, 10),
            bg=COLORS["surface"],
            fg=COLORS["muted"],
        )
        self.weekly_summary_lbl.pack(side="left", padx=(10, 0))

        tk.Button(
            top,
            text="↻ Refresh",
            font=(FONT_FAMILY, 10, "bold"),
            bg=COLORS["teal_light"],
            fg=COLORS["primary"],
            activebackground="#EDE5D0",
            relief="flat",
            cursor="hand2",
            padx=8,
            pady=2,
            command=self.refresh_stats,
        ).pack(side="right")

        self.chart_canvas = tk.Canvas(
            card,
            height=82,
            bg=COLORS["surface"],
            highlightthickness=0,
        )
        self.chart_canvas.pack(fill="x", pady=(6, 0))
        self.chart_canvas.bind("<Configure>", lambda _e: self._draw_weekly_chart())

    def _build_controls_bar(self):
        bar = tk.Frame(self.root, bg=COLORS["bg"], padx=14, pady=8)
        bar.pack(fill="x")

        row1 = tk.Frame(bar, bg=COLORS["bg"])
        row1.pack(fill="x", pady=(0, 6))

        row2 = tk.Frame(bar, bg=COLORS["bg"])
        row2.pack(fill="x")

        win_buttons = [
            ("🔔 Test Eye Windows", self.test_windows_notification),
            ("🚶 Test Move Windows", self.test_move_windows_notification),
        ]
        for text, cmd in win_buttons:
            tk.Button(
                row1,
                text=text,
                font=(FONT_FAMILY, 11, "bold"),
                bg=COLORS["primary"],
                fg="#FFFFFF",
                activebackground=COLORS["primary_hover"],
                activeforeground="#FFFFFF",
                relief="flat",
                cursor="hand2",
                padx=12,
                pady=6,
                command=cmd,
            ).pack(side="left", padx=(0, 8))

        tk.Button(
            row1,
            text="🗑 Clear Data",
            font=(FONT_FAMILY, 11),
            bg=COLORS["surface"],
            fg=COLORS["coral"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            relief="flat",
            cursor="hand2",
            padx=10,
            pady=5,
            command=self.clear_data,
        ).pack(side="left")

        self.notify_status_lbl = tk.Label(
            row1,
            text="",
            font=(FONT_FAMILY, 10),
            bg=COLORS["bg"],
            fg=COLORS["muted"],
        )
        self.notify_status_lbl.pack(side="right")

        popup_buttons = [
            ("🪟 Test Eye Popup", self.test_break_popup),
            ("🚶 Test Move Popup", self.test_move_break_popup),
        ]
        for text, cmd in popup_buttons:
            tk.Button(
                row2,
                text=text,
                font=(FONT_FAMILY, 11, "bold"),
                bg=COLORS["teal"],
                fg="#FFFFFF",
                activebackground=COLORS["primary"],
                activeforeground="#FFFFFF",
                relief="flat",
                cursor="hand2",
                padx=12,
                pady=6,
                command=cmd,
            ).pack(side="left", padx=(0, 8))

    def _build_chat_card(self):
        wrapper = tk.Frame(self.root, bg=COLORS["bg"], padx=14)
        wrapper.pack(fill="both", expand=True, pady=(0, 12))

        card = tk.Frame(
            wrapper,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=12,
            pady=10,
        )
        card.pack(fill="both", expand=True)

        # Header + Quick-Ask Chips
        top = tk.Frame(card, bg=COLORS["surface"])
        top.pack(fill="x", pady=(0, 6))

        tk.Label(
            top,
            text="💬 Insights Agent Chat",
            font=(FONT_FAMILY, 12, "bold"),
            bg=COLORS["surface"],
            fg=COLORS["text"],
        ).pack(side="left")

        chips = tk.Frame(card, bg=COLORS["surface"])
        chips.pack(fill="x", pady=(0, 6))

        quick_questions = [
            "How long did I sit today?",
            "Weekly summary",
            "Give me an eye tip",
            "Give me a move tip",
        ]
        for q in quick_questions:
            tk.Button(
                chips,
                text=q,
                font=(FONT_FAMILY, 10),
                bg=COLORS["teal_light"],
                fg=COLORS["primary"],
                activebackground="#EDE5D0",
                relief="flat",
                cursor="hand2",
                padx=8,
                pady=3,
                command=lambda text=q: self.send_question(text),
            ).pack(side="left", padx=(0, 6))

        # Chat log
        chat_frame = tk.Frame(card, bg=COLORS["surface"])
        chat_frame.pack(fill="both", expand=True)

        scrollbar = tk.Scrollbar(chat_frame)
        scrollbar.pack(side="right", fill="y")

        self.chat_text = tk.Text(
            chat_frame,
            wrap="word",
            state="disabled",
            font=(FONT_FAMILY, 11),
            bg=COLORS["bg"],
            fg=COLORS["text"],
            relief="flat",
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=10,
            pady=8,
            yscrollcommand=scrollbar.set,
        )
        self.chat_text.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=self.chat_text.yview)

        self.chat_text.tag_configure("user_tag", font=(FONT_FAMILY, 11, "bold"), foreground=COLORS["primary"])
        self.chat_text.tag_configure("bot_tag", font=(FONT_FAMILY, 11, "bold"), foreground=COLORS["teal"])
        self.chat_text.tag_configure("badge_tag", font=(FONT_FAMILY, 10), foreground=COLORS["muted"])
        self.chat_text.tag_configure("body_tag", font=(FONT_FAMILY, 11), foreground=COLORS["text"])

        # Input row
        input_row = tk.Frame(card, bg=COLORS["surface"], pady=6)
        input_row.pack(fill="x")

        self.question_entry = tk.Entry(
            input_row,
            font=(FONT_FAMILY, 12),
            bg="#FFFFFF",
            fg=COLORS["text"],
            relief="flat",
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        self.question_entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        self.question_entry.bind("<Return>", lambda _e: self.send_question())

        self.send_btn = tk.Button(
            input_row,
            text="Send",
            font=(FONT_FAMILY, 11, "bold"),
            bg=COLORS["mint"],
            fg="#FFFFFF",
            activebackground=COLORS["primary_hover"],
            activeforeground="#FFFFFF",
            relief="flat",
            cursor="hand2",
            padx=16,
            pady=6,
            command=self.send_question,
        )
        self.send_btn.pack(side="right")

    # -----------------------------------------------------------------------
    # Stats & Chart Updates
    # -----------------------------------------------------------------------

    def refresh_stats(self):
        stats = database.get_daily_stats()
        mins = stats["sitting_mins"]
        if mins >= 60:
            h, m = divmod(mins, 60)
            sit_str = f"{h}h {m}m" if m else f"{h}h"
        else:
            sit_str = f"{mins}m"

        self.vital_sitting.config(text=sit_str)
        self.vital_eye.config(text=f"{stats['eye_done']} / {stats['eye_total']}")
        self.vital_move.config(text=f"{stats['move_done']} / {stats['move_total']}")
        self.vital_rate.config(text=f"{stats['compliance_pct']}%")

        self._draw_weekly_chart()

    def _draw_weekly_chart(self):
        canvas = self.chart_canvas
        canvas.delete("all")
        w = canvas.winfo_width()
        h = canvas.winfo_height()
        if w < 50:
            w = 680
        if h < 40:
            h = 82

        days = database.get_weekly_stats(7)
        total_week = sum(d["total"] for d in days)
        done_week = sum(d["done"] for d in days)
        self.weekly_summary_lbl.config(
            text=f"({done_week} completed / {total_week} total breaks in last 7 days)"
        )

        max_val = max((d["total"] for d in days), default=1)
        max_val = max(max_val, 1)

        col_w = w / 7
        bar_w = min(36, col_w * 0.45)
        top_pad = 12
        bottom_pad = 20
        usable_h = max(10, h - top_pad - bottom_pad)

        for idx, d in enumerate(days):
            cx = idx * col_w + col_w / 2
            x0 = cx - bar_w / 2
            x1 = cx + bar_w / 2
            y_base = h - bottom_pad

            # Background track
            canvas.create_rectangle(
                x0, top_pad, x1, y_base,
                fill="#E2E8F0", outline="",
            )

            total = d["total"]
            done = d["done"]
            if total > 0:
                total_h = (total / max_val) * usable_h
                done_h = (done / max_val) * usable_h
                # Other (snooze/skip/pending) in champagne gold
                canvas.create_rectangle(
                    x0, y_base - total_h, x1, y_base,
                    fill=COLORS["amber"], outline="",
                )
                # Done in deep indigo
                if done > 0:
                    canvas.create_rectangle(
                        x0, y_base - done_h, x1, y_base,
                        fill=COLORS["primary"], outline="",
                    )
                canvas.create_text(
                    cx, y_base - total_h - 6,
                    text=str(total),
                    font=(FONT_FAMILY, 9, "bold"),
                    fill=COLORS["text"],
                )

            try:
                day_label = datetime.datetime.strptime(d["date"], "%Y-%m-%d").strftime("%a")
            except ValueError:
                day_label = d["date"][-2:]

            is_today = idx == len(days) - 1
            canvas.create_text(
                cx, h - 8,
                text="Today" if is_today else day_label,
                font=(FONT_FAMILY, 10, "bold" if is_today else "normal"),
                fill=COLORS["primary"] if is_today else COLORS["muted"],
            )

    def _schedule_auto_refresh(self):
        self._check_sensor_process()
        self.refresh_stats()
        self.root.after(15000, self._schedule_auto_refresh)

    @staticmethod
    def _fmt_mmss(secs: int) -> str:
        secs = max(0, int(secs))
        m, s = divmod(secs, 60)
        return f"{m:02d}:{s:02d}"

    def _poll_live_timer(self):
        """Update the live capture countdowns every 1 second."""
        running = self.sensor_proc is not None and self.sensor_proc.poll() is None
        status_path = os.path.join(ROOT_DIR, "sensor_status.json")

        data = None
        if running and os.path.exists(status_path):
            try:
                with open(status_path, "r", encoding="utf-8") as fh:
                    parsed = json.load(fh)
                if parsed.get("running"):
                    data = parsed
            except (OSError, json.JSONDecodeError):
                data = None

        if data:
            st = data.get("state", "Working")
            mode_txt = "Test" if data.get("mode") == "test" else "Normal"
            if st == "Working":
                self.live_state_lbl.config(text=f"● Capture: Working ({mode_txt})", fg=COLORS["mint"])
            elif st == "Idle":
                self.live_state_lbl.config(text=f"⏸ Capture: Idle — Paused ({mode_txt})", fg=COLORS["amber"])
            else:
                self.live_state_lbl.config(text=f"☕ Capture: {st} ({mode_txt})", fg=COLORS["muted"])

            self.live_eye_lbl.config(text=f"👁 Eye Break: {self._fmt_mmss(data.get('eye_left_secs', 0))}")
            self.live_move_lbl.config(text=f"🚶 Move Break: {self._fmt_mmss(data.get('move_left_secs', 0))}")

            if data.get("dnd"):
                self.live_dnd_lbl.config(text="🔕 DND: ON", fg=COLORS["amber"])
            else:
                self.live_dnd_lbl.config(text="🔔 DND: OFF", fg=COLORS["muted"])
        else:
            if self.test_mode:
                eye_target, move_target = 60, 180
            else:
                try:
                    eye_target = int(database.get_setting("eye_break_mins", "20")) * 60
                except ValueError:
                    eye_target = 1200
                try:
                    move_target = int(database.get_setting("move_break_mins", "60")) * 60
                except ValueError:
                    move_target = 3600

            if running:
                self.live_state_lbl.config(text="● Capture: Starting...", fg=COLORS["primary"])
            else:
                self.live_state_lbl.config(text="● Capture: Stopped", fg=COLORS["muted"])
            self.live_eye_lbl.config(text=f"👁 Eye Break: {self._fmt_mmss(eye_target)}")
            self.live_move_lbl.config(text=f"🚶 Move Break: {self._fmt_mmss(move_target)}")
            self.live_dnd_lbl.config(text="🔔 DND: OFF", fg=COLORS["muted"])

        self.root.after(1000, self._poll_live_timer)

    # -----------------------------------------------------------------------
    # Actions: Test Notification, Test Popup, Clear, Sensor
    # -----------------------------------------------------------------------

    def _send_test_windows_notification(self, break_type: str):
        label = "move" if break_type == "move" else "eye"
        self.notify_status_lbl.config(
            text=f"Sending {label} Windows notification...", fg=COLORS["primary"]
        )

        def _done(ok: bool, detail: str):
            def _ui():
                if ok:
                    self.notify_status_lbl.config(
                        text=f"✓ Sent {label} via {detail}", fg=COLORS["mint"]
                    )
                else:
                    self.notify_status_lbl.config(
                        text=f"Notification failed: {detail}", fg=COLORS["coral"]
                    )
            self.root.after(0, _ui)

        messages = {
            "eye": (
                "✚ Eye & Body Care Agent",
                "Test Notification: Look 6 metres away for 20 seconds (20-20-20 rule).",
            ),
            "move": (
                "🚶 Eye & Body Care Agent — Move Break",
                "Test Move Notification: Stand up and move around for 5–10 minutes to stretch your body.",
            ),
        }
        title, message = messages[label]
        windows_notifier.send_windows_notification(
            title=title,
            message=message,
            on_done=_done,
        )

    def test_windows_notification(self):
        self._send_test_windows_notification("eye")

    def test_move_windows_notification(self):
        self._send_test_windows_notification("move")

    def _launch_test_popup(self, break_type: str):
        label = "move" if break_type == "move" else "eye"
        messages = {
            "eye": "Test Break Alert: Look ~6 metres away for 20 seconds to relax your eyes.",
            "move": "Test Move Alert: Stand up and move around for 5–10 minutes to stretch your body.",
        }
        break_id = database.log_break(label, response="pending")
        reminder_popup.show_popup(
            label,
            break_id,
            message=messages[label],
            decision="remind_now",
        )
        self.notify_status_lbl.config(
            text=f"✓ {label.capitalize()} popup launched", fg=COLORS["teal"]
        )
        self.root.after(2000, self.refresh_stats)

    def test_break_popup(self):
        self._launch_test_popup("eye")

    def test_move_break_popup(self):
        self._launch_test_popup("move")

    def clear_data(self):
        if messagebox.askyesno(
            "Clear Break Data",
            "Delete all saved break records from the local database?",
        ):
            database.clear_all_breaks()
            self.refresh_stats()
            self.notify_status_lbl.config(text="✓ Break records cleared", fg=COLORS["muted"])

    def toggle_sensor(self):
        if self.sensor_proc and self.sensor_proc.poll() is None:
            self.sensor_proc.terminate()
            self.sensor_proc = None
            self._update_sensor_badge(False)
            return

        sensor_path = os.path.join(ROOT_DIR, "core", "activity_sensor.py")
        mode_flag = "--test" if self.test_mode else "--normal"
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self.sensor_proc = subprocess.Popen(
                [sys.executable, sensor_path, mode_flag],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creation_flags,
            )
            self._update_sensor_badge(True)
        except Exception as exc:
            messagebox.showerror("Sensor Error", f"Could not start activity_sensor.py:\n{exc}")

    def _mode_label(self) -> str:
        return "⏱ Mode: Test (1m/3m)" if self.test_mode else "⏱ Mode: Normal (20m/60m)"

    def toggle_mode(self):
        self.test_mode = not self.test_mode
        database.set_setting("test_mode", "true" if self.test_mode else "false")
        self.mode_btn.config(
            text=self._mode_label(),
            bg=COLORS["amber_bg"] if self.test_mode else COLORS["teal_light"],
            fg=COLORS["amber"] if self.test_mode else COLORS["teal"],
        )
        was_running = self.sensor_proc is not None and self.sensor_proc.poll() is None
        if was_running:
            self.sensor_proc.terminate()
            self.sensor_proc = None
            self.toggle_sensor()
            self.notify_status_lbl.config(
                text=f"✓ Switched to {'Test' if self.test_mode else 'Normal'} Mode (sensor restarted)",
                fg=COLORS["teal"],
            )
        else:
            self.notify_status_lbl.config(
                text=f"✓ Switched to {'Test' if self.test_mode else 'Normal'} Mode",
                fg=COLORS["teal"],
            )

    def _check_sensor_process(self):
        running = self.sensor_proc is not None and self.sensor_proc.poll() is None
        self._update_sensor_badge(running)

    def _update_sensor_badge(self, running: bool):
        if running:
            self.sensor_status_lbl.config(
                text="● Sensor: Running", bg=COLORS["mint_bg"], fg=COLORS["mint"]
            )
            self.sensor_btn.config(text="■ Stop Sensor", bg=COLORS["coral"], activebackground="#B91C1C")
        else:
            self.sensor_status_lbl.config(
                text="● Sensor: Stopped", bg=COLORS["coral_bg"], fg=COLORS["coral"]
            )
            self.sensor_btn.config(text="▶ Start Sensor", bg=COLORS["mint"], activebackground=COLORS["primary_hover"])

    # -----------------------------------------------------------------------
    # Chat Helpers
    # -----------------------------------------------------------------------

    def send_question(self, preset_text: str = None):
        if self._is_asking:
            return
        question = (preset_text if preset_text is not None else self.question_entry.get()).strip()
        if not question:
            return

        if preset_text is None:
            self.question_entry.delete(0, "end")

        self._append_user_message(question)
        self._is_asking = True
        self.send_btn.config(state="disabled", text="...")

        def _worker():
            result = care_coach_agent.ask_question(question)
            self.root.after(0, lambda: self._on_answer(result))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_answer(self, result: dict):
        self._is_asking = False
        self.send_btn.config(state="normal", text="Send")
        self._append_bot_message(result.get("answer", ""), source=result.get("source", "local"))
        self.refresh_stats()

    def _append_user_message(self, text: str):
        self.chat_text.config(state="normal")
        self.chat_text.insert("end", "You: ", "user_tag")
        self.chat_text.insert("end", f"{text}\n\n", "body_tag")
        self.chat_text.see("end")
        self.chat_text.config(state="disabled")

    def _append_bot_message(self, text: str, source: str = "local"):
        self.chat_text.config(state="normal")
        self.chat_text.insert("end", "Insights Agent ", "bot_tag")
        self.chat_text.insert("end", f"({source}):\n", "badge_tag")
        self.chat_text.insert("end", f"{text}\n\n", "body_tag")
        self.chat_text.see("end")
        self.chat_text.config(state="disabled")

    def _on_close(self):
        if self.sensor_proc and self.sensor_proc.poll() is None:
            self.sensor_proc.terminate()
        self.root.destroy()


def main():
    root = tk.Tk()
    CareDashboardApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
