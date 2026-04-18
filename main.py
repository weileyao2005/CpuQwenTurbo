import traceback
import os
import json
import time
import threading
import queue
import numpy as np
import sounddevice as sd
from scipy.io.wavfile import write, read
from scipy import signal
import winsound
import pyperclip
import keyboard
import ctypes
from pynput import keyboard as pynput_keyboard
import webview
import torch

# --- 1. 路径与环境设置 ---
project_root = os.path.dirname(os.path.abspath(__file__))
cache_dir = os.path.join(project_root, ".model_cache")
os.environ['HF_HOME'] = cache_dir
os.environ['MODELSCOPE_CACHE'] = cache_dir
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.environ["WEBVIEW2_DEFAULT_BACKGROUND_COLOR"] = "00000000"

# 引入极简 CPU UI 模块
from web_ui.mini_cpu_ui import get_mini_ui

# --- 2. 参数配置 ---
SAMPLERATE = 16000
QWEN3_MODEL_ID = "Qwen/Qwen3-ASR-0.6B"
CPU_MODE = True  # 是否启用 C 语言版本的极简 CPU 模式
USE_STREAMING = False  # 是否在 CPU 模式下使用异步流式处理 (边说边算)
USE_SERVER_MODE = True # 是否启用常驻内存模式，消除冷启动时间

# --- 全局变量 ---
whisper_model = None  # 复用旧名，实际上是 Qwen3 模型
is_recording = False
c_engine_process = None  # 常驻 C 引擎进程对象
c_engine_ready = False   # 标志：C 引擎是否已完成热启动

audio_queue = queue.Queue()
processing_queue = queue.Queue()
paste_queue = queue.Queue()

stream = None
ui = None
window = None
ui_cmd_queue = queue.Queue()

# 常开录音流相关变量
background_stream = None
audio_ring_buffer = None
RING_BUFFER_SECONDS = 0.5  # 保留0.5秒的预录音
buffer_index = 0
buffer_lock = threading.Lock()

# 自动停止相关全局变量
last_active_time = 0.0
SILENCE_THRESHOLD = 500  # RMS 阈值 (int16)
AUTO_STOP_SECONDS = 20.0 # 自动停止秒数

# --- 3. 视觉监控模块 ---
monitor_instance = None

class Api:
    def clear_monitor_alerts(self):
        global monitor_instance
        if monitor_instance:
            monitor_instance.clear_alerts()

    def get_monitor_status(self):
        """获取监控状态供前端轮询显示"""
        global monitor_instance
        if monitor_instance:
            return monitor_instance.get_status()
        return None

# --- 4. 核心工具函数 ---

def cleanup_temp_files():
    """清理遗留的临时录音文件"""
    print("正在清理临时录音文件...")
    import glob
    try:
        files = glob.glob(os.path.join(project_root, "temp_*.wav"))
        for f in files:
            try:
                os.remove(f)
            except Exception:
                pass
        if files:
            print(f"清理完成，共删除 {len(files)} 个文件。")
    except Exception as e:
        print(f"清理文件出错: {e}")

def play_sound(kind: str):
    def _play():
        try:
            if kind == 'start':
                winsound.Beep(600, 80)
            elif kind == 'stop':
                winsound.Beep(800, 80)
            elif kind == 'success':
                winsound.Beep(1200, 100)
            elif kind == 'error':
                winsound.Beep(200, 200)
            elif kind == 'queued':
                winsound.Beep(400, 50)
        except Exception:
            pass
    # 使用独立线程播放声音，避免阻塞主线程（特别是修复录音启动延迟）
    threading.Thread(target=_play, daemon=True).start()

def _send_ctrl_keys(seq: str):
    try:
        if seq == 'A':
            keyboard.send('ctrl+a')
        elif seq == 'C':
            keyboard.send('ctrl+c')
        elif seq == 'V':
            keyboard.send('ctrl+v')
        elif seq == 'Z':
            keyboard.send('ctrl+z')
    except Exception:
        pass

