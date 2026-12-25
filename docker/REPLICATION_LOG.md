---
venue: ICRA
year: 2025
repo: tasl-lab__LaMMA-P
url: https://github.com/tasl-lab/LaMMA-P
commit: 014ec98
paper: "LaMMA-P: Generalizable Multi-Agent Long-Horizon Task Allocation and Planning with LM-Driven PDDL Planner"
languages: Python, PDDL
ros: none
upstream_docker: none
replication_files: Dockerfile, .dockerignore, docker/README.md, docker/lammap_demo.py, docker/answers.py, docker/planner_check.py, docker/dataset.py, docker/score.py, docker/hook/sitecustomize.py, docker/novideo/ffmpeg, docker/start.sh
base_image: python:3.9-slim-bookworm
gpu_required: "yes for AI2-THOR (Vulkan, about 0.4 GB); no for the planner checks"
data: "bundled task files (73 tasks, 25 lines repaired); AI2-THOR 5.0.0 build (836 MB) in the image; optional stand-in model Qwen2.5-Coder-7B-Instruct Q4_K_M (4.7 GB)"
demo: "Fast Downward on the authors' PDDL files, then the unchanged scripts on 24 tasks in AI2-THOR with GPT-4o replaced by answers derived from the ground truth"
run_command: "docker build -t lammap . && docker run --rm --gpus all -e NVIDIA_DRIVER_CAPABILITIES=all --network none lammap"
result: partial
result_detail: "GPT-4o (paid) not used, so Table I is not reproduced. The first version of the demo printed FAIL: the 2 planner logs of the authors are reproduced exactly, but 1 of 28 robot domains is invalid; with answers derived from the ground truth the released scorer accepts 13 of 24 tasks (0.54, criterion 0.866), 18 of 24 with each condition counted once. Local 7B stand-in for GPT-4o: 0 of 7"
fixes: "submodule Fast Downward e02b0f8 built in the image; requirements resolved as of 2026-01-09; headless Vulkan build of AI2-THOR, Xvfb, 300 px images; 25 of 73 task lines repaired (invalid JSON or missing keys), names in 8 tasks; one task per file; floor plan of the task instead of the fixed FloorPlan1; local server in place of api.openai.com"
image_size: 2.4 GB
build_minutes: 9
work_minutes: 145
date: "2026-12-25"
---

## Summary

LaMMA-P splits an instruction for a robot team into subtasks with GPT-4o, writes a PDDL problem for each one, solves it with
Fast Downward, merges the plans with GPT-4o and runs the resulting code in AI2-THOR. GPT-4o is a paid service and was not
used, and the authors published no recorded answers for the benchmark. So **Table I of the paper is not reproduced**. What
was run instead:

- **A. Planner (CPU).** Two planner logs of the authors, from branch `previous`, are reproduced exactly. One of the 28
  robot domains (`robot13.pddl`) is rejected by the planner: **FAIL**.
- **B. The three unchanged scripts with given answers**, 24 tasks. The answers come from the ground truth, not from a
  language model. All 53 PDDL problems (23 tasks; no robot of task 414.2 can open the cabinet) are solved, but the released scorer accepts only 13 of 24 tasks: **FAIL**.
- **C. A free 7B model in place of GPT-4o**, 7 tasks. All prompts are answered, but no task gets a valid plan. This says
  nothing about GPT-4o.

Both criteria were fixed before the first run. The result is **partial**.

The sections "Steps" to "Limitations / notes" describe the first replication, with the files of the branch `osrr-replication` of our fork.
The files of this pull request are a shorter version of them; see "Checks for the pull request" at the end.

## Repository

- `scripts/pddlrun_llmseparate.py` (all planning stages), `scripts/plantocode.py` (plan to Python, also with GPT-4o),
  `scripts/execute_plan.py` (runs the code in AI2-THOR).
- `resources/`: 28 robot domains, `robots.py` (skills). `data/pythonic_plans/`: prompts. `data/final_test/`: tasks.
- `data/aithor_connect/`: robot skills and scorer, identical to those of SMART-LLM (IROS 2024, which we replicated before).
- Not included: baselines, ablations, category of each task, a script for Eff, recorded answers.

