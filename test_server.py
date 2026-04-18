import time
import subprocess
import os

project_root = r"E:\Pycharm_Projects\Voice_Recognition_Lite"

def to_wsl_path(win_path):
    win_path = os.path.abspath(win_path).replace('\\', '/')
    if win_path[1] == ':':
        drive = win_path[0].lower()
        return f"/mnt/{drive}{win_path[2:]}"
    return win_path

wsl_model_dir = "/mnt/e/Pycharm_Projects/Voice_Recognition_Lite/.model_cache/hub/models--Qwen--Qwen3-ASR-0.6B/snapshots/10f76cdb980e14d9b4b04f90ff8a17df70b991ab"
wsl_bin_path = "/mnt/e/Pycharm_Projects/Voice_Recognition_Lite/qwen-asr/qwen_asr"
wsl_mmap_path = to_wsl_path(os.path.join(project_root, "shared_audio.bin"))

cmd = [
    "wsl", wsl_bin_path, "-d", wsl_model_dir, "--server",
    "--mmap-file", wsl_mmap_path, "-t", "4", "--skip-silence",
    "--enc-window-sec", "4", "--past-text", "no", "--silent"
]

print("Starting C engine...")
proc = subprocess.Popen(
    cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    text=True, encoding='utf-8', errors='ignore', bufsize=1
)

# Read [SERVER_READY]
while True:
    line = proc.stdout.readline()
    print("STDOUT:", line.strip())
    if "[SERVER_READY]" in line:
        break

# Try to send a command
# wait, we don't have mmap data. We can send a WAV file path.
wav_path = to_wsl_path(os.path.join(project_root, "qwen-asr", "sample", "jfk.wav"))
print(f"Sending {wav_path}")
proc.stdin.write(f"{wav_path}\n")
proc.stdin.flush()

while True:
    line = proc.stdout.readline()
    print("STDOUT:", line.strip())
    if "<<<END>>>" in line:
        break

print("Sending second task...")
proc.stdin.write(f"{wav_path}\n")
proc.stdin.flush()

while True:
    line = proc.stdout.readline()
    print("STDOUT:", line.strip())
    if "<<<END>>>" in line:
        break

proc.stdin.close()
proc.wait()
print("Done")
