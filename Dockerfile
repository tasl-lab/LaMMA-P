# LaMMA-P (ICRA 2025) without a display: PDDL domains, Fast Downward and plans in AI2-THOR.
#
#   docker build -t lammap .
#   docker run --rm --gpus all -e NVIDIA_DRIVER_CAPABILITIES=all --network none lammap   # short demo
#
# The demo does NOT use GPT-4o: its answers are derived from the ground truth of the tasks.
# docker/README.md explains the other runs, also the one with GPT-4o and your own OpenAI key.
# AI2-THOR needs a GPU with Vulkan: its headless build refuses software renderers.
FROM python:3.9-slim-bookworm AS planner
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates cmake g++ git make \
 && rm -rf /var/lib/apt/lists/*
# Commit of the submodule "downward"; it is downloaded here, so a clone without submodules is enough.
ARG DOWNWARD=e02b0f84296337d191610cf93646c1a70d2b11d3
RUN git init -q /opt/downward && cd /opt/downward \
 && git remote add origin https://github.com/aibasel/downward.git \
 && for i in 1 2 3 4 5; do git fetch -q --depth 1 origin "$DOWNWARD" && break; sleep 5; done \
 && git checkout -q FETCH_HEAD && rm -rf .git \
 && ./build.py -j2 && find builds -name '*.o' -delete

FROM python:3.9-slim-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates curl ffmpeg libgl1 libglib2.0-0 libegl1 libgomp1 libvulkan1 \
      libxcursor1 libxrandr2 libxinerama1 libxi6 libxext6 procps unzip xauth xvfb \
 && rm -rf /var/lib/apt/lists/*

# requirements.txt is unpinned: resolve it as of the last upstream commit (8 January 2026).
RUN pip install --no-cache-dir uv==0.5.11
ENV UV_SYSTEM_PYTHON=1 UV_NO_CACHE=1 UV_HTTP_TIMEOUT=300
COPY requirements.txt /tmp/requirements.txt
RUN uv pip install --exclude-newer 2026-01-09 -r /tmp/requirements.txt

# Vulkan driver of the NVIDIA container runtime.
RUN mkdir -p /etc/vulkan/icd.d \
 && echo '{"file_format_version": "1.0.0", "ICD": {"library_path": "libEGL_nvidia.so.0", "api_version": "1.3"}}' \
      > /etc/vulkan/icd.d/nvidia_icd.json

# Two PDDL problems with their Fast Downward logs, from the branch "previous" of this repository.
ARG RECORDED=https://raw.githubusercontent.com/tasl-lab/LaMMA-P/d414b83f1d0b2f4654a3b288f99db4e90331b4d1/MA-PDDL/resources/generated_subtasknovali
RUN mkdir /opt/recorded && cd /opt/recorded \
 && for f in 1_1_20240903_191851_401134 2_1_put_lettuce_in_fridge; do \
      curl -fsSL --retry 8 --retry-all-errors -O "$RECORDED/$f.pddl" -O "$RECORDED/${f}_plan.txt" || exit 1; done

# AI2-THOR simulator of ai2thor 5.0.0 (800 MB), placed where the package looks for it. This is the
# headless Vulkan build, which works without an X server on the GPU.
ARG THOR_BUILD=thor-CloudRendering-f0825767cd50d69f666c7f282e54abfe58f1e917
ARG THOR_SHA256=1fd5f998644a6dd522a4cf6604c05360a75a5c27f450a7486c20e52dc2b67bb9
ARG THOR_URL=https://s3-us-west-2.amazonaws.com/ai2-thor-public/builds
RUN useradd -m thor
USER thor
RUN mkdir -p ~/.ai2thor/releases ~/.ai2thor/tmp && cd ~/.ai2thor/tmp \
 && curl -fsSL --retry 20 --retry-all-errors -C - -o b.zip "${THOR_URL}/${THOR_BUILD}.zip" \
 && echo "${THOR_SHA256}  b.zip" | sha256sum -c - \
 && unzip -q b.zip -d ~/.ai2thor/releases/${THOR_BUILD} && rm b.zip \
 && chmod 755 ~/.ai2thor/releases/${THOR_BUILD}/${THOR_BUILD} \
 && chmod a+rwx ~ ~/.ai2thor ~/.ai2thor/releases ~/.ai2thor/tmp

COPY --from=planner /opt/downward /opt/downward
COPY --chown=thor . /opt/lammap
RUN ln -s /opt/downward /opt/lammap/downward
ENV HOME=/home/thor PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 QT_LOGGING_RULES="*=false"
WORKDIR /opt/lammap
CMD ["docker/start.sh"]
