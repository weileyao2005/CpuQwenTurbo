import os
import sys

def p(msg):
    print(msg)
    sys.stdout.flush()

p("HELLO WORLD FROM TOP OF SCRIPT")
import time
import threading
import numpy as np
from scipy.io import wavfile

p("Imported basic libs")
# --- MOCK SOUNDDEVICE ---
import sounddevice as sd
p("Imported sd")

class MockInputStream:
    def __init__(self, samplerate, channels, callback, dtype):
        self.samplerate = samplerate
        self.channels = channels
        self.callback = callback
        self.dtype = dtype
        self.active = False
        self.audio_data = None
        self.audio_idx = 0
        self.thread = None
        self._stop_event = threading.Event()
        
    def start(self):
        self.active = True
        self._stop_event.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        
    def stop(self):
        self.active = False
        self._stop_event.set()
        
    def _run(self):
        chunk_size = int(self.samplerate * 0.1) # 100ms
        while not self._stop_event.is_set():
            if self.active:
                if self.audio_data is not None and self.audio_idx < len(self.audio_data):
                    end = min(self.audio_idx + chunk_size, len(self.audio_data))
                    chunk = self.audio_data[self.audio_idx:end]
                    self.audio_idx = end
                    if len(chunk) < chunk_size:
                        pad = np.zeros(chunk_size - len(chunk), dtype=self.dtype)
                        chunk = np.concatenate([chunk, pad])
                else:
                    chunk = np.zeros(chunk_size, dtype=self.dtype)
                    
                chunk = chunk.reshape(-1, 1)
                try:
                    self.callback(chunk, chunk_size, None, None)
                except Exception as e:
                    pass
            time.sleep(0.1)

MockInputStream_instance = None
def mock_stream(*args, **kwargs):
    global MockInputStream_instance
    MockInputStream_instance = MockInputStream(*args, **kwargs)
    return MockInputStream_instance

sd.InputStream = mock_stream
p("Mocked sd.InputStream")
# --- PREPARE AUDIO FILES ---
def load_audio(path):
    sr, audio = wavfile.read(path)
    if audio.ndim > 1: audio = audio[:, 0]
    return audio.astype(np.int16), sr

p("Loading audio...")
jfk_audio, sr = load_audio("qwen-asr/samples/jfk.wav")
test_audio, sr = load_audio("test_audio_short.wav")
p("Loaded audio")

def inject_audio(audio_data):
    MockInputStream_instance.audio_data = audio_data
    MockInputStream_instance.audio_idx = 0

p("About to import main")
# --- IMPORT MAIN ---
# We need to run main.main() in a background thread so we can control it.
import main
p("Imported main")

p("Starting background thread...")
# --- RUN EXPERIMENT IN BG ---
def run_experiment():
    p(">>> 等待 C 引擎热启动...")
    while not getattr(main, 'c_engine_ready', False):
        time.sleep(0.5)
    p(">>> C 引擎已就绪！")

    def press_ctrl_r():
        main.ui_cmd_queue.put('ctrl_r_press')

    def wait_for_queue_empty():
        time.sleep(1)
        while not main.processing_queue.empty() or len(main.task_start_times) > 0:
            time.sleep(0.5)
        time.sleep(1)

    p("\n" + "="*50)
    p("=== 实验 1: 单次输入 (JFK) ===")
    p("="*50)
    inject_audio(jfk_audio)
    press_ctrl_r()
    time.sleep(len(jfk_audio) / sr + 0.2)
    press_ctrl_r()
    wait_for_queue_empty()
    p("--- 实验 1 结束 ---")

    p("\n" + "="*50)
    p("=== 实验 2: 两次并发输入 (JFK + Test Audio) ===")
    p("="*50)
    inject_audio(jfk_audio)
    press_ctrl_r()
    time.sleep(len(jfk_audio) / sr + 0.2)
    press_ctrl_r()

    p(">>> (并发) 立即录制第二句...")
    inject_audio(test_audio)
    press_ctrl_r()
    time.sleep(len(test_audio) / sr + 0.2)
    press_ctrl_r()

    wait_for_queue_empty()
    p("--- 实验 2 结束 ---")

    p("\n" + "="*50)
    p("=== 实验 3: 三次连续输入 (JFK + Test + JFK) ===")
    p("="*50)
    inject_audio(jfk_audio)
    press_ctrl_r()
    time.sleep(len(jfk_audio) / sr + 0.2)
    press_ctrl_r()

    inject_audio(test_audio)
    press_ctrl_r()
    time.sleep(len(test_audio) / sr + 0.2)
    press_ctrl_r()

    inject_audio(jfk_audio)
    press_ctrl_r()
    time.sleep(len(jfk_audio) / sr + 0.2)
    press_ctrl_r()

    wait_for_queue_empty()
    p("--- 实验 3 结束 ---")

    p("\n>>> 所有实验圆满完成！退出程序...")
    main.stop_c_engine()
    os._exit(0)

threading.Thread(target=run_experiment, daemon=True).start()

p(">>> 启动 main.py 主循环...")
try:
    main.main()
except Exception as e:
    p(">>> ERROR: " + str(e))
    import traceback
    traceback.print_exc()

