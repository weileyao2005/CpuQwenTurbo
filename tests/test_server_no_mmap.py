import time
import subprocess
import os

project_root = r"E:\Pycharm_Projects\Voice_Recognition_Lite"
cache_dir = os.path.join(project_root, ".model_cache")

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

wsl_model_dir, wsl_bin_path = get_wsl_paths()

cmd = [
    "wsl", wsl_bin_path, "-d", wsl_model_dir, "--server",
    "-t", "4", "--skip-silence",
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
    if not line:
        print("Process exited early!")
        break
    line = line.strip().replace("\x00", "")
    print("STDOUT:", line)
    if "[SERVER_READY]" in line:
        break

def to_wsl_path(win_path):
    win_path = os.path.abspath(win_path).replace('\\', '/')
    if win_path[1] == ':':
        drive = win_path[0].lower()
        return f"/mnt/{drive}{win_path[2:]}"
    return win_path

wav_path = to_wsl_path(os.path.join(project_root, "qwen-asr", "samples", "jfk.wav"))

# Send 3 tasks
for i in range(3):
    print(f"Sending task {i+1}...")
    proc.stdin.write(f"{wav_path}\n")
    proc.stdin.flush()

for i in range(3):
    print(f"Waiting for task {i+1}...")
    while True:
        line = proc.stdout.readline()
        if not line:
            print("Process exited unexpectedly!")
            exit(1)
        line = line.strip().replace("\x00", "")
        if line.startswith("wsl:"):
            continue
        print("STDOUT:", line)
        if "<<<END>>>" in line:
            break

proc.stdin.close()
proc.wait()
print("Done")
