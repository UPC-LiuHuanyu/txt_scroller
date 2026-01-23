import tkinter as tk
from tkinter import font
import os
import sys
import keyboard
import time
import re
from datetime import datetime

# === 配置 ===
LOG_FILE = "INIT_NONE.txt.4"
SHORTCUT = "ctrl+alt+l"
BG_ALPHA = 0.3
FONT_FAMILY = "Consolas"
FONT_SIZE = 16
RESUME_DELAY_MS = 1000

# === 全局状态 ===
root = None
text_widget = None
visible = False
log_lines = []
timestamps = []

# ⭐ 关键：这两个变量在整个程序生命周期内只初始化一次
playback_start_real_time = None  # 现实时间起点（首次显示时设）
log_start_timestamp = None  # 日志时间起点（首次显示时设）
scroll_job = None
resume_job = None
has_playback_started = False  # 是否已经启动过回放
auto_play_paused = False  # ← 新增：是否暂停自动播放


def parse_timestamp(line):
    match = re.match(r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3})', line)
    if match:
        try:
            dt = datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S,%f")
            return dt.timestamp()
        except ValueError:
            pass
    return None


def load_log():
    global log_lines, timestamps, log_start_timestamp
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


def get_visible_line_index():
    if not text_widget:
        return 0
    try:
        first_visible = text_widget.index("@0,0")
        line_num = int(first_visible.split('.')[0]) - 1
        return max(0, min(line_num, len(log_lines) - 1))
    except:
        return 0


def on_mouse_wheel(event):
    global scroll_job, resume_job

    # 取消自动回放和恢复计划
    if scroll_job:
        root.after_cancel(scroll_job)
        scroll_job = None
    if resume_job:
        root.after_cancel(resume_job)
        resume_job = None

    # 检查是否按住了 Ctrl（Windows/Linux 通用）
    ctrl_pressed = (event.state & 4) != 0

    if ctrl_pressed and timestamps:
        # 快速滚动：3% 的总行数
        total_lines = len(timestamps)
        step = max(1, int(total_lines * 0.03))  # 至少 1 行

        # 获取当前可视行（作为基准）
        current_line = get_visible_line_index()

        # 计算新位置
        if event.num == 5 or event.delta < 0:  # 向下滚（Linux event.num=5, Windows delta<0）
            new_line = min(current_line + step, total_lines - 1)
        else:  # 向上滚
            new_line = max(current_line - step, 0)

        # 直接跳转
        text_widget.yview(new_line)
        text_widget.yview_scroll(-5, "units")  # 居中

        # 触发自动恢复（因为这是主动快进/快退）

    # 非 Ctrl 滚动：走原来的逻辑（暂停 + 1秒后恢复）
    resume_job = root.after(RESUME_DELAY_MS, resume_playback_from_current_view)


def resume_playback_from_current_view():
    global playback_start_real_time, log_start_timestamp, resume_job, has_playback_started
    resume_job = None
    if not visible or not timestamps:
        return

    current_line = get_visible_line_index()
    # 以当前行为新起点，但保持“连续性”：更新时间锚点
    now = time.time()
    new_log_time = timestamps[current_line]
    # 保持时间差一致：现实时间流逝 = 日志时间流逝
    playback_start_real_time = now
    log_start_timestamp = new_log_time
    has_playback_started = True
    schedule_realtime_update()


def schedule_realtime_update():
    global scroll_job, playback_start_real_time, log_start_timestamp, has_playback_started

    if not visible or not text_widget or not timestamps or auto_play_paused:
        scroll_job = None
        return

    # 安全兜底：确保时间锚点已初始化
    if playback_start_real_time is None or log_start_timestamp is None:
        playback_start_real_time = time.time()
        log_start_timestamp = timestamps[0]
        has_playback_started = True

    elapsed_real = time.time() - playback_start_real_time
    target_log_time = log_start_timestamp + elapsed_real

    current_index = 0
    for i, ts in enumerate(timestamps):
        if ts <= target_log_time:
            current_index = i
        else:
            break

    text_widget.yview(current_index)
    text_widget.yview_scroll(-5, "units")

    scroll_job = root.after(100, schedule_realtime_update)  # ← 注意：函数名，不加 ()


def cancel_all_jobs():
    global scroll_job, resume_job
    if scroll_job:
        root.after_cancel(scroll_job)
        scroll_job = None
    if resume_job:
        root.after_cancel(resume_job)
        resume_job = None


def toggle_overlay():
    global visible, has_playback_started
    visible = not visible
    if visible:
        if root is None:
            create_overlay_window()
        root.deiconify()
        root.lift()
        root.attributes("-topmost", True)

        # ⭐⭐⭐ 关键：只在第一次显示时初始化时间锚点
        if not has_playback_started:
            if timestamps:
                playback_start_real_time = time.time()
                log_start_timestamp = timestamps[0]
                has_playback_started = True
            else:
                return

        # 无论是首次还是再次显示，都恢复自动回放
        schedule_realtime_update()
    else:
        # 隐藏时只取消任务，但保留时间状态
        cancel_all_jobs()
        if root:
            root.withdraw()

def toggle_auto_play(event=None):
    global auto_play_paused, scroll_job
    auto_play_paused = not auto_play_paused

    if auto_play_paused:
        if scroll_job:
            root.after_cancel(scroll_job)
            scroll_job = None
    else:
        if visible and timestamps:
            schedule_realtime_update()

def create_overlay_window():
    global root, text_widget
    root = tk.Tk()
    root.title("Log Playback (Persistent Time)")
    screen_width = root.winfo_screenwidth()
    root.geometry(f"{screen_width}x600+0+0")  # ← 高度在这里改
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

    text_widget.bind("<MouseWheel>", on_mouse_wheel)
    text_widget.bind("<Button-4>", on_mouse_wheel)
    text_widget.bind("<Button-5>", on_mouse_wheel)
    text_widget.bind("<Button-2>", toggle_auto_play)      # ← 中键暂停/恢复
    root.bind("<Button-1>", lambda e: toggle_overlay())


def main():
    global root
    create_overlay_window()
    root.withdraw()

    try:
        keyboard.add_hotkey(SHORTCUT, toggle_overlay)
    except Exception as e:
        print(f"⚠️ 请以管理员身份运行: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"✅ 启动成功！按 {SHORTCUT} 切换。")
    print("   - 首次显示从日志开头开始")
    print("   - 隐藏后再显示，继续从时间流中断处播放")
    print("   - 滚动后停 1 秒，从当前位置继续")
    root.mainloop()


if __name__ == "__main__":
    main()
