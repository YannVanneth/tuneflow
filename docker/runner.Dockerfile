# TuneFlow runner, GPU image: what a rented Vast.ai box runs. Build from the repo root:
#   docker build -f docker/runner.Dockerfile -t tuneflow-runner:gpu .
#   docker run --gpus all --rm tuneflow-runner:gpu run --spec <https-url> --workdir /work
# CUDA 12.x PyTorch base. The runner is installed into the base image's Python next to its
# torch, with Unsloth, bitsandbytes and nvidia-ml-py added here only (they need CUDA and pin
# torch, so they are not in runner/pyproject.toml). The versions below are the newest that
# Unsloth accepts with this torch; bump them together with the base image.

ARG BASE_IMAGE=pytorch/pytorch:2.14.1-cuda12.6-cudnn9-runtime

# --- llama.cpp: GGUF conversion scripts + llama-quantize (CPU) --------------------------------
FROM python:3.12-slim AS llama-cpp

ARG LLAMA_CPP_TAG=v1.1.1
ARG LLAMA_CPP_COMMIT=1579b02545274244eb159d204218d8dfab37baf0

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential cmake git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN git clone --depth 1 --branch "$LLAMA_CPP_TAG" https://github.com/ggml-org/llama.cpp /src/llama.cpp \
    && test "$(git -C /src/llama.cpp rev-parse HEAD)" = "$LLAMA_CPP_COMMIT"

# Portable, self-contained binary: no -march=native (the image runs on whatever CPU the host
# has) and no OpenMP (the slim runtime image has no libgomp).
RUN cmake -S /src/llama.cpp -B /src/llama.cpp/build \
        -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF \
        -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF \
    && cmake --build /src/llama.cpp/build --target llama-quantize -j"$(nproc)"

RUN mkdir -p /opt/llama.cpp/build/bin \
    && cd /src/llama.cpp \
    && cp -r convert_hf_to_gguf.py conversion gguf-py requirements LICENSE /opt/llama.cpp/ \
    && cp build/bin/llama-quantize /opt/llama.cpp/build/bin/

# --- runner -------------------------------------------------------------------------------------
FROM ${BASE_IMAGE}

ARG TORCH_VERSION=2.14.1
ARG UNSLOTH_VERSION=2026.12.5
ARG UNSLOTH_ZOO_VERSION=2026.12.4
ARG TRANSFORMERS_VERSION=5.17.0
ARG TRL_VERSION=1.15.0
ARG PEFT_VERSION=0.22.0
ARG DATASETS_VERSION=4.8.5
ARG ACCELERATE_VERSION=1.16.0
ARG BITSANDBYTES_VERSION=0.50.2
ARG XFORMERS_VERSION=0.0.36
ARG NVIDIA_ML_PY_VERSION=13.615.71

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /bin/

# USER: torch looks up the user name, and `docker run --user <uid>` may have no passwd entry.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    USER=tuneflow \
    HF_HUB_ENABLE_HF_TRANSFER=1

COPY --from=llama-cpp /opt/llama.cpp /opt/llama.cpp

# llama.cpp pins its own torch/transformers, which clash with the runner's, so its convert
# requirements live in their own venv (CPU torch is enough to convert); export_gguf uses it.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv venv /opt/llama.cpp/venv --python 3.12 --python-preference only-managed \
    && cd /opt/llama.cpp \
    && uv pip install --python /opt/llama.cpp/venv/bin/python \
        -r requirements/requirements-convert_hf_to_gguf.txt

COPY runner/pyproject.toml runner/README.md /opt/runner/

# Into the base image's Python, keeping its CUDA torch: the constraint stops any package from
# replacing it, and --no-sources ignores pyproject's CPU-only torch index (that is for dev).
# Axolotl is not installed here: it pins an older torch than this image (see the axolotl extra).
# Install dependencies before copying runner/src so source edits
# do not invalidate the heavy GPU dependency layer.
# The base image installs torch into Ubuntu's system Python, so the runner joins it there
# (--break-system-packages: this single-purpose image has no other Python users).
RUN --mount=type=cache,target=/root/.cache/uv \
    PY="$(command -v python)" \
    && "$PY" -c "import sys, torch; assert sys.version_info >= (3, 12), sys.version; assert torch.__version__.startswith('${TORCH_VERSION}'), torch.__version__" \
    && echo "torch==${TORCH_VERSION}" > /tmp/constraints.txt \
    && uv pip install --python "$PY" --break-system-packages --no-sources --constraint /tmp/constraints.txt \
        -r /opt/runner/pyproject.toml --extra train --extra upload \
        "unsloth==${UNSLOTH_VERSION}" \
        "unsloth_zoo==${UNSLOTH_ZOO_VERSION}" \
        "transformers==${TRANSFORMERS_VERSION}" \
        "trl==${TRL_VERSION}" \
        "peft==${PEFT_VERSION}" \
        "datasets==${DATASETS_VERSION}" \
        "accelerate==${ACCELERATE_VERSION}" \
        "bitsandbytes==${BITSANDBYTES_VERSION}" \
        "xformers==${XFORMERS_VERSION}" \
        "nvidia-ml-py==${NVIDIA_ML_PY_VERSION}" \
    && rm /tmp/constraints.txt \
    && "$PY" -c "import torch, transformers, trl, peft, bitsandbytes, pynvml; print('torch', torch.__version__, 'transformers', transformers.__version__, 'trl', trl.__version__)"

COPY runner/src /opt/runner/src

RUN --mount=type=cache,target=/root/.cache/uv \
    PY="$(command -v python)" \
    && uv pip install --python "$PY" --break-system-packages --no-deps /opt/runner \
    && "$PY" -c "import tuneflow_runner.cli"

WORKDIR /work
ENTRYPOINT ["tuneflow-runner"]
CMD ["--help"]