def paste_worker_thread():
    """独立处理粘贴任务的线程，防止全局剪贴板竞争和按键重叠"""
    while True:
        try:
            text = paste_queue.get()
            if text:
                # 留出一点安全时间让之前的粘贴或键盘动作完成
                time.sleep(0.1)
                try:
                    pyperclip.copy(text)
                    time.sleep(0.05) # 确保剪贴板已写入
                    _send_ctrl_keys('V')
                    time.sleep(0.05) # 确保目标程序已接收
                except Exception as e:
                    print(f"[粘贴错误] {e}")
            paste_queue.task_done()
        except Exception as e:
            print(f"[Paste Thread Error] {e}")
            time.sleep(0.1)

threading.Thread(target=paste_worker_thread, daemon=True).start()

def _send_enter_bypass():
    """发送一个纯净的回车，绕过可能的热键拦截"""
    try:
        keyboard.send('enter')
    except Exception as e:
        print(f"发送回车失败: {e}")
    finally:
        time.sleep(0.05)

def apply_high_pass_filter(audio_data, cutoff=80, fs=16000, order=5):
    if audio_data.ndim > 1: audio_data = audio_data.flatten()
    n_samples = len(audio_data)
    padlen = 3 * order + 5
    if n_samples <= padlen: return audio_data.astype(np.int16)
    try:
        nyquist = 0.5 * fs
        normal_cutoff = cutoff / nyquist
        b, a = signal.butter(order, normal_cutoff, btype='high', analog=False)
        safe_padlen = min(padlen, n_samples - 1)
        return signal.filtfilt(b, a, audio_data, padlen=safe_padlen).astype(np.int16)
    except Exception:
        return audio_data.astype(np.int16)

# --- 5. 模型加载与推理 ---

def load_qwen3():
    """加载 Qwen3-ASR 模型"""
    global whisper_model
    try:
        print(f'正在加载 Qwen3-ASR 模型 ({QWEN3_MODEL_ID})...')
        from qwen_asr import Qwen3ASRModel
        model = Qwen3ASRModel.from_pretrained(
            QWEN3_MODEL_ID, 
            dtype=torch.float16, 
            device_map="cuda:0"
        )
        whisper_model = model
        print('[SUCCESS] Qwen3-ASR 加载完毕。')
        if ui: ui.root.after(0, lambda: ui.set_current_model("qwen3"))
    except Exception as e:
        print(f"[严重错误] Qwen3-ASR 加载失败: {e}。")
        traceback.print_exc()

def run_qwen3_inference(model, audio_path):
    """Qwen3-ASR 推理"""
    try:
        results = model.transcribe(audio=audio_path)
        if results and len(results) > 0:
            return results[0].text.strip()
        return ""
    except Exception as e:
        print(f"[Qwen3 Inference Error] {e}")
        return ""

def get_wsl_paths():
    import glob
    snapshot_pattern = os.path.join(cache_dir, "hub", "models--Qwen--Qwen3-ASR-0.6B", "snapshots", "*")
    snapshot_dirs = glob.glob(snapshot_pattern)
    if not snapshot_dirs:
        return None, None
    
    win_model_dir = snapshot_dirs[0]
    
    def to_wsl_path(win_path):
        win_path = os.path.abspath(win_path).replace('\\', '/')
        if win_path[1] == ':':
            drive = win_path[0].lower()
            return f"/mnt/{drive}{win_path[2:]}"
        return win_path
    
    wsl_model_dir = to_wsl_path(win_model_dir)
    wsl_bin_path = to_wsl_path(os.path.join(project_root, "qwen-asr", "qwen_asr"))
    return wsl_model_dir, wsl_bin_path

def to_wsl_path(win_path):
    win_path = os.path.abspath(win_path).replace('\\', '/')
    if win_path[1] == ':':
        drive = win_path[0].lower()
        return f"/mnt/{drive}{win_path[2:]}"
    return win_path

