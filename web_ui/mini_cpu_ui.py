import tkinter as tk
import threading
import queue
import time

class MiniCPUUI:
    """
    极简 CPU 模式专属 UI
    - 使用 Tkinter 编写，内存占用极小，无需浏览器内核。
    - 静态纯黑背景，无边框，可置顶拖动。
    - 支持状态: READY, RECORDING, PROCESSING, QUEUED
    """
    def __init__(self):
        self.root = None
        self.status_label = None
        self.msg_queue = queue.Queue()
        self.is_recording = False
        self.processing_count = 0
        
        # 启动 UI 线程
        self.thread = threading.Thread(target=self._run_ui, daemon=True)
        self.thread.start()
        
        # 等待 UI 初始化完成
        while self.status_label is None:
            time.sleep(0.05)

    def _run_ui(self):
        self.root = tk.Tk()
        self.root.overrideredirect(True) # 无边框
        self.root.attributes("-topmost", True) # 置顶
        self.root.configure(bg="black")
        
        # 初始大小和位置 (右下角附近)
        window_width = 160
        window_height = 40
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = screen_width - window_width - 20
        y = screen_height - window_height - 60
        self.root.geometry(f"{window_width}x{window_height}+{x}+{y}")
        
        # UI 元素
        self.status_label = tk.Label(
            self.root, 
            text="READY", 
            fg="#00FF00", # 默认绿色
            bg="black", 
            font=("Consolas", 12, "bold")
        )
        self.status_label.pack(expand=True, fill=tk.BOTH)

        # 拖动逻辑
        def start_move(event):
            self.root.x = event.x
            self.root.y = event.y

        def stop_move(event):
            self.root.x = None
            self.root.y = None

        def do_move(event):
            deltax = event.x - self.root.x
            deltay = event.y - self.root.y
            x = self.root.winfo_x() + deltax
            y = self.root.winfo_y() + deltay
            self.root.geometry(f"+{x}+{y}")

        self.root.bind("<ButtonPress-1>", start_move)
        self.root.bind("<ButtonRelease-1>", stop_move)
        self.root.bind("<B1-Motion>", do_move)

        # 定时检查队列消息
        self._check_queue()
        self.root.mainloop()

    def _check_queue(self):
        try:
            while True:
                msg = self.msg_queue.get_nowait()
                if msg['type'] == 'recording':
                    self.is_recording = msg['value']
                elif msg['type'] == 'processing':
                    # 增减处理任务数
                    if msg['value'] == -9999:
                        self.processing_count = 0
                    else:
                        self.processing_count += msg['value']
                        if self.processing_count < 0:
                            self.processing_count = 0
                
                self._update_display()
        except queue.Empty:
            pass
        finally:
            self.root.after(100, self._check_queue)

    def _update_display(self):
        if not self.status_label:
            return
        # 状态优先级: 正在录音(且有排队) > 正在录音 > 正在处理 > 空闲
        if self.is_recording:
            if self.processing_count > 0:
                self.status_label.config(text=f"REC | PROC({self.processing_count})", fg="#FF4500") # 橙红色
            else:
                self.status_label.config(text="RECORDING", fg="#FF0000") # 纯红
        else:
            if self.processing_count > 0:
                self.status_label.config(text=f"PROCESSING({self.processing_count})", fg="#00BFFF") # 深空蓝
            else:
                self.status_label.config(text="READY", fg="#00FF00") # 绿色

    def set_recording(self, is_recording: bool):
        """外部调用：设置是否正在录音"""
        self.msg_queue.put({'type': 'recording', 'value': is_recording})

    def force_clear_processing(self):
        """强制清理处理中任务（应对超时或引擎崩溃）"""
        self.msg_queue.put({'type': 'processing', 'value': -9999})

    def add_processing_task(self):
        """外部调用：新增一个后台处理任务"""
        self.msg_queue.put({'type': 'processing', 'value': 1})

    def finish_processing_task(self):
        """外部调用：完成一个后台处理任务"""
        self.msg_queue.put({'type': 'processing', 'value': -1})

# 供外部单例导入使用
mini_ui = None

def get_mini_ui():
    global mini_ui
    if mini_ui is None:
        mini_ui = MiniCPUUI()
    return mini_ui