## Steps

1. **Paper.** arXiv 2409.20560v2, Table I, "Ours (GPT-4o)": SR 0.93 / 0.77 / 0.45 for compound / complex / vague tasks.
2. **Recorded answers.** Searched in the repository, its history, both branches, all 19 issues and the project page (prompts
   and videos only). Found: two PDDL problems with planner logs of 3 September 2024 in branch `previous`. Four of
   the benchmark tasks have GPT-4o logs in a fork of a third party (YejunCheon/AgentAI2Thor); they are not from the authors and were not used.
3. **Criterion, written before the first run** (not changed since):
   - A1: same outcome as the two planner logs. A2: all 28 robot domains are accepted, and one problem per skill is solved.
   - B: the released scorer gives TC:1 in at least 0.866 of the 24 tasks. TC (all goals reached) is what the paper calls SR.
     0.866 is the weighted SR of the paper for compound and complex tasks. It was known from SMART-LLM that the scorer
     rejects some correct plans.
   - C: reported only.
4. **Image.** Fast Downward at the submodule commit (2 jobs), ai2thor 5.0.0, headless Vulkan simulator. No build errors.
5. **Replacing GPT-4o.** A server on localhost recognises each prompt by its fixed text. In part B it answers from
   the ground truth (`docker/answers.py`); in part C it forwards to llama.cpp.
6. **Task files.** `pddlrun_llmseparate.py` loads only `FloorPlan<N>.json`: 24 of the 73 tasks. As shipped it can read two of
   those seven files (4 tasks), the others stop with a JSON error (`None`, missing `]`, empty line at the end). `docker/dataset.py` repairs a copy.
7. **Part A**, then a trial of B with one task (6.1, scored TC:1), then the **full demo** with A and B (65 minutes).
8. **Tasks that did not end.** Four plans of B reached our limit of 400 s, all while a robot was on its way to an object. A test of the released
   navigation step failed in 3 of 50 random starts with two or three robots, twice with "Agent 2 is
   blocking Agent 0" or similar, and in 0 of 50 with one robot. The four tasks were repeated once, see below.
9. **Part C.** llama.cpp b13636 with Qwen2.5-Coder-7B-Instruct Q4_K_M on the GPU, context 32768 tokens, on the 7 tasks of floor plans 6, 15
   and 414 (232,773 prompt and 46,904 answer tokens). A first attempt to execute the plans stopped with an error in our demo script
   (a task without code); it was corrected. The execution was then run with a limit of 60 s, too short, and again with 300 s. The last run is reported.
   The planner checks were repeated with the corrected image, with the same result; the full demo was not.

Containers ran with 2 CPU cores and builds with 2 jobs, on a computer that was busy with other work. Plans run on wall time, so times are
only indicative. The GPU stayed at or below 55 °C in all readings.

## Result

Part A:

```
[planner] recorded 1_1_20240903_191851_401134: authors exit 12 cost None, here exit 12 cost None, same actions: True
[planner] recorded 2_1_put_lettuce_in_fridge: authors exit 0 cost 5, here exit 0 cost 5, same actions: True
[planner] robot domains: 181/187 skill problems solved
[planner] derived from the ground truth: 196 subtasks of 69 tasks; solved with the domain the released script takes (robot1, robot2, ...): 196, with the domain of the robot of the data set: 194
[demo] part A (planner): A1 recorded outcomes PASS, A2 robot domains FAIL
```

The 6 failures are the 6 skills of robot 13: its domain uses the predicates `object-open`, `object-close` and `sliced` without declaring them.

Part B (full demo, one run per task):

```
[demo]  21.3 scored   solved=1 problems=1 plan_steps=4 steps_in_prompt=2 SR=0.00 TC=1.00 GCR=1.00 Exec=1.00 RU=0.80 GCR2=1.00 lost=0 FloorPlan21_physics 58 s  Wash the fork and put it in the bowl
[demo] mean of 24 tasks: SR=0.000 TC=0.542 GCR=0.833 Exec=0.763 RU=0.558 GCR2=0.750 TC2=0.750
[demo] RESULT: FAIL (part A, and TC >= 0.866 with given answers)
```