def start_c_engine(wsl_model_dir, wsl_bin_path):
    """启动常驻 C 引擎进程"""
    global c_engine_process
    if c_engine_process is not None and c_engine_process.poll() is None:
        return

    import subprocess
    
    if USE_STREAMING:
        cmd = [
            "wsl",
            wsl_bin_path,
            "-d", wsl_model_dir,
            "--server", 
            # 移除 "--stream" 参数。因为 --stream 在 C 引擎底层是“无限麦克风”模式，
            # 它会跨任务保留 rolling history buffer 和 KV cache，导致严重的上下文泄漏和幻觉。
            # server 模式要求每个任务都是绝对独立的。
            "-t", "12",  # 7900X 下流式模式测试出 12 线程最佳
            "--skip-silence", # 跳过静音段，加速处理
            "--enc-window-sec", "8", # 默认编码器注意力窗口 8 秒
            "--past-text", "no", # 强制关闭上下文延续，解决 server 模式下识别结果串扰与幻觉
            "--silent"
        ]
    else:
        cmd = [
            "wsl",
            wsl_bin_path,
            "-d", wsl_model_dir,
            "--server",
            "-t", "4",  # 7900X 下离线模式测试出 4 线程最佳
            "--skip-silence", # 跳过长静音段，避免无用计算
            "--enc-window-sec", "4", # 根据基准测试，4秒是速度(18.7s)与准确性的最佳甜点
            "--past-text", "no", # 强制关闭上下文延续，解决 server 模式下识别结果串扰与幻觉
            "--silent"
        ]
        
    print(f"[C Engine] 启动常驻进程: {' '.join(cmd)}")
    startupinfo = None
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        
    c_engine_process = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=0,  # 二进制无缓冲模式
        startupinfo=startupinfo
    )

def stop_c_engine():
    """停止常驻 C 引擎进程"""
    global c_engine_process
    if c_engine_process:
        try:
            c_engine_process.stdin.close()
            c_engine_process.terminate()
            c_engine_process.wait(timeout=2)
        except Exception:
            c_engine_process.kill()
        finally:
            c_engine_process = None

import atexit
atexit.register(stop_c_engine)

def preheat_c_engine():
    """预热常驻 C 引擎（将模型读入内存），避免首次推理等待"""
    if CPU_MODE and USE_SERVER_MODE:
        paths = get_wsl_paths()
        if paths and paths[0]:
            print("[CPU_MODE] 正在预热常驻 C 引擎 (加载模型权重到内存)...")
            start_c_engine(paths[0], paths[1])

task_start_times = {}

def run_c_engine_inference(audio_path):
    """通过 WSL 调用 C 语言极简推理引擎（用于非 server 模式）"""
    import subprocess
    
    paths = get_wsl_paths()
    if not paths or not paths[0]:
        print("[错误] 未找到 Qwen3-ASR-0.6B 模型缓存文件，请确保 Python 环境中已下载过。")
        return ""
    wsl_model_dir, wsl_bin_path = paths
    wsl_audio_path = to_wsl_path(audio_path)
    
    mode_name = "异步流式" if USE_STREAMING else "离线全量"
    
    if USE_STREAMING:
        cmd = [
            "wsl",
            wsl_bin_path,
            "-d", wsl_model_dir,
            "--stdin", "--stream",
            "-t", "12",  # 7900X 下流式模式测试出 12 线程最佳
            "--skip-silence", # 跳过静音段，加速处理
            "--enc-window-sec", "8", # 默认编码器注意力窗口 8 秒
            "--silent"
        ]
        # 流式模式下，必须通过 stdin 把音频文件塞进去
        stdin_file = open(audio_path, 'rb')
    else:
        cmd = [
            "wsl",
            wsl_bin_path,
            "-d", wsl_model_dir,
            "-i", wsl_audio_path,
            "-t", "4",  # 7900X 下离线模式测试出 4 线程最佳
            "--skip-silence", # 跳过长静音段，避免无用计算
            "--enc-window-sec", "4", # 根据基准测试，4秒是速度(18.7s)与准确性的最佳甜点
            "--silent"
        ]
        stdin_file = None
    
    print(f"[CPU_MODE] 正在调用 C 引擎进行推理 ({mode_name})...")
    try:
        # 执行 C 引擎推理并捕获标准输出
        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            
        result = subprocess.run(
            cmd, 
            stdin=stdin_file,
            capture_output=True, 
            text=True, 
            encoding='utf-8', 
            errors='ignore',
            check=True,
            startupinfo=startupinfo
        )
        if stdin_file:
            stdin_file.close()
        lines = result.stdout.replace('\x00', '').strip().splitlines()
        filtered_lines = [line for line in lines if not line.strip().startswith("wsl:")]
        text = " ".join(filtered_lines).strip()
        return " ".join(text.split())
    except subprocess.CalledProcessError as e:
        print(f"[C Engine Error] 进程返回非零错误码: {e.returncode}\n错误输出: {e.stderr}")
        return ""
    except Exception as e:
        print(f"[C Engine Error] 发生异常: {e}")
        return ""

