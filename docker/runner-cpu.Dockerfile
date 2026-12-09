# TuneFlow runner, CPU-only: the end-to-end smoke test and CI. Build from the repo root:
#   docker build -f docker/runner-cpu.Dockerfile -t tuneflow-runner:cpu .
#   docker run --rm -v "$PWD/work:/work" tuneflow-runner:cpu run --spec /work/job.json --local
# Same layout as docker/runner.Dockerfile (the GPU image), without CUDA, Unsloth or
# bitsandbytes. torch comes from the PyTorch CPU index, as runner/pyproject.toml configures.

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

# Only what export_gguf uses: the convert script with its packages, and llama-quantize.
RUN mkdir -p /opt/llama.cpp/build/bin \
    && cd /src/llama.cpp \
    && cp -r convert_hf_to_gguf.py conversion gguf-py requirements LICENSE /opt/llama.cpp/ \
    && cp build/bin/llama-quantize /opt/llama.cpp/build/bin/

# --- runner -------------------------------------------------------------------------------------
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /bin/

# USER: torch looks up the user name, and `docker run --user <uid>` may have no passwd entry.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    USER=tuneflow \
    PATH="/opt/venv/bin:$PATH"

COPY --from=llama-cpp /opt/llama.cpp /opt/llama.cpp

# llama.cpp pins its own torch/transformers, which clash with the runner's, so its convert
# requirements live in their own venv; export_gguf runs the convert script with it.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv venv /opt/llama.cpp/venv --python /usr/local/bin/python3.12 \
    && cd /opt/llama.cpp \
    && uv pip install --python /opt/llama.cpp/venv/bin/python \
        -r requirements/requirements-convert_hf_to_gguf.txt

WORKDIR /opt/runner

# Dependencies first, so code edits don't reinstall them.
COPY runner/pyproject.toml runner/uv.lock runner/README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --extra train --extra upload --no-install-project

COPY runner/src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --extra train --extra upload --no-editable

WORKDIR /work
ENTRYPOINT ["tuneflow-runner"]
CMD ["--help"]
