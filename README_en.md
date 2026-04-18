# Voice Recognition Lite 🚀

English | [简体中文](README.md)

This project is a deeply optimized and extended version based on [Qwen3-ASR](https://github.com/QwenLM/Qwen3-ASR) and its [C-language Inference Engine Port (antirez/qwen-asr)](https://github.com/antirez/qwen-asr).

By refactoring the underlying C-language inference architecture and rewriting the high-level Python scheduling strategy, we have dramatically improved the model's recognition speed and concurrency stability on desktop environments (such as Windows/WSL).

---

## 💡 Why This Project?

**Core Motivation: Offloading Speech Recognition to CPU to Free Up Valuable GPU Resources.**
In daily desktop environments or complex AI workflows, the GPU is often under high load (e.g., running large vision models, image generation, or gaming). If basic voice interaction has to compete for GPU VRAM and compute, it will cause the entire system to stutter. The goal of this project is to **utilize otherwise idle CPU resources for blazing-fast local speech recognition**, thereby completely liberating the GPU.

Building on this, what are our advantages over the original C engine?

In actual desktop-level interaction, although the original C engine is lightweight, there are some bottlenecks that hinder the ultimate experience. This repository has made **disruptive** low-level optimizations in the following core dimensions. Even if we **only compare the pure inference time (excluding cold start)**, our speed and concurrency capabilities far exceed the original:

### 1. Revolutionary Server Mode & Blazing-Fast Hot Start
*   **Original Pain Point**: For each recognition execution, the C engine needs to re-read gigabytes of model weights from the disk, allocate VRAM/RAM, and initialize, which leads to a "cold start" delay of up to 10~15 seconds.
*   **Our Principle & Optimization**:
    We introduced `Server Mode` at the C engine layer. Upon startup, the weights are loaded **only once** and remain resident in memory. Subsequent Python audio requests are directly pushed into the C engine via **Pipe** or **Memory Mapped File (mmap)**.
    *   **Cold Start Time**: `11.58 seconds`
    *   **Hot Start (Our Solution) Time**: `2.97 seconds`
    *   **Conclusion**: Single recognition speed increased by nearly **400%**.

### 2. Low-Level Concurrency Buffer & KV Cache Isolation
*   **Original Pain Point**: The original version is designed to exit after a single execution. If multiple audios are input concurrently at high frequency, it either has to queue and wait for the previous process to finish, or it will crash due to multiple processes competing for resources simultaneously.
*   **Our Principle & Optimization**:
    We rewrote the `stdin` buffer processing logic of the C engine. When the previous voice is still undergoing matrix calculations, if new voice paths pour into the pipe, the engine will automatically place them in an internal queue for buffering.
    At the same time, we **force reset the Transformer's KV Cache** after each voice is processed. This ensures that even with millisecond-level concurrent inputs, there will be no "out of context" text pollution.

### 3. Dynamic Cropping of Attention Window (--enc-window-sec)
*   **Original Pain Point**: The original version defaults to using a global self-attention mechanism. For very long audios, the auto-regressive generation of the decoder becomes extremely slow.
*   **Our Principle & Optimization**:
    We introduced local attention window cropping for the encoder in offline mode. Through extensive benchmarking, we found that under the premise of ensuring the correct recognition of professional mixed Chinese and English vocabulary such as "omega", shrinking the attention window to `4 seconds` or `6 seconds` is the optimal Sweet Spot for speed and accuracy. When processing long audios, this further squeezes out a **10%~20%** pure inference speed improvement.

### 4. Completely Solving "Streaming Overlap Computation" & Multi-Thread Scheduling
*   **Original Pain Point**: The original streaming mode uses a 2-second step "sliding window" plus "prefix rollback". When processing long audios, the features of the preceding audio will be calculated repeatedly (Overlapping Compute), causing streaming to be 2~3 times slower than offline. Moreover, pure C matrix multiplication is not necessarily faster with more threads.
*   **Our Optimization**:
    After strict stress testing on an AMD 7900X (12 cores), we determined the threshold for cross-CCD synchronization overhead. We abandoned the practice of blindly maximizing threads, and by default, locked the thread count for offline mode in the project to a reasonable proportion of physical cores (e.g., `4 threads`), achieving the most stable ultimate speed.

---

## 📊 Performance Improvement Benchmark Data

All benchmark testing scripts are located in the `tests/` directory, and you can reproduce them at any time. Testing platform: AMD Ryzen 9 7900X.

| Test Item | Traditional Original Method | Our Optimized Solution | Improvement |
| :--- | :--- | :--- | :--- |
| **jfk.wav Single Recognition** | 11.58s | **2.97s** (Server Mode) | 🚀 **~400%** |
| **Concurrent Overlap Queuing** | Process Conflict / Needs External Lock | **Built-in Buffer Queuing, Perfect Isolation** | 🛡️ **Extremely High Stability** |
| **26s Long Audio (Pure Inference)** | 19.52s (1 Thread) | **12.35s** (Optimized 4 Threads) | ⚡ **~60%** |

---

## 📂 Project Structure

```text
Voice_Recognition_Lite/
├── main.py                     # Python main control and interactive core entry point
├── start_assistant.bat         # One-click startup script for desktop
├── tests/                      # Contains all performance benchmarks and verification scripts
│   ├── benchmark_threads.py
│   ├── verify_server_mode.py
│   └── ...
├── qwen-asr/                   # Deeply optimized core C-language inference engine and compiled artifacts
├── cv_module/                  # (Optional) Computer vision and motion monitoring module
├── web_ui/                     # (Optional) Micro front-end monitoring interface for display
└── .model_cache/               # Unified cache directory for model weights (download required before use)
```

---

## 🔗 About Open Source License

The underlying layer of this project deeply relies on and modifies [antirez/qwen-asr](https://github.com/antirez/qwen-asr).
We strictly retain the original author's `LICENSE` (MIT) and model agreement in the `qwen-asr` subdirectory. We have fully paid tribute to the original author in the documentation and code, complying with open-source requirements.