# --- 6. 音频回调与消费者线程 ---

def audio_callback(indata, frames, time_info, status):
    global last_active_time, audio_ring_buffer, buffer_index
    if status:
        pass
    try:
        rms = np.sqrt(np.mean(indata.astype(np.float64)**2))
        now = time.time()
        
        # 写入环形缓冲区 (常驻录音流)
        if audio_ring_buffer is not None:
            with buffer_lock:
                n_frames = indata.shape[0]
                capacity = audio_ring_buffer.shape[0]
                if n_frames <= capacity:
                    end_idx = buffer_index + n_frames
                    if end_idx <= capacity:
                        audio_ring_buffer[buffer_index:end_idx] = indata[:, 0]
                    else:
                        overflow = end_idx - capacity
                        audio_ring_buffer[buffer_index:capacity] = indata[:n_frames-overflow, 0]
                        audio_ring_buffer[0:overflow] = indata[n_frames-overflow:, 0]
                    buffer_index = end_idx % capacity

        if rms > SILENCE_THRESHOLD:
            last_active_time = now
        else:
            if is_recording and (now - last_active_time > AUTO_STOP_SECONDS):
                ui_cmd_queue.put('auto_stop')
                last_active_time = now
    except Exception:
        pass
        
    if is_recording:
        audio_queue.put(indata.copy())

def start_background_audio_stream():
    """启动常开的音频流以填充预录音缓冲区"""
    global background_stream, audio_ring_buffer
    if background_stream is None:
        capacity = int(SAMPLERATE * RING_BUFFER_SECONDS)
        audio_ring_buffer = np.zeros(capacity, dtype=np.int16)
        background_stream = sd.InputStream(samplerate=SAMPLERATE, channels=1, callback=audio_callback, dtype='int16')
        background_stream.start()
        print(f"[{'系统'}] 后台预录音流已启动，预留 {RING_BUFFER_SECONDS} 秒。")

def result_receiver_thread():
    """独立接收线程：从 C 引擎 stdout 读取结果并处理"""
    global c_engine_process
    
    # 简单的看门狗，检测 C 引擎是否死锁
    last_task_check = time.time()
    
    while True:
        if not CPU_MODE or not USE_SERVER_MODE or c_engine_process is None or c_engine_process.poll() is not None:
            time.sleep(0.1)
            continue
            
        now = time.time()
        # 超时检测：如果某个任务耗时超过30秒，或者队列中有任务但很久没有响应
        if len(task_start_times) > 0 and (now - last_task_check > 30.0):
            print(f"[C Engine] 警告：可能有任务处理超时或死锁，清空所有挂起任务时间。")
            task_start_times.clear()
            try:
                get_mini_ui().force_clear_processing() # 需要在 mini_cpu_ui 中实现，这里做兼容
            except Exception:
                pass
            last_task_check = now

        try:
            line_bytes = c_engine_process.stdout.readline()
            if not line_bytes:
                time.sleep(0.05)
                continue
            
            last_task_check = time.time() # 只要有输出，重置看门狗
            line = line_bytes.decode('utf-8', errors='ignore').strip().replace("\x00", "")
            
            if line == "[SERVER_READY]":
                global c_engine_ready
                c_engine_ready = True
                print("\n[系统] >>> C引擎热启动完成！现在可以开始录音了。 <<<")
                play_sound('success')
                try:
                    get_mini_ui().finish_processing_task()
                except Exception:
                    pass
                continue

            if "[TASK:" in line:
                task_idx = line.find("[TASK:")
                clean_line = line[task_idx:]
                parts = clean_line.split("]", 1)
                if len(parts) == 2:
                    task_id_str = parts[0].replace("[TASK:", "")
                    text = parts[1].strip()
                    if text == "[ERROR]":
                        text = ""
                    
                    end_time = time.time()
                    start_time = task_start_times.pop(task_id_str, end_time)
                    print(f"[C Engine] Result: {text}")
                    print(f"[C Engine] 处理耗时: {end_time - start_time:.2f} 秒")

                    if text:
                        paste_queue.put(text)
                        play_sound('success')

                    if CPU_MODE:
                        try:
                            get_mini_ui().finish_processing_task()
                        except Exception as ui_e:
                            pass

                    if len(task_start_times) == 0 and processing_queue.empty() and not is_recording:
                        if window: window.evaluate_js("updateStatus(0.5, 'SYSTEM READY')")
            elif not line.startswith("wsl:") and line != "<<<END>>>" and line != "":
                print(f"[C Engine Log] {line}")
        except Exception as e:
            time.sleep(0.1)

