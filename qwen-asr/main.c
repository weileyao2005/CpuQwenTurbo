/*
 * main.c - CLI entry point for Qwen3-ASR
 *
 * Usage: qwen_asr -d <model_dir> -i <input.wav> [options]
 */

#include "qwen_asr.h"
#include "qwen_asr_audio.h"
#include "qwen_asr_kernels.h"
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>

/* Task structure for pipeline mode */
typedef struct {
    float *samples;
    int n_samples;
    char task_id[64];
} pipeline_task_t;

#define MAX_PIPELINE_TASKS 16
typedef struct {
    pipeline_task_t tasks[MAX_PIPELINE_TASKS];
    int head;
    int tail;
    int count;
    int eof;
    pthread_mutex_t lock;
    pthread_cond_t cond_not_empty;
    pthread_cond_t cond_not_full;
} pipeline_queue_t;

static pipeline_queue_t g_pipeline_queue = {
    .head = 0, .tail = 0, .count = 0, .eof = 0,
    .lock = PTHREAD_MUTEX_INITIALIZER,
    .cond_not_empty = PTHREAD_COND_INITIALIZER,
    .cond_not_full = PTHREAD_COND_INITIALIZER
};

static void pipeline_queue_push(pipeline_task_t task) {
    pthread_mutex_lock(&g_pipeline_queue.lock);
    while (g_pipeline_queue.count >= MAX_PIPELINE_TASKS) {
        pthread_cond_wait(&g_pipeline_queue.cond_not_full, &g_pipeline_queue.lock);
    }
    g_pipeline_queue.tasks[g_pipeline_queue.tail] = task;
    g_pipeline_queue.tail = (g_pipeline_queue.tail + 1) % MAX_PIPELINE_TASKS;
    g_pipeline_queue.count++;
    pthread_cond_signal(&g_pipeline_queue.cond_not_empty);
    pthread_mutex_unlock(&g_pipeline_queue.lock);
}

static int pipeline_queue_pop(pipeline_task_t *out_task) {
    pthread_mutex_lock(&g_pipeline_queue.lock);
    while (g_pipeline_queue.count == 0 && !g_pipeline_queue.eof) {
        pthread_cond_wait(&g_pipeline_queue.cond_not_empty, &g_pipeline_queue.lock);
    }
    if (g_pipeline_queue.count == 0 && g_pipeline_queue.eof) {
        pthread_mutex_unlock(&g_pipeline_queue.lock);
        return 0; // EOF
    }
    *out_task = g_pipeline_queue.tasks[g_pipeline_queue.head];
    g_pipeline_queue.head = (g_pipeline_queue.head + 1) % MAX_PIPELINE_TASKS;
    g_pipeline_queue.count--;
    pthread_cond_signal(&g_pipeline_queue.cond_not_full);
    pthread_mutex_unlock(&g_pipeline_queue.lock);
    return 1; // Success
}

static void pipeline_queue_set_eof() {
    pthread_mutex_lock(&g_pipeline_queue.lock);
    g_pipeline_queue.eof = 1;
    pthread_cond_broadcast(&g_pipeline_queue.cond_not_empty);
    pthread_mutex_unlock(&g_pipeline_queue.lock);
}

typedef struct {
    qwen_ctx_t *ctx;
    int stream_mode;
    int emit_tokens;
} pipeline_worker_args_t;

static void *pipeline_worker_thread(void *arg) {
    pipeline_worker_args_t *args = (pipeline_worker_args_t *)arg;
    qwen_ctx_t *ctx = args->ctx;
    pipeline_task_t task;
    char *text = NULL;

    while (pipeline_queue_pop(&task)) {
        if (args->stream_mode) {
            text = qwen_transcribe_stream(ctx, task.samples, task.n_samples);
        } else {
            text = qwen_transcribe_audio(ctx, task.samples, task.n_samples);
        }
        
        if (text) {
            if (args->emit_tokens) printf("\n");
            else printf("[TASK:%s] %s\n", task.task_id, text);
            free(text);
        } else {
            fprintf(stderr, "Transcription failed for task %s\n", task.task_id);
            if (!args->emit_tokens) printf("[TASK:%s] [ERROR]\n", task.task_id);
        }
        printf("<<<END>>>\n");
        fflush(stdout);
        fflush(stderr);
        free(task.samples);
    }
    return NULL;
}

