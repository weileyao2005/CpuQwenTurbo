import time
import subprocess
import os
import mmap
import numpy as np
from scipy.io import wavfile

project_root = r"E:\Pycharm_Projects\Voice_Recognition_Lite"
cache_dir = os.path.join(project_root, ".model_cache")
SHARED_MEM_SIZE = 32 * 1024 * 1024
mmap_file_path = os.path.join(project_root, "shared_audio.bin")

if not os.path.exists(mmap_file_path) or os.path.getsize(mmap_file_path) != SHARED_MEM_SIZE:
    with open(mmap_file_path, "wb") as f:
        f.write(b'\x00' * SHARED_MEM_SIZE)
mmap_file = open(mmap_file_path, "r+b")
audio_mmap = mmap.mmap(mmap_file.fileno(), SHARED_MEM_SIZE)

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
    
    return to_wsl_path(win_model_dir), to_wsl_path(os.path.join(project_root, "qwen-asr", "qwen_asr")), to_wsl_path(mmap_file_path)

wsl_model_dir, wsl_bin_path, wsl_mmap_path = get_wsl_paths()

cmd = [
    "wsl", wsl_bin_path, "-d", wsl_model_dir, "--server", "--mmap-file", wsl_mmap_path,
    "-t", "4", "--skip-silence",
    "--enc-window-sec", "4", "--past-text", "no", "--silent"
]

proc = subprocess.Popen(
    cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    text=True, encoding='utf-8', errors='ignore', bufsize=1
)

while True:
    line = proc.stdout.readline()
    if "[SERVER_READY]" in line:
        break

sr, audio = wavfile.read(os.path.join(project_root, "qwen-asr", "samples", "jfk.wav"))
if audio.ndim > 1: audio = audio[:, 0]
audio = audio.astype(np.int16)
raw_bytes = audio.tobytes()

offset = 0

# Send 5 tasks sequentially, but don't wait for completion before sending the next
for i in range(5):
    print(f"Sending task {i+1}...")
    length = len(raw_bytes)
    audio_mmap[offset:offset+length] = raw_bytes
    audio_mmap.flush()  # TEST FLUSH
    
    cmd = f"MMAP {offset} {length} task_{i+1}\n"
    proc.stdin.write(cmd)
    proc.stdin.flush()
    offset += length
    time.sleep(0.5) # Send them with a slight delay to simulate recording

for i in range(5):
    while True:
        line = proc.stdout.readline().strip().replace("\x00", "")
        if line.startswith("wsl:"): continue
        print("STDOUT:", line)
        if "<<<END>>>" in line:
            break

proc.stdin.close()
proc.wait()