def background_consumer():
    """后台处理音频队列的线程 (发送线程)"""
    global c_engine_process
    while True:
        try:
            task = processing_queue.get()
            if window: window.evaluate_js("updateStatus(12, 'PROCESSING')")

            audio_data, task_id = task
            
            if CPU_MODE and USE_SERVER_MODE:
                paths = get_wsl_paths()
                if paths and paths[0]:
                    start_c_engine(paths[0], paths[1])
                if c_engine_process and c_engine_process.poll() is None:
                    start_time = time.time()
                    task_start_times[str(task_id)] = start_time
                    
                    raw_bytes = audio_data.tobytes()
                    length = len(raw_bytes)
                    
                    cmd = f"RAW {length} {task_id}\n"
                    c_engine_process.stdin.write(cmd.encode('utf-8'))
                    c_engine_process.stdin.write(raw_bytes)
                    c_engine_process.stdin.flush()
                    print(f"[Sender] 已发送任务 {task_id} (RAW模式), 数据大小: {length} 字节")
                else:
                    print("[Sender] C 引擎未运行")
            else:
                temp_filename = os.path.join(project_root, f"temp_{task_id}.wav")
                try:
                    write(temp_filename, SAMPLERATE, audio_data)
                except Exception as e:
                    print(f"[Audio Save Error] {e}")
                    processing_queue.task_done()
                    continue

                start_time = time.time()
                if CPU_MODE:
                    text = run_c_engine_inference(temp_filename)
                    end_time = time.time()
                    print(f"[C Engine] Result: {text}")
                    print(f"[C Engine] 处理耗时: {end_time - start_time:.2f} 秒")
                else:
                    text = run_qwen3_inference(whisper_model, temp_filename)
                    end_time = time.time()
                    print(f"[QWEN3] Result: {text}")
                    print(f"[QWEN3] 处理耗时: {end_time - start_time:.2f} 秒")

                if text:
                    try:
                        pyperclip.copy(text)
                        _send_ctrl_keys('V')
                        play_sound('success')
                    except Exception as e:
                        print(f"粘贴错误: {e}")
                
                try:
                    if os.path.exists(temp_filename):
                        os.remove(temp_filename)
                except Exception as e:
                    pass

                if CPU_MODE:
                    try:
                        get_mini_ui().finish_processing_task()
                    except Exception:
                        pass

            if processing_queue.empty() and not is_recording:
                if window: window.evaluate_js("updateStatus(0.5, 'SYSTEM READY')")
            elif not processing_queue.empty():
                 if window: window.evaluate_js("updateStatus(12, 'PROCESSING')")

        except queue.Empty:
            time.sleep(0.1)
        except Exception as e:
            print(f"[Consumer Error] {e}")
            traceback.print_exc()
            time.sleep(0.1)
            
        finally:
            try:
                processing_queue.task_done()
            except ValueError:
                pass

# --- 7. 录音控制 ---