/* Token streaming callback: print each piece as it's decoded */
static void stream_token(const char *piece, void *userdata) {
    (void)userdata;
    fputs(piece, stdout);
    fflush(stdout);
}

/* Parse --past-text value.
 * out_mode:  1=yes, 0=no, -1=auto */
static int parse_past_text_mode(const char *s, int *out_mode) {
    char buf[16];
    size_t n = strlen(s);
    if (n == 0 || n >= sizeof(buf)) return -1;
    for (size_t i = 0; i < n; i++) {
        buf[i] = (char)tolower((unsigned char)s[i]);
    }
    buf[n] = '\0';

    if (strcmp(buf, "yes") == 0) {
        *out_mode = 1;
        return 0;
    }
    if (strcmp(buf, "no") == 0) {
        *out_mode = 0;
        return 0;
    }
    if (strcmp(buf, "auto") == 0) {
        *out_mode = -1;
        return 0;
    }
    return -1;
}

static void usage(const char *prog) {
    fprintf(stderr, "qwen_asr — Qwen3-ASR speech-to-text (pure C)\n\n");
    fprintf(stderr, "Usage: %s -d <model_dir> (-i <input.wav> | --stdin) [options]\n\n", prog);
    fprintf(stderr, "Required:\n");
    fprintf(stderr, "  -d <dir>      Model directory (with *.safetensors, vocab.json)\n");
    fprintf(stderr, "  -i <file>     Input WAV file (16-bit PCM, any sample rate)\n");
    fprintf(stderr, "  --stdin       Read audio from stdin (auto-detect WAV or raw s16le 16kHz mono)\n");
    fprintf(stderr, "\nOptions:\n");
    fprintf(stderr, "  -t <n>        Number of threads (default: all CPUs)\n");
    fprintf(stderr, "  -S <secs>     Segment target seconds (default: 0 = full-audio decode)\n");
    fprintf(stderr, "  -W <secs>     Segment-cutting silence search window ± seconds (default: 3.0)\n");
    fprintf(stderr, "  --stream      Streaming mode: process in chunks with prefix rollback\n");
    fprintf(stderr, "  --stream-max-new-tokens <n>  Max generated tokens per stream step (default: 32)\n");
    fprintf(stderr, "  --enc-window-sec <secs>    Encoder attention window in seconds (1..8, default 8)\n");
    fprintf(stderr, "  --past-text <yes|no|auto>  Reuse previously decoded text as context for the next\n");
    fprintf(stderr, "                             segment/chunk (continuity bias; auto=yes for --stream)\n");
    fprintf(stderr, "  --skip-silence              Drop long silent spans before inference (off by default)\n");
    fprintf(stderr, "  --prompt <text>            System prompt for biasing (example: \"Preserve spelling: CPU, CUDA, PostgreSQL, Redis\")\n");
    fprintf(stderr, "  --language <lang>          Force output language via token conditioning\n");
    fprintf(stderr, "                             (usually auto-detected if omitted)\n");
    fprintf(stderr, "  --monitor     Show inline Unicode symbols on stderr (streaming diagnostics)\n");
    fprintf(stderr, "  --debug       Debug output (per-layer details)\n");
    fprintf(stderr, "  --silent      No status output (only final transcription on stdout)\n");
    fprintf(stderr, "                 with -i + --stream, uses non-interactive final refinement\n");
    fprintf(stderr, "  --server      Server mode: reads file paths from stdin, processes each, and outputs <<<END>>>\n");
    fprintf(stderr, "  --mmap-file <path>  MMap file path for sharing audio memory with Python in server mode\n");
    fprintf(stderr, "  -h            Show this help\n");
}

