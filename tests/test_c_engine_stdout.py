import subprocess
import time
import os
import glob
import sys
import threading

project_root = os.path.dirname(os.path.abspath(__file__))
cache_dir = os.path.join(project_root, ".model_cache")

def to_wsl_path(win_path):
    win_path = os.path.abspath(win_path).replace('\\', '/')
    if win_path[1] == ':':
        drive = win_path[0].lower()
        return f"/mnt/{drive}{win_path[2:]}"
    return win_path

# 获取模型和可执行文件路径
snapshot_pattern = os.path.join(cache_dir, "hub", "models--Qwen--Qwen3-ASR-0.6B", "snapshots", "*")
snapshot_dirs = glob.glob(snapshot_pattern)
if not snapshot_dirs:
    print("[错误] 未找到 Qwen3-ASR-0.6B 模型")
    sys.exit(1)

wsl_model_dir = to_wsl_path(snapshot_dirs[0])
wsl_bin_path = to_wsl_path(os.path.join(project_root, "qwen-asr", "qwen_asr"))

# 我们用一个非流式离线文件的模式测试 server，或者就用 server 传入 mmap
# 为了简单复现问题，我们使用与 main.py 相同的启动参数
# 但是用 stdin 直接传音频文件路径来替代 MMAP，因为 MMAP 还要处理 numpy buffer，对于捕获 stdout 来说效果一样
# 或者直接启动 server 模式，写入文件路径

wav_path = os.path.join(project_root, "qwen-asr", "samples", "jfk.wav")
wsl_wav_path = to_wsl_path(wav_path)

cmd = [
    "wsl",
    wsl_bin_path,
    "-d", wsl_model_dir,
    "--server",
    "-t", "4",
    "--silent"
]

print(f"启动命令: {' '.join(cmd)}")

proc = subprocess.Popen(
    cmd,
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,  # 关键：合并了 stderr 到 stdout
    text=True,
    encoding='utf-8',
    errors='ignore',
    bufsize=1
)

# 自动退出看门狗
def timeout_exit():
    print("\n[看门狗触发] 15秒内未完成任务处理，触发自动退出！(os._exit(1))")
    os._exit(1)

watchdog = threading.Timer(15.0, timeout_exit)
watchdog.start()

try:
    print(f"向引擎发送测试音频: {wsl_wav_path}")
    proc.stdin.write(wsl_wav_path + "\n")
    proc.stdin.flush()
    
    found_task = False
    
    while True:
        line = proc.stdout.readline()
        if not line:
            break
        
        # 移除两端的空白（模拟 main.py 的 .strip()）
        stripped_line = line.strip()
        
        print(f"\n---> [DEBUG_PRINT_RAW] repr(line): {repr(line)}")
        print(f"---> [DEBUG_PRINT_STRIPPED] repr(stripped_line): {repr(stripped_line)}")
        
        # 模拟 main.py 的逻辑
        if stripped_line.startswith("[TASK:"):
            print(">>> 模拟判定结果: line.startswith('[TASK:') -> True")
            found_task = True
            break
        elif "[TASK:" in stripped_line:
            print(">>> 模拟判定结果: line.startswith('[TASK:') -> False, 但包含 '[TASK:'")
            found_task = True
            break
        elif stripped_line == "<<<END>>>":
            print(">>> 收到结束标志 <<<END>>>")
            break
        elif not stripped_line.startswith("wsl:") and stripped_line != "":
            print(f">>> 模拟判定结果: 走到 [C Engine Log] 分支")
            
except Exception as e:
    print(f"发生错误: {e}")
finally:
    watchdog.cancel()
    proc.stdin.close()
    proc.terminate()
    proc.wait()

print("\n[测试结束]")