def toggle_recording():
    global is_recording, last_active_time, audio_ring_buffer, buffer_index, c_engine_ready
    try:
        if CPU_MODE and USE_SERVER_MODE and not c_engine_ready:
            print("[系统] C引擎正在热启动中，请稍候...")
            play_sound('error')
            return

        if not is_recording:
            play_sound('start')
            audio_queue.queue.clear()
            
            # 将过去 0.5s 的预录音数据放入队列
            if audio_ring_buffer is not None:
                with buffer_lock:
                    capacity = audio_ring_buffer.shape[0]
                    preroll_data = np.empty_like(audio_ring_buffer)
                    preroll_data[:capacity-buffer_index] = audio_ring_buffer[buffer_index:]
                    preroll_data[capacity-buffer_index:] = audio_ring_buffer[:buffer_index]
                    audio_queue.put(preroll_data.reshape(-1, 1).copy())
                    
                    # 取出预录音后，立刻清空 buffer，防止下一次录音时带入更老的陈旧音频！
                    audio_ring_buffer.fill(0)
                    buffer_index = 0
            
            last_active_time = time.time()
            is_recording = True
            print(">>> 开始录音...")
            if CPU_MODE:
                try:
                    get_mini_ui().set_recording(True)
                except Exception:
                    pass
            elif window: window.evaluate_js("updateStatus(4.5, 'RECORDING')")
        else:
            is_recording = False
            if CPU_MODE:
                try:
                    get_mini_ui().set_recording(False)
                except Exception:
                    pass

            chunks = []
            while not audio_queue.empty():
                chunks.append(audio_queue.get())

            if chunks:
                raw_audio = np.concatenate(chunks, axis=0)
                if raw_audio.ndim > 1: raw_audio = raw_audio.flatten()

                duration = raw_audio.shape[0] / SAMPLERATE
                if duration >= 0.3:
                    clean_audio = apply_high_pass_filter(raw_audio, cutoff=80)
                    task_id = str(int(time.time() * 1000))
                    processing_queue.put((clean_audio, task_id))
                    
                    if CPU_MODE:
                        try:
                            get_mini_ui().add_processing_task()
                        except Exception:
                            pass
                    
                    play_sound('queued')
                    if window: window.evaluate_js("updateStatus(12, 'PROCESSING')")
                else:
                    play_sound('stop')
                    if window: window.evaluate_js("updateStatus(0.5, 'SYSTEM READY')")
            else:
                play_sound('stop')
                if window: window.evaluate_js("updateStatus(0.5, 'SYSTEM READY')")
    except Exception as e:
        print(f'[录音错误] {e}')
        try:
            if window: window.evaluate_js("updateStatus(0.5, 'SYSTEM READY')")
        except:
            pass
        play_sound('error')

# --- 8. 键盘监听与消息循环 ---

pynput_listener = None

def start_pynput_listener():
    global pynput_listener
    current_pressed = set()

    def on_press(key):
        try:
            current_pressed.add(key)
            if key == pynput_keyboard.Key.ctrl_r:
                ui_cmd_queue.put('ctrl_r_press')
            elif key == pynput_keyboard.Key.alt_r:
                ui_cmd_queue.put('alt_r_press')
        except Exception as e:
            print(f"Pynput error: {e}")

    def on_release(key):
        try:
            if key in current_pressed:
                current_pressed.remove(key)
        except:
            pass

    pynput_listener = pynput_keyboard.Listener(on_press=on_press, on_release=on_release)
    pynput_listener.start()
    print("Pynput 监听器已启动 (Background Thread)")

def process_ui_queue():
    while True:
        try:
            batch = []
            while True:
                batch.append(ui_cmd_queue.get_nowait())
        except queue.Empty:
            pass

        for cmd in batch:
            if cmd == 'auto_stop':
                if is_recording:
                    print(f"[自动停止] 检测到超过 {AUTO_STOP_SECONDS} 秒静音，自动停止录音。")
                    toggle_recording()
            elif cmd == 'ctrl_r_press':
                toggle_recording()
            elif cmd == 'alt_r_press':
                # 右Alt撤回逻辑
                _send_ctrl_keys('Z')

        time.sleep(0.05)

# --- 9. UI 与生命周期 ---

