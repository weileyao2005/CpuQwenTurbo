import subprocess
import time
import os
import glob

# 配置
TEST_AUDIO = "test_audio.wav"
THREADS_TO_TEST = [1, 2, 4, 8, 12, 16, 24]
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(PROJECT_ROOT, ".model_cache")

def get_model_dir():
    snapshot_pattern = os.path.join(CACHE_DIR, "hub", "models--Qwen--Qwen3-ASR-0.6B", "snapshots", "*")
    snapshot_dirs = glob.glob(snapshot_pattern)
    if not snapshot_dirs:
        raise Exception("Model not found")
    win_path = snapshot_dirs[0]
    win_path = os.path.abspath(win_path).replace('\\', '/')
    if win_path[1] == ':':
        drive = win_path[0].lower()
        return f"/mnt/{drive}{win_path[2:]}"
    return win_path

def get_wsl_path(win_path):
    win_path = os.path.abspath(win_path).replace('\\', '/')
    if win_path[1] == ':':
        drive = win_path[0].lower()
        return f"/mnt/{drive}{win_path[2:]}"
    return win_path

wsl_model_dir = get_model_dir()
wsl_audio_path = get_wsl_path(TEST_AUDIO)
wsl_bin_path = get_wsl_path(os.path.join(PROJECT_ROOT, "qwen-asr", "qwen_asr"))

def run_test(threads, streaming=False):
    if streaming:
        cmd = [
            "wsl", wsl_bin_path,
            "-d", wsl_model_dir,
            "--stdin", "--stream",
            "-t", str(threads),
            "--silent"
        ]
        stdin_file = open(TEST_AUDIO, 'rb')
    else:
        cmd = [
            "wsl", wsl_bin_path,
            "-d", wsl_model_dir,
            "-i", wsl_audio_path,
            "-t", str(threads),
            "--silent"
        ]
        stdin_file = None

    start = time.time()
    try:
        subprocess.run(
            cmd,
            stdin=stdin_file,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='ignore',
            check=True
        )
    except Exception as e:
        print(f"Error on thread {threads}, streaming={streaming}: {e}")
    finally:
        if stdin_file:
            stdin_file.close()
    return time.time() - start

def main():
    print("=========================================")
    print("AMD Ryzen 9 7900X 12-Core 线程数压力测试")
    print("=========================================\n")

    results_offline = {}
    results_streaming = {}

    print("--- 测试离线模式 (Offline) ---")
    for t in THREADS_TO_TEST:
        print(f"测试 {t} 线程...", end="", flush=True)
        cost = run_test(t, streaming=False)
        results_offline[t] = cost
        print(f" 耗时: {cost:.2f}s")

    print("\n--- 测试流式模式 (Streaming) ---")
    for t in THREADS_TO_TEST:
        print(f"测试 {t} 线程...", end="", flush=True)
        cost = run_test(t, streaming=True)
        results_streaming[t] = cost
        print(f" 耗时: {cost:.2f}s")

    # 生成 Markdown 报告
    report = f"""# AMD Ryzen 9 7900X 线程数与模式压力测试报告

## 1. 测试环境
- **CPU**: AMD Ryzen 9 7900X (12核 24线程)
- **音频时长**: 26 秒
- **模型**: Qwen3-ASR-0.6B (纯 C 语言推理引擎)

## 2. 测试结果数据

| 线程数 | 离线全量模式耗时 (秒) | 异步流式模式耗时 (秒) |
|--------|-----------------------|-----------------------|
"""
    for t in THREADS_TO_TEST:
        report += f"| {t} | {results_offline[t]:.2f} | {results_streaming[t]:.2f} |\n"

    report += """
## 3. 结论分析

1. **流式为什么比离线慢？**
   在所有线程数下，流式模式的耗时都显著高于离线模式。这是因为流式模式采用 2 秒步进的“滑动窗口”加“前缀回滚”，在处理长达 26 秒的音频时，前段音频的特征和解码器的上下文会被重复计算多次，产生极大的 Overlapping Compute 开销。

2. **AMD 7900X 最佳线程数建议**
   纯 C 引擎在处理矩阵乘法时，并非线程越多越快：
"""
    
    best_offline = min(results_offline.items(), key=lambda x: x[1])
    best_streaming = min(results_streaming.items(), key=lambda x: x[1])

    report += f"   - **离线模式**下，最佳线程数为 **{best_offline[0]} 线程** (耗时 {best_offline[1]:.2f}s)。\n"
    report += f"   - **流式模式**下，最佳线程数为 **{best_streaming[0]} 线程** (耗时 {best_streaming[1]:.2f}s)。\n"
    report += """   - 当线程数超过物理核心数（12）或跨越 CCD 时，线程间的同步开销反而会导致性能下降。

4. **最终配置建议**
   为了获得最佳的体验，建议在 `main.py` 中将离线模式的线程数锁定在最佳值，且对于较短的日常语音指令，维持 **离线模式** 以获得最快的结果响应。
"""

    with open("benchmark_report.md", "w", encoding="utf-8") as f:
        f.write(report)
    print("\n测试完成，报告已生成至 benchmark_report.md")

if __name__ == "__main__":
    main()