SR, TC, GCR, Exec and RU come from the released scorer; runs without a score count as 0. GCR2 and TC2 are ours
(`docker/score.py`): every goal condition counts once, and `BROKEN` is checked.

| | Paper, GPT-4o (compound / complex / vague) | B: given answers, released scorer | B: conditions counted once | C: local 7B model |
| --- | --- | --- | --- | --- |
| All goals reached (SR in the paper, TC in the code) | 0.93 / 0.77 / 0.45 | 0.542 (13/24) | 0.750 (18/24) | 0/7 |
| GCR | 0.94 / 0.83 / 0.48 | 0.833 | 0.750 | 0.000 |
| Exe | 1.00 / 1.00 / 0.93 | 0.763; 0.963 of the 19 scored runs | - | 0.057; 2 scored runs |
| RU | 0.91 / 0.87 / 0.71 | 0.558; not meaningful, see Notes | - | - |
| Eff | 0.90 / 0.67 / 0.65 | no script released | - | - |

**The columns do not measure the same thing.** The answers of B know the goal, so B is not a result of LaMMA-P. It shows what
the released planner, skills and scorer do with correct subtasks. The 11 tasks without TC:1:

| Tasks | Reason |
| --- | --- |
| 209.3, 303.1, 414.1 | Goal fulfilled, but a receptacle with two contents gives GCR 2.0, and the scorer wants exactly 1.0 |
| 209.1, 303.3 | Goal fulfilled, but the scorer has no rule for `BROKEN` |
| 6.1, 21.1, 21.2, 201.1 | Limit of 400 s reached |
| 21.4 | "Bread" is always the end piece `Bread_0`, which the toaster does not accept |
| 414.2 | The cabinet is closed and no robot of the task can open it (no plan was made) |

Other runs of part B, not counted in the table:

- The four tasks that reached the limit, repeated once with 600 s: 6.1 and 21.1 scored TC:1, 21.2 reached the goal in 550 s but got GCR 2.0, and
  201.1 failed, because `PutObject` chose a drawer that was closed.
- 6.1 also scored TC:1 in the trial before the demo (its files were not kept).
- 6.2 scored TC:1 in the demo and TC:0 when it was repeated with the final image and the default user (Exec 0.50).

Part C, 7 tasks: the local model gave a problem file that the validation stage could read in three tasks, and Fast Downward solved none of the three
(two have no solution, one is rejected with an error). All three have `(inaction robot)` in `:init`, as in the examples of the prompts, which blocks every action. In the other four tasks no plan file was
written. For three tasks the model still wrote code: two runs were scored (TC:0), one stopped because it looked for an object `plungerLocation`.

**What Table I would still need:** a paid GPT-4o key (and the model version of 2024), the category of each task (the files hold 73 tasks,
the paper has 70 in 30 / 20 / 20), ground-truth steps for RU and Eff with the script for Eff, a scorer that
accepts two contents and `BROKEN`, and a version of `execute_plan.py` with the right floor plan and transition counts.

## How to reproduce

First replication, with the local model of part C (`docker/run_llm.sh`), kept under a tag of our fork:

```bash
git clone -b osrr-first-replication https://github.com/OpenSourceRoboticsRepos/tasl-lab__LaMMA-P.git
cd tasl-lab__LaMMA-P
docker build -t lammap:first .
docker run --rm --gpus all -e NVIDIA_DRIVER_CAPABILITIES=all --network none lammap:first     # A and B, 65 minutes, exit code 1
```

Files of this pull request: see `docker/README.md`. Generated code should only be run in the container.

## Limitations / notes

- The paper also reports Llama 3.1 8B (SR 0.45 / 0.15 / 0.00), which could run locally. It was not used: Meta's own licence is not an
  open licence. The vague tasks and the other `*pddl*.json` files were only planned (part A), not executed.
