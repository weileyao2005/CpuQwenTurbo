import time
import subprocess
import os
import numpy as np
from scipy.io import wavfile

project_root = r"E:\Pycharm_Projects\Voice_Recognition_Lite"
cache_dir = os.path.join(project_root, ".model_cache")

def get_wsl_paths():
    import glob
    snapshot_pattern = os.path.join(cache_dir, "hub", "models--Qwen--Qwen3-ASR-0.6B", "snapshots", "*")
    snapshot_dirs = glob.glob(snapshot_pattern)
    win_model_dir = snapshot_dirs[0]
    
    def to_wsl_path(win_path):
        win_path = os.path.abspath(win_path).replace('\\', '/')
        if win_path[1] == ':':
            drive = win_path[0].lower()
            return f"/mnt/{drive}{win_path[2:]}"
        return win_path
    
    return to_wsl_path(win_model_dir), to_wsl_path(os.path.join(project_root, "qwen-asr", "qwen_asr"))

wsl_model_dir, wsl_bin_path = get_wsl_paths()

cmd = [
    "wsl", wsl_bin_path, "-d", wsl_model_dir, "--server",
    "-t", "4", "--skip-silence",
    "--enc-window-sec", "4", "--past-text", "no", "--silent"
]

proc = subprocess.Popen(
    cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    # text=True, encoding='utf-8', errors='ignore', bufsize=1 # Must NOT use text mode because we send binary data!
)

# Read [SERVER_READY]
while True:
    line = proc.stdout.readline().decode('utf-8', errors='ignore')
    if "[SERVER_READY]" in line:
        break

sr, audio = wavfile.read(os.path.join(project_root, "qwen-asr", "samples", "jfk.wav"))
if audio.ndim > 1: audio = audio[:, 0]
audio = audio.astype(np.int16)
raw_bytes = audio.tobytes()

for i in range(5):
    print(f"Sending RAW task {i+1}...")
    length = len(raw_bytes)
    
    cmd_str = f"RAW {length} task_{i+1}\n"
    proc.stdin.write(cmd_str.encode('utf-8'))
    proc.stdin.write(raw_bytes)
    proc.stdin.flush()
    time.sleep(0.2) # simulate streaming

for i in range(5):
    while True:
        line = proc.stdout.readline().decode('utf-8', errors='ignore').strip().replace("\x00", "")
        if line.startswith("wsl:"): continue
        print("STDOUT:", line)
        if "<<<END>>>" in line:
            break

proc.stdin.close()
proc.wait()
