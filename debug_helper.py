import tkinter as tk
from tkinter import font
import os
import sys
import keyboard
import time
import re
from datetime import datetime

# === 配置 ===
LOG_FILE = "logDir/C1/INIT_NONE.txt.1"
SHORTCUT = "ctrl+alt+l"
BG_ALPHA = 0.3
FONT_FAMILY = "Consolas"
FONT_SIZE = 16

# === 全局状态 ===
root = None
text_widget = None
visible = False
log_lines = []
timestamps = []
current_line_index = 0  # 当前回放位置
playback_paused = False  # 是否暂停回放
scroll_job = None
manual_override = False  # 用户是否手动滚动过

TIMESTAMP_RE = re.compile(r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3})')


def parse_timestamp(line):
    match = TIMESTAMP_RE.match(line)
    if match:
        try:
            dt = datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S,%f")
            return dt.timestamp()
        except:
            pass
    return None


def load_log():
    global log_lines, timestamps, current_line_index
    if not os.path.exists(LOG_FILE):
        log_lines = [f"[日志文件未找到: {LOG_FILE}]"]
        timestamps = [time.time()]
    else:
        try:
            with open(LOG_FILE, "r", encoding="GBK") as f:
                lines = f.readlines()
        except Exception as e:
            log_lines = [f"[读取错误: {e}]"]
            timestamps = [time.time()]
            return

        log_lines = lines
        timestamps = []
        for line in lines:
            ts = parse_timestamp(line)
            if ts is None:
                ts = timestamps[-1] + 0.001 if timestamps else time.time()
            timestamps.append(ts)

    current_line_index = 0  # 重置回放位置


def on_mouse_wheel(event):
    """用户手动滚动，暂停回放"""
    global manual_override, playback_paused
    manual_override = True
    playback_paused = True
    cancel_scroll_job()


def start_playback():
    global current_line_index, playback_paused, manual_override
    current_line_index = 0
    playback_paused = False
    manual_override = False
    schedule_next_step()


def schedule_next_step():
    global scroll_job, current_line_index
    if not visible or playback_paused or manual_override or not text_widget:
        scroll_job = None
        return

    if current_line_index >= len(log_lines):
        return  # 播放完毕

    # 滚动到当前行（让其可见）
    text_widget.yview(current_line_index)
    # 可选：居中显示
    text_widget.yview_scroll(-5, "units")

    # 计算等到下一行的时间
    if current_line_index + 1 < len(timestamps):
        delta = timestamps[current_line_index + 1] - timestamps[current_line_index]
        delay_ms = max(100, int(delta * 1000))  # 至少100ms
    else:
        delay_ms = 1000  # 最后一行每秒刷一次

    current_line_index += 1
    scroll_job = root.after(delay_ms, schedule_next_step)


def cancel_scroll_job():
    global scroll_job
    if scroll_job:
        root.after_cancel(scroll_job)
        scroll_job = None


def toggle_overlay():
    global visible
    visible = not visible
    if visible:
        if root is None:
            create_overlay_window()
        root.deiconify()
        root.lift()
        root.attributes("-topmost", True)
        start_playback()  # 每次显示都从头开始回放
    else:
        cancel_scroll_job()
        if root:
            root.withdraw()


def create_overlay_window():
    global root, text_widget
    root = tk.Tk()
    root.title("Log Playback")
    screen_width = root.winfo_screenwidth()
    root.geometry(f"{screen_width}x200+0+0")
    root.overrideredirect(True)
    root.attributes("-alpha", BG_ALPHA)
    root.attributes("-topmost", True)
    root.config(bg="black")

    custom_font = font.Font(family=FONT_FAMILY, size=FONT_SIZE)
    text_widget = tk.Text(
        root,
        bg="black",
        fg="white",
        font=custom_font,
        wrap="none",
        state="disabled",
        borderwidth=0,
        highlightthickness=0
    )
    text_widget.pack(fill="both", expand=True)

    load_log()
    text_widget.config(state="normal")
    text_widget.insert("1.0", "".join(log_lines))
    text_widget.config(state="disabled")

    # 绑定滚轮
    text_widget.bind("<MouseWheel>", on_mouse_wheel)  # Windows
    text_widget.bind("<Button-4>", on_mouse_wheel)  # Linux up
    text_widget.bind("<Button-5>", on_mouse_wheel)  # Linux down

    root.bind("<Button-1>", lambda e: toggle_overlay())


def main():
    global root
    create_overlay_window()
    root.withdraw()

    try:
        keyboard.add_hotkey(SHORTCUT, toggle_overlay)
    except Exception as e:
        print(f"⚠️ 请以管理员身份运行: {e}")
        sys.exit(1)

    print(f"✅ 启动成功！按 {SHORTCUT} 切换。日志将按时间间隔自动回放。")
    root.mainloop()


if __name__ == "__main__":
    main()