- Start positions are random and each task ran once in the default demo, so single results can change.
- Findings in the released code (line numbers of commit 014ec98):
  - `execute_plan.py:43` writes `floor_no = 1` for every task. Unchanged, "Put the vase on the sofa" and "Place the laptop on the bed" ran in
    kitchen `FloorPlan1`: the first scored 0, the second crashed. The comment says that the log has no floor
    number; the older version in branch `previous` read it from the log.
  - `execute_plan.py:59-60` fixes the transition counts to 0 and 10. The scorer then gives SR:1 only when `append_trans_ctr` finds exactly one
    block. Code in the layout of the example in `plantocode.py` has more, so SR was 0 in every scored run of B, also with all goals reached.
  - `pddlrun_llmseparate.py:532`: the pattern that takes the actions out of the planner output wants exactly two arguments. Pick up, put and
    slice have three. In B, 103 of 158 actions reached the prompt of the combination stage; with the authors' own planner log it is 3 of 5.
    GPT-4o can guess the missing ones, because it also sees the first decomposition. Part B reads the complete planner logs instead.
  - `load_dataset` (line 925) renames the robots of a task to robot1, robot2, ..., and the domain is then chosen by that name. Robots 1 to 5 have
    all skills, so the planner does not enforce the skills of, for example, robot 25. They only appear in the text of the prompt.
  - All five example problems in the prompts are unsolvable as written. Three of them become solvable without `(inaction robot)` in `:init`. The text of the prompts
    asks for the opposite ("strictly as not inaction"), and the validation stage may repair it.
  - `allactionrobot.pddl` uses `:fluents`, which Fast Downward rejects. It is only a problem if an answer names this domain.
  - `validated_plan[idx]` (line 972) is a list per problem, not per task. With no validated problem the logs are not written (`list index out of range`),
    and `plantocode.py` skips the task. This happened in 4 of 7 tasks of part C.
  - The validation prompt of `plantocode.py` lists only five skills, without open, close, slice and break. In task 6.1 the local model
    called `SliceObject` undefined for this reason.
  - The paper describes a new attempt by the language model when the planner fails. No such loop was found in the scripts.
- Issues 13, 17, 18 and 19 of the repository also report that the tasks do not match the 70 of the paper.
- The commit of January 2026 "revert to original dataset" raised the number of tasks from 51 to 73.

## Checks for the pull request (2026-12-25)

The files of this pull request differ from those of the first replication:

- The short demo (planner checks and tasks 209.4 and 303.4) is the default; `--tasks all` runs the 24 tasks as before. Each criterion is printed with
  the same limits. The exit code only covers the working parts; `STRICT=1` asks for all criteria.
- The local model of part C and its server are not included. `--part llm` now sends the requests of the released scripts directly to OpenAI, with the key of the
  user, or to the server in `OPENAI_BASE_URL`.
- The two recorded planner logs are downloaded from the branch `previous` (d414b83) during the build instead of being copied, because the repository has no licence file.

Results with the new image (2.33 GB; first build 5.5 minutes, 2 jobs), built from a fresh clone with the submodule:

- **Planner part** (80 s): same lines as in the first replication. A1 PASS, A2 FAIL (only robot 13), exit code 0, and 1 with `STRICT=1`.
- **Short demo**, three runs. The first one used tasks 209.4 and 303.2: 209.4 scored TC:1, but 303.2 (four robots) stopped at the limit of 400 s with a robot on its way (9 minutes in total, exit
  code 0). We then replaced 303.2 by 303.4 as the default. The next two runs scored TC:1 in both tasks (3.5 and 3.7 minutes). Any plan can stop in this way, because the start positions are random.
- **Way with a key** (`--part llm`), task 209.4: tested with a server inside the container and a dummy key, not with OpenAI. The key arrived with the 10 requests, no result file
  contained it, and the plan ran afterwards without the key and scored TC:1. Without a key file the demo stops with a message.
- **Not repeated** with the new files: the 24 tasks.

Remarks on the code, checked again:

- **Floor plan.** No text in the READMEs or the issues asks the user to edit `execute_plan.py`. The script `run_llm.py`, and the planning script in branch `previous`, write
  `Floor Plan: N` to the log, and `execute_plan.py` read it there. `pddlrun_llmseparate.py` on `main` never wrote it, and since 394aefc (August 2025) `execute_plan.py` uses 1. The transition counts are fixed in the same
  commit, although the log still has them (`trans`, `min_trans`). Reading them would not change SR in our runs, because the plan blocks are counted in another way.
  With the new argument `--floor-plan` and the plans made for the run in `FloorPlan1`, task 209.4 (vase, sofa) scored TC:1 in 2 of 2 runs (0 in `FloorPlan1`), and task 303.4
  (laptop, bed; a crash in `FloorPlan1`) in 4 of 7. The other three stopped while a robot was on its way to an object (limit 300 s, and 180 s in the later runs). With the released script
  and the floor plan set by our demo, 8 of 8 runs of 303.4 scored TC:1. The two generated programs differ only in the line `floor_no`, and both load the same scene, so we think that the
  difference is chance (Fisher test, p = 0.08), but the runs are few. It is the navigation problem of step 8.
- **Pattern of the planner output.** The complete planner logs stay on disk, but no later prompt contains them. The combination prompt also holds the order of the subtasks and the
  first decomposition, so GPT-4o may add the missing actions; this could not be tested. With the changed pattern 158 of 158 actions pass in our 53 logs (released: 103) and 5 of 5
  in the logs of the authors (released: 3), and nothing else passes.
- **`(inaction robot)` in the examples of the prompts: not a remark any more.** The domain reads the predicate in the normal way, so the examples have no solution as written, but the text
  next to them says twice that the robot starts as "not inaction", and the validation stage can also repair it. The authors' recorded problems of 2024 have `(not (inaction ...))`. On the other hand, the
  GPT output quoted in issue #7 has `(inaction robot1)`, and the local 7B model copied it in all 7 tasks. Whether GPT-4o does so with the present prompts is not known.
- **Robots named robot1, robot2, ...: intended.** The numbers are the positions in the team, and the number of the agent in the simulator is the last character of the name. A side effect is that
  the planner uses the domains `robot1` to `robot5`, which have all skills; the real skills are only in the text of the prompts. `robot13.pddl` is therefore not read at present.
- **Shared robots (new).** `load_dataset` changes the name in the common list, so a robot that appears in several tasks of a file keeps its last name in all of them. With the
  repaired files 7 of the 24 tasks have wrong names, and in 4 of them (21.2, 21.4, 201.1, 209.3) two robots have the same name, so both would move the same agent. With `dict(...)` in line 924 all names
  are right. Our runs were not affected, because each task had its own file.
- **`robot13.pddl`** lacks three predicates: `object-open`, `object-close` and `sliced`. With them the 9 skills of the domain are solved (released: 0 of 9).
- **Task files.** `load_dataset` reads them with `json.loads`, so 21, 201, 209 and 303 stop at `None`, and 414 at the empty last line. This is so since the first commit. With `null` and without empty lines
  201, 209 and 414 load; 303 also needs a `]` in its last two lines, and the last line of 21 the two transition counts. With all repairs the seven files load (24 tasks).

## Reviewer note (2026-12-25)

- Counted again from the raw `execute.txt` files of the full demo: 19 of 24 tasks were scored, 13 of them with TC:1.
- Confirmed in the source: `robot13.pddl` uses `object-open` (line 92) without declaring it; `execute_plan.py` always writes `floor_no = 1`, `no_trans_gt = 0` and `max_trans = 10`; the scorer in `end_thread.py` adds one for every matching content, so two contents give GCR 2.0, and has no rule for `BROKEN`; the plan pattern in `pddlrun_llmseparate.py:532` accepts only actions with exactly two arguments.
- `partial`: planner, simulator and scorer run, but no number of Table I was reproduced, because GPT-4o was not used. The 13 of 24 tasks come from answers that know the goal and are not a result of LaMMA-P.