int main(int argc, char **argv) {
    const char *model_dir = NULL;
    const char *input_wav = NULL;
    const char *mmap_file_path = NULL;
    int verbosity = 1;
    int use_stdin = 0;
    int n_threads = 0; /* 0 = auto-detect */
    float segment_sec = -1; /* -1 = use default (0) */
    float search_sec = -1;  /* -1 = use default (3) */
    int stream_mode = 0;
    int stream_max_new_tokens = -1; /* -1 = use default (32) */
    float enc_window_sec = -1;   /* -1 = use default (8s) */
    const char *prompt_text = NULL;
    const char *force_language = NULL;
    int past_text_conditioning_mode = -1; /* -1 auto, 0 off, 1 on */
    int skip_silence = 0;
    int emit_tokens = 1;
    int server_mode = 0;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "-d") == 0 && i + 1 < argc) {
            model_dir = argv[++i];
        } else if (strcmp(argv[i], "-i") == 0 && i + 1 < argc) {
            input_wav = argv[++i];
        } else if (strcmp(argv[i], "--mmap-file") == 0 && i + 1 < argc) {
            mmap_file_path = argv[++i];
        } else if (strcmp(argv[i], "-t") == 0 && i + 1 < argc) {
            n_threads = atoi(argv[++i]);
        } else if (strcmp(argv[i], "-S") == 0 && i + 1 < argc) {
            segment_sec = (float)atof(argv[++i]);
        } else if (strcmp(argv[i], "-W") == 0 && i + 1 < argc) {
            search_sec = (float)atof(argv[++i]);
        } else if (strcmp(argv[i], "--stream") == 0) {
            stream_mode = 1;
        } else if (strcmp(argv[i], "--stream-max-new-tokens") == 0 && i + 1 < argc) {
            stream_max_new_tokens = atoi(argv[++i]);
        } else if (strcmp(argv[i], "--enc-window-sec") == 0 && i + 1 < argc) {
            enc_window_sec = (float)atof(argv[++i]);
        } else if (strcmp(argv[i], "--past-text") == 0 && i + 1 < argc) {
            const char *mode = argv[++i];
            if (parse_past_text_mode(mode, &past_text_conditioning_mode) != 0) {
                fprintf(stderr, "Error: --past-text must be one of yes|no|auto, got '%s'\n", mode);
                return 1;
            }
        } else if (strcmp(argv[i], "--past-text") == 0) {
            fprintf(stderr, "Error: --past-text requires an argument: yes|no|auto\n");
            return 1;
        } else if (strcmp(argv[i], "--skip-silence") == 0) {
            skip_silence = 1;
        } else if (strcmp(argv[i], "--prompt") == 0 && i + 1 < argc) {
            prompt_text = argv[++i];
        } else if (strcmp(argv[i], "--language") == 0 && i + 1 < argc) {
            force_language = argv[++i];
        } else if (strcmp(argv[i], "--stdin") == 0) {
            use_stdin = 1;
        } else if (strcmp(argv[i], "--monitor") == 0) {
            qwen_monitor = 1;
        } else if (strcmp(argv[i], "--debug") == 0) {
            verbosity = 2;
        } else if (strcmp(argv[i], "--silent") == 0) {
            verbosity = 0;
        } else if (strcmp(argv[i], "--server") == 0) {
            server_mode = 1;
        } else if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) {
            usage(argv[0]);
            return 0;
        } else {
            fprintf(stderr, "Unknown option: %s\n", argv[i]);
            usage(argv[0]);
            return 1;
        }
    }

    if (!model_dir || (!input_wav && !use_stdin && !server_mode)) {
        usage(argv[0]);
        return 1;
    }
    if (server_mode && (input_wav || use_stdin)) {
        fprintf(stderr, "Error: --server cannot be used with -i or --stdin\n");
        return 1;
    }
    if (enc_window_sec >= 0 && (enc_window_sec < 1.0f || enc_window_sec > 8.0f)) {
        fprintf(stderr, "Error: --enc-window-sec must be in [1, 8], got %.3f\n", enc_window_sec);
        return 1;
    }
    if (stream_max_new_tokens == 0 || stream_max_new_tokens < -1) {
        fprintf(stderr, "Error: --stream-max-new-tokens must be > 0\n");
        return 1;
    }
    if (input_wav && use_stdin) {
        fprintf(stderr, "Error: -i and --stdin are mutually exclusive\n");
        return 1;
    }

    qwen_verbose = verbosity;
    emit_tokens = (verbosity > 0);

    /* Initialize thread pool */
    if (n_threads <= 0) n_threads = qwen_get_num_cpus();
    qwen_set_threads(n_threads);

    /* Load model */
    qwen_ctx_t *ctx = qwen_load(model_dir);
    if (!ctx) {
        fprintf(stderr, "Failed to load model from %s\n", model_dir);
        return 1;
    }

    /* Apply segmentation settings */
    if (segment_sec >= 0) ctx->segment_sec = segment_sec;
    if (search_sec >= 0) ctx->search_sec = search_sec;
    if (enc_window_sec >= 0) {
        int window_frames = (int)(enc_window_sec * 100.0f + 0.5f);
        if (window_frames < 100) window_frames = 100;
        if (window_frames > 800) window_frames = 800;
        ctx->config.enc_n_window_infer = window_frames;
    }
    if (stream_max_new_tokens > 0) ctx->stream_max_new_tokens = stream_max_new_tokens;
    if (past_text_conditioning_mode >= 0)
        ctx->past_text_conditioning = past_text_conditioning_mode;
    else if (stream_mode)
        /* Official streaming path uses prefix rollback by default.
         * Keep segmented mode default unchanged (off). */
        ctx->past_text_conditioning = 1;
    if (skip_silence) ctx->skip_silence = 1;
    if (prompt_text && qwen_set_prompt(ctx, prompt_text) != 0) {
        fprintf(stderr, "Failed to set --prompt text\n");
        qwen_free(ctx);
        return 1;
    }
    if (force_language && qwen_set_force_language(ctx, force_language) != 0) {
        fprintf(stderr, "Unsupported language for --language: %s\n",
                force_language);
        fprintf(stderr, "Supported languages: %s\n", qwen_supported_languages_csv());
        qwen_free(ctx);
        return 1;
    }

    /* Stream tokens to stdout only in non-silent mode.
     * In silent mode we print the final string returned by the API. */
    if (emit_tokens) qwen_set_token_callback(ctx, stream_token, NULL);
    else qwen_set_token_callback(ctx, NULL, NULL);

    /* Transcribe */
    char *text = NULL;
    if (server_mode) {
        /* Initialize mmap if provided */
        int mmap_fd = -1;
        uint8_t *mmap_ptr = NULL;
        size_t mmap_size = 0;
        if (mmap_file_path) {
            mmap_fd = open(mmap_file_path, O_RDONLY);
            if (mmap_fd >= 0) {
                struct stat st;
                if (fstat(mmap_fd, &st) == 0) {
                    mmap_size = st.st_size;
                    mmap_ptr = mmap(NULL, mmap_size, PROT_READ, MAP_SHARED, mmap_fd, 0);
                    if (mmap_ptr == MAP_FAILED) {
                        mmap_ptr = NULL;
                        fprintf(stderr, "Failed to mmap file %s\n", mmap_file_path);
                    }
                }
            } else {
                fprintf(stderr, "Failed to open mmap file %s\n", mmap_file_path);
            }
        }

        /* Start worker thread */
        pthread_t worker_thread;
        pipeline_worker_args_t worker_args = {
            .ctx = ctx,
            .stream_mode = stream_mode,
            .emit_tokens = emit_tokens
        };
        pthread_create(&worker_thread, NULL, pipeline_worker_thread, &worker_args);

        // 通知 Python 宿主端 C 引擎已热启动完成
        printf("[SERVER_READY]\n");
        fflush(stdout);

        char line[4096];
        while (fgets(line, sizeof(line), stdin)) {
            line[strcspn(line, "\r\n")] = '\0';
            if (strlen(line) == 0) continue;
            
            if (strncmp(line, "MMAP ", 5) == 0) {
                long long offset, length;
                char task_id[64] = {0};
                if (sscanf(line + 5, "%lld %lld %63s", &offset, &length, task_id) == 3) {
                    if (mmap_ptr && offset + length <= mmap_size) {
                        int n_samples = length / sizeof(int16_t);
                        float *samples = malloc(n_samples * sizeof(float));
                        int16_t *src = (int16_t *)(mmap_ptr + offset);
                        for (int i = 0; i < n_samples; i++) {
                            samples[i] = (float)src[i] / 32768.0f;
                        }
                        
                        pipeline_task_t task;
                        task.samples = samples;
                        task.n_samples = n_samples;
                        strncpy(task.task_id, task_id, sizeof(task.task_id) - 1);
                        task.task_id[sizeof(task.task_id) - 1] = '\0';
                        
                        pipeline_queue_push(task);
                    } else {
                        fprintf(stderr, "MMAP out of bounds or not initialized\n");
                        if (!emit_tokens) printf("[TASK:%s] [ERROR]\n", task_id);
                        printf("<<<END>>>\n");
                        fflush(stdout);
                    }
                } else {
                    fprintf(stderr, "Invalid MMAP command format\n");
                }
            } else if (strncmp(line, "RAW ", 4) == 0) {
                long long length;
                char task_id[64] = {0};
                if (sscanf(line + 4, "%lld %63s", &length, task_id) == 2) {
                    int n_samples = length / sizeof(int16_t);
                    float *samples = malloc(n_samples * sizeof(float));
                    int16_t *src = malloc(length);
                    size_t read_bytes = fread(src, 1, length, stdin);
                    if (read_bytes == length) {
                        for (int i = 0; i < n_samples; i++) {
                            samples[i] = (float)src[i] / 32768.0f;
                        }
                        pipeline_task_t task;
                        task.samples = samples;
                        task.n_samples = n_samples;
                        strncpy(task.task_id, task_id, sizeof(task.task_id) - 1);
                        task.task_id[sizeof(task.task_id) - 1] = '\0';
                        pipeline_queue_push(task);
                    } else {
                        fprintf(stderr, "Failed to read raw audio data\n");
                        free(samples);
                        if (!emit_tokens) printf("[TASK:%s] [ERROR]\n", task_id);
                        printf("<<<END>>>\n");
                        fflush(stdout);
                    }
                    free(src);
                } else {
                    fprintf(stderr, "Invalid RAW command format\n");
                }
            } else {
                /* Legacy file path mode */
                int ns = 0;
                float *samps = qwen_load_wav(line, &ns);
                if (samps) {
                    pipeline_task_t task;
                    task.samples = samps;
                    task.n_samples = ns;
                    strncpy(task.task_id, line, sizeof(task.task_id) - 1); // Use file path as task_id
                    task.task_id[sizeof(task.task_id) - 1] = '\0';
                    pipeline_queue_push(task);
                } else {
                    fprintf(stderr, "Failed to load wav: %s\n", line);
                    if (!emit_tokens) printf("[TASK:%s] [ERROR]\n", line);
                    printf("<<<END>>>\n");
                    fflush(stdout);
                }
            }
        }
        
        /* Cleanup and wait for worker thread */
        pipeline_queue_set_eof();
        pthread_join(worker_thread, NULL);
        
        if (mmap_ptr) {
            munmap(mmap_ptr, mmap_size);
            close(mmap_fd);
        }
    } else if (stream_mode && use_stdin) {
        /* Live incremental streaming from stdin */
        qwen_live_audio_t *live = qwen_live_audio_start_stdin();
        if (live) {
            text = qwen_transcribe_stream_live(ctx, live);
            qwen_live_audio_free(live);
        }
    } else if (stream_mode) {
        /* File-based streaming: load audio fully, then stream-transcribe */
        int ns = 0;
        float *samps = qwen_load_wav(input_wav, &ns);
        if (samps) {
            text = qwen_transcribe_stream(ctx, samps, ns);
            free(samps);
        }
    } else if (use_stdin) {
        text = qwen_transcribe_stdin(ctx);
    } else {
        text = qwen_transcribe(ctx, input_wav);
    }

    if (server_mode) {
        // In server mode, text is handled inside the loop.
        // We just exit cleanly when stdin is closed.
    } else if (text) {
        if (emit_tokens) printf("\n");
        else printf("%s\n", text);
        free(text);
    } else {
        fprintf(stderr, "Transcription failed\n");
        qwen_free(ctx);
        return 1;
    }

    if (verbosity >= 1) {
        double tokens_per_sec = 0.0;
        if (ctx->perf_total_ms > 0) {
            tokens_per_sec = (1000.0 * (double)ctx->perf_text_tokens) / ctx->perf_total_ms;
        }
        fprintf(stderr,
                "Inference: %.0f ms, %d text tokens (%.2f tok/s, encoding: %.0fms, decoding: %.0fms)\n",
                ctx->perf_total_ms, ctx->perf_text_tokens, tokens_per_sec,
                ctx->perf_encode_ms, ctx->perf_decode_ms);
        if (ctx->perf_audio_ms > 0 && ctx->perf_total_ms > 0) {
            double audio_s = ctx->perf_audio_ms / 1000.0;
            double infer_s = ctx->perf_total_ms / 1000.0;
            double realtime_x = audio_s / infer_s;
            fprintf(stderr, "Audio: %.1f s processed in %.1f s (%.2fx realtime)\n",
                    audio_s, infer_s, realtime_x);
        }
    }

    qwen_free(ctx);
    return 0;
}