def load_window_state():
    state_file = os.path.join(project_root, ".ai_terminal_state.json")
    default_x, default_y, default_w, default_h = 100, 100, 380, 640
    if os.path.exists(state_file):
        try:
            with open(state_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                x, y, w, h = data.get("x", default_x), data.get("y", default_y), data.get("w", default_w), data.get("h", default_h)
                if w < 100: w = default_w
                if h < 100: h = default_h
                if w > 500: w = 380
                if h > 800: h = 640
                return x, y, w, h
        except Exception as e:
            print(f"[Config] 读取窗口状态失败: {e}")
    return default_x, default_y, default_w, default_h

def start_window_state_monitor(window):
    def _monitor():
        state_file = os.path.join(project_root, ".ai_terminal_state.json")
        time.sleep(2.0)
        try:
            base_x, base_y, base_w, base_h = int(window.x), int(window.y), int(window.width), int(window.height)
        except Exception:
            return
        logical_x, logical_y, logical_w, logical_h = load_window_state()
        last_state = {"x": logical_x, "y": logical_y, "w": logical_w, "h": logical_h}
        while True:
            time.sleep(1.0)
            try:
                current_x, current_y, current_w, current_h = int(window.x), int(window.y), int(window.width), int(window.height)
                if current_w < 50 or current_h < 50: continue
                dx, dy, dw, dh = current_x - base_x, current_y - base_y, current_w - base_w, current_h - base_h
                if dx != 0 or dy != 0 or dw != 0 or dh != 0:
                    new_state = {"x": logical_x + dx, "y": logical_y + dy, "w": logical_w + dw, "h": logical_h + dh}
                    if new_state != last_state:
                        with open(state_file, 'w', encoding='utf-8') as f:
                            json.dump(new_state, f)
                        last_state = new_state
                        base_x, base_y, base_w, base_h = current_x, current_y, current_w, current_h
                        logical_x, logical_y, logical_w, logical_h = new_state['x'], new_state['y'], new_state['w'], new_state['h']
            except Exception:
                pass
    threading.Thread(target=_monitor, daemon=True).start()

def main():
    print("=" * 50)
    print("[系统] 极简版启动:")
    print("  [Right Ctrl]       : 开始/停止录音")
    print("=" * 50)

    try:
        if not ctypes.windll.shell32.IsUserAnAdmin():
            print("\033[91m警告：检测到未以管理员运行，部分快捷键可能受限！\033[0m")
    except:
        pass

    cleanup_temp_files()

    global window
    if not CPU_MODE:
        win_x, win_y, win_w, win_h = load_window_state()
        window = webview.create_window(
            'Voice UI', 
            'web_ui/index.html', 
            frameless=True, 
            transparent=True, 
            on_top=False,
            hidden=True,
            x=win_x, y=win_y, width=win_w, height=win_h,
            js_api=Api()
        )

        def on_loaded():
            window.show()
        window.events.loaded += on_loaded

        start_window_state_monitor(window)

    global monitor_instance
    if not CPU_MODE:
        try:
            from cv_module.monitor import Monitor
            def on_monitor_alert(alert_type, value):
                if alert_type == "drink":
                    if window: window.evaluate_js("showWarning('您已经很久没喝水了，请补充水分！')")
                elif alert_type == "sit":
                    if window: window.evaluate_js(f"showWarning('您已经连续坐了 {value} 分钟，请起来活动一下！')")
            monitor_instance = Monitor(show_preview=False, on_alert_callback=on_monitor_alert) 
            monitor_instance.start()
            print(">>> 视觉监控 (喝水/久坐检测) 已在后台启动。")
        except Exception as e:
            print(f"视觉监控启动失败: {e}")

    if not CPU_MODE:
        load_qwen3()
    else:
        print("[CPU_MODE] 已启用极简 CPU 模式：UI、视觉监控和 GPU 模型加载均已禁用。")
        preheat_c_engine()

    start_background_audio_stream()
    start_pynput_listener()

    threading.Thread(target=background_consumer, daemon=True).start()
    threading.Thread(target=result_receiver_thread, daemon=True).start()
    threading.Thread(target=process_ui_queue, daemon=True).start()
    
    if not CPU_MODE:
        webview.start()
    else:
        # 在 CPU 模式下，主线程不能退出，使用死循环保持存活
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass

    if pynput_listener:
        pynput_listener.stop()
    keyboard.unhook_all()

if __name__ == '__main__':
    main()
