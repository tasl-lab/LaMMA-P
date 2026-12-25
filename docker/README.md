# LaMMA-P in Docker

The image contains Fast Downward (the commit of the submodule), the headless build of AI2-THOR 5.0.0 and the
repository. An NVIDIA GPU with Vulkan and the NVIDIA container toolkit are needed, except for the planner checks.

```bash
docker build -t lammap .
```

## Without a key

GPT-4o is **not** used here. A small server inside the container answers the unchanged scripts with answers
derived from the ground truth of the tasks. This tests the domains, the planner, the robot skills and the scorer.
It says nothing about the language model or about Table I of the paper.

```bash
# planner checks (CPU, about 1 minute)
docker run --rm --network none lammap docker/start.sh --part planner

# planner checks and two tasks in AI2-THOR (about 4 minutes)
docker run --rm --gpus all -e NVIDIA_DRIVER_CAPABILITIES=all --network none lammap

# planner checks and the 24 tasks of FloorPlan<N>.json (about 65 minutes)
docker run --rm --gpus all -e NVIDIA_DRIVER_CAPABILITIES=all --network none lammap docker/start.sh --tasks all
```

Start positions are random, and a plan can stop at its limit of 400 s because one robot blocks another; the short
demo then needs about 15 minutes. The exit code tells if the working parts work: the planner accepts the domains (except
`robot13.pddl`, a known failure), it solves the problem of every subtask, and at least one plan reaches the scorer. With `-e STRICT=1` every criterion must pass; this fails at present.

## With GPT-4o and your own key

We have no key, so we tested these commands only with a local server in place of OpenAI.

Write the key to a file outside the repository, here `~/openai_key.txt`. It is mounted when the container starts. It is
not stored in the image, and the results only hold a link to `/run/api_key.txt`. The requests are paid by your account:
with our given answers a task made 10 to 20 of them, and the prompts are long (PDDL domain and examples).

```bash
mkdir -p out
RUN="docker run --rm --gpus all -e NVIDIA_DRIVER_CAPABILITIES=all --user $(id -u):$(id -g) -v $PWD/out:/out -e DEMO_OUT=/out"

# 1. the plans, with the released scripts and prompts (needs the network and the key)
$RUN -v "$HOME/openai_key.txt:/run/api_key.txt:ro" lammap docker/start.sh --part llm --stage generate --tasks 6

# 2. run the generated code in AI2-THOR (no key, no network)
$RUN --network none lammap docker/start.sh --part llm --stage execute --tasks 6
```

`--tasks` takes floor plans (`6,15`), single tasks (`209.4` is the fourth task of floor plan 209) or `all`.
Any other server with the OpenAI interface can be used with `-e OPENAI_BASE_URL=http://...`; it receives the
model name `gpt-4o`.

## What the demo changes

The files in `scripts/`, `data/` and `resources/` are not modified. In the copy used for each task:

- `dataset.py` repairs the task files that `json.loads` cannot read, and a few object names.
- `hook/sitecustomize.py` starts AI2-THOR without a display, with images of 300 pixels, and loads the floor plan of the
  task (`execute_plan.py` always writes `floor_no = 1`; `--released-floor` keeps this).
- `novideo/ffmpeg` skips the videos.

`answers.py` holds the given answers, `planner_check.py` the planner checks, and `score.py` a second score, which counts
every goal condition once.
