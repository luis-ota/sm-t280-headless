# Running a local LLM

No GPU compute is available, so inference runs on the four Cortex-A7 cores with NEON.

## Build llama.cpp

Alpine 3.21 has no llama.cpp (or ggml/ncnn/onnxruntime) package for armv7. Cross-compile static binaries:

```sh
git clone --depth 1 https://github.com/ggml-org/llama.cpp llama.cpp
docker build -t tablet-llm-tools -f build/llm/Dockerfile.llm build/llm
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD/llama.cpp:/src/llama.cpp" -v "$PWD/build-out:/build" \
  -v "$PWD/build/llm/build-llama-cpp.sh:/build.sh:ro" tablet-llm-tools sh /build.sh
```

Flags: `-mcpu=cortex-a7 -mfpu=neon-vfpv4 -mfloat-abi=hard -mfp16-format=ieee`, `-static`, `GGML_NATIVE=OFF`, OpenMP and curl off. The static glibc binaries run fine on musl and on Linux 3.10.

## Models

Use **Q4_0**. It has the simplest NEON path on ARMv7; the `Q4_0_4_4`/`Q4_0_8_8` repacks target ARMv8.

| Model | Size | Measured | Notes |
| --- | --- | --- | --- |
| SmolLM2-135M-Instruct Q4_0 | 88 MB | 18.8 tok/s prompt, **10.9 tok/s** generation | Fast, but weak answers; poor Portuguese |
| Qwen3-0.6B Q4_0 | 365 MB | 1.8 / 0.4 tok/s (measured under heavy I/O load; expect ~2 tok/s idle) | Best answers of the set |
| LFM2-350M Q4_0, SmolLM2-360M Q4_0 | ~220 MB | not measured yet | Middle ground |

## Run

```sh
~/llm/bin/llama-bench -m model.gguf -t 4 -p 64 -n 32
~/llm/bin/llama-cli -m model.gguf -t 4 -c 1024                 # chat is the default; -cnv no longer exists
~/llm/bin/llama-cli -m model.gguf -t 4 -p "question" -st       # single turn
```

Tips:

- Keep models on internal storage, not on a counterfeit microSD.
- Close `btop` and anything doing I/O when benchmarking. A background microSD test dropped generation from 10.9 to 0.1 tok/s.
- Models cannot know the date; put it in the prompt.

## Bun and uv

- **uv**: use Astral's `uv-armv7-unknown-linux-musleabihf` release (Alpine 3.21 ships 0.5.x).
- **Bun**: not possible. There are no 32-bit ARM builds. Running the aarch64 build under `qemu-aarch64` fails because every QEMU user build tested (5.0 to 9.1) segfaults at startup on this kernel, and JavaScriptCore's virtual-memory reservations would not fit a 32-bit address space anyway. Node.js has an armv7 Alpine package if you only need JavaScript.
