"""Headless demo of LaMMA-P: the released scripts, unchanged, with GPT-4o replaced by given answers.

    python docker/lammap_demo.py                       planner checks and two tasks in AI2-THOR
    python docker/lammap_demo.py --tasks all           planner checks and the 24 tasks (about 65 minutes)
    python docker/lammap_demo.py --part planner        planner checks only, no GPU
    python docker/lammap_demo.py --part given --tasks 6.1,21
    python docker/lammap_demo.py --part llm --stage generate --tasks 6    GPT-4o, see docker/README.md
    python docker/lammap_demo.py --part llm --stage execute --tasks 6     run those plans, no key needed

The given answers are derived from the ground truth, so they say nothing about the language model. A small
HTTP server on localhost returns them in place of api.openai.com. Every task gets its own workspace (a copy
of scripts/, data/ and resources/) whose test file holds only that task. Results go to DEMO_OUT, or to a
temporary directory.

The exit code only tells whether the working parts work; STRICT=1 asks for every criterion.
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import answers
import dataset
import planner_check
import score

ROOT = Path(__file__).resolve().parents[1]
KEY = Path("/run/api_key.txt")  # mounted by the user, only for --part llm --stage generate
# Fixed text of each prompt in scripts/pddlrun_llmseparate.py and scripts/plantocode.py. Order matters.
STAGES = (("repair", "You are a Python code validator and fixer"),
          ("check", "You are a Python code validator for AI2-THOR"),
          ("code", "# Now translate the following complete plan:"),
          ("reformat", "The following subtask description needs to be reformatted"),
          ("matching", "modify and only modify the plan"),
          ("combination", "you are robot allocation expert, Your task is"),
          ("validation", "Check and return only the validated problem file."),
          ("problem", "stop generating after the Problem file generation is done."),
          ("summary", " finish the problem content summary strictly following"),
          ("decomposition", "Decompose and parallel subtasks where ever possible."),
          ("allocation", "\n# SOLUTION\n"))
SCORE = re.compile(r"SR:(\S+), TC:(\S+), GCR:(\S+), Exec:(\S+), RU:(\S+)")
KEYS = ("SR", "TC", "GCR", "Exec", "RU", "GCR2")
DEFAULT = "209.4,303.4"
KNOWN = {13}  # resources/robot13.pddl uses predicates that it does not declare
NEEDED = 0.866  # weighted SR of Table I, GPT-4o, compound (30 tasks, 0.93) and complex (20 tasks, 0.77)


class Server(ThreadingHTTPServer):
    """Answers POST /v1/chat/completions with the answers of `given`."""
    given = None
    records = ()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        """Keep the demo output readable."""

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = request["messages"][-1]["content"]
        stage = next(name for name, text in STAGES if text in prompt)
        text = self.server.given.answer(stage, prompt)
        self.server.records.append({"stage": stage, "prompt_characters": len(prompt), "answer": text})
        body = json.dumps({"id": "given", "object": "chat.completion", "created": 0, "model": "given",
                           "choices": [{"index": 0, "finish_reason": "stop",
                                        "message": {"role": "assistant", "content": text}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(command, cwd, log, env, limit):
    """Runs a released script; returns 'ok', 'crashed' or 'timeout'.

    When a plan raises, the simulator thread of the released code never ends, so the process is
    stopped 15 s after a traceback of the main thread.
    """
    with open(log, "w") as out:
        process = subprocess.Popen(command, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, env=env,
                                   start_new_session=True)
        end, state = time.time() + limit, "ok"
        while process.poll() is None:
            time.sleep(1)
            text = log.read_text(errors="replace")
            if state == "ok" and re.search(r"(?<!:\n)Traceback \(most recent call last\)", text):
                state, end = "crashed", min(end, time.time() + 15)
            if time.time() > end:
                state = "timeout" if state == "ok" else state
                break
        try:
            os.killpg(process.pid, signal.SIGKILL)  # also ends a simulator left behind
        except ProcessLookupError:
            pass
        process.wait()
    return "crashed" if state == "ok" and process.returncode else state


def generate(server, task, work, env, given):
    """scripts/pddlrun_llmseparate.py and scripts/plantocode.py; the plan lands in <work>/logs/<name>/."""
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    for name in ("scripts", "data", "resources"):
        shutil.copytree(ROOT / name, work / name)
    (work / "downward").symlink_to(planner_check.PLANNER.parent)
    if given:
        (work / "api_key.txt").write_text("no-key")  # placeholder, the server ignores it
    else:
        (work / "api_key.txt").symlink_to(KEY)  # a link: the key itself is never copied to the results
    (work / f"data/final_test/FloorPlan{task['floor']}.json").write_text(json.dumps(task["entry"]) + "\n")
    if given:
        server.records = []
        skills = [planner_check.robots[r - 1]["skills"] for r in task["entry"]["robot list"]]
        try:
            server.given = answers.Given(task["entry"]["object_states"], skills, work)
        except LookupError as error:  # the ground truth needs a skill that the team lacks
            return {"generate": str(error)}
    state = run([sys.executable, "scripts/pddlrun_llmseparate.py", "--floor-plan", str(task["floor"])],
                work, work / "pddlrun.txt", env, 1200)
    if state == "ok":
        state = run([sys.executable, "scripts/plantocode.py", "--logs-dir", "./logs"], work, work / "plantocode.txt",
                    env, 900)
    if given:
        (work / "answers.json").write_text(json.dumps(server.records, indent=1))
    text = (work / "pddlrun.txt").read_text()
    rate = re.search(r"completion rate: (\d+)/(\d+)", text)
    row = {"generate": state, "solved": int(rate[1]) if rate else 0, "problems": int(rate[2]) if rate else 0}
    if given:
        row.update(plan_steps=server.given.steps, steps_in_prompt=server.given.shown)
    return row


def execute(work, env, task, limit, released_floor):
    """scripts/execute_plan.py; reads the line of the released scorer."""
    folder = next((work / "logs").iterdir())
    log, final = work / "execute.txt", work / "final_objects.json"
    env = dict(env, DEMO_STATE=str(final))
    if not released_floor:
        env["DEMO_FLOOR"] = str(task["floor"])
    state = run([sys.executable, "scripts/execute_plan.py", "--command", folder.name], work, log, env, limit)
    match = SCORE.search(log.read_text(errors="replace"))
    for frames in folder.glob("*/"):  # one PNG per camera and step: keep the last top view
        images = sorted(frames.glob("*.png")) if frames.is_dir() else []
        if frames.name == "top_view" and images:
            shutil.copy(images[-1], folder / "last_top_view.png")
        if images:
            shutil.rmtree(frames)
    result = dict(zip(KEYS, map(float, match.groups()))) if match else {}
    if final.is_file():
        end = json.loads(final.read_text())
        result.update(lost=len(end["lost"]), scene=end["scene"])
        if match:
            result["GCR2"] = score.recall(task["entry"]["object_states"], end["objects"])
    # execute_plan.py ends with code 0 even when the plan failed: the score line decides.
    result["state"] = "scored" if match else ("no score" if state == "ok" else state)
    return result


def benchmark(args, out):
    """Every chosen task, one run. Returns the rows and the number of tasks of the data set."""
    tasks = dataset.load(dataset.files(ROOT)[0])
    total = len(tasks)
    chosen = [] if args.tasks == "all" else [x for x in args.tasks.split(",") if x]
    tasks = [t for t in tasks if not chosen or t["id"] in chosen or str(t["floor"]) in chosen]
    given = args.part != "llm"
    if not given and args.stage != "execute" and not KEY.is_file():
        sys.exit(f"--part llm needs your OpenAI key in {KEY}, see docker/README.md")
    thor = {"platform": "CloudRendering", "width": args.size, "height": args.size}
    env = dict(os.environ, PATH=f"{ROOT / 'docker/novideo'}:{os.environ['PATH']}", PYTHONPATH=str(ROOT / "docker/hook"),
               DEMO_THOR=json.dumps(thor))
    server = None
    if given:
        server = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        env["OPENAI_BASE_URL"] = f"http://127.0.0.1:{server.server_port}/v1"
    rows = []
    for task in tasks:
        work = out / f"{args.part}_{task['id']}"
        started, row = time.time(), {"id": task["id"], "task": task["entry"]["task"]}
        if args.stage != "execute":
            row.update(generate(server, task, work, env, given))
        if args.stage != "generate" and any((work / "logs").glob("*/code_plan.py")):
            row.update(execute(work, env, task, args.limit, args.released_floor))
        elif args.stage == "execute":
            row["state"] = "no code"
        row["seconds"] = round(time.time() - started)
        rows.append(row)
        values = " ".join(f"{k}={row[k]}" for k in ("solved", "problems", "plan_steps", "steps_in_prompt") if k in row)
        scores = " ".join(f"{k}={row[k]:.2f}" for k in KEYS if k in row)
        print(f"[demo] {row['id']:>5} {row.get('state', row.get('generate')):8} {values} {scores} "
              f"lost={row.get('lost', '-')} {row.get('scene', '')} {row['seconds']} s  {row['task']}", flush=True)
        (out / f"results_{args.part}_{args.stage}.json").write_text(json.dumps(rows, indent=1))
    if server:
        server.shutdown()
    if args.stage != "generate" and rows:
        means = {k: sum(r.get(k, 0) for r in rows) / len(rows) for k in KEYS}
        means["TC2"] = sum(r.get("GCR2", 0) == 1 for r in rows) / len(rows)
        print(f"[demo] mean of {len(rows)} tasks: " + " ".join(f"{k}={v:.3f}" for k, v in means.items()))
        print("[demo] SR, TC, GCR, Exec, RU: released scorer (unscored runs count as 0). GCR2, TC2: docker/score.py")
    return rows, total


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--part", choices=("all", "planner", "given", "llm"), default="all")
    parser.add_argument("--stage", choices=("both", "generate", "execute"), default="both")
    parser.add_argument("--tasks", default=DEFAULT, help="all, or comma-separated ids or floors, e.g. 21.5,6")
    parser.add_argument("--size", type=int, default=300, help="image size in pixels (released code: 1000)")
    parser.add_argument("--limit", type=int, default=400, help="seconds allowed for one plan")
    parser.add_argument("--released-floor", action="store_true", help="keep FloorPlan1 for every task")
    args = parser.parse_args()
    out = Path(os.environ.get("DEMO_OUT") or tempfile.mkdtemp(prefix="lammap_"))
    print(f"[demo] results in {out}", flush=True)
    if args.part == "llm":
        benchmark(args, out)
        return
    criteria, working = [], True
    if args.part in ("all", "planner"):
        a1, bad = planner_check.main()
        criteria += [("A1 the two recorded planner logs give the same outcome", a1),
                     ("A2 the planner accepts the 28 robot domains", not bad)]
        working = a1 and bad <= KNOWN
    if args.part != "planner":
        args.part = "given"
        rows, total = benchmark(args, out)
        # Task 414.2 has no plan (no robot of its team can open the cabinet), so it has no problem to solve.
        working = (working and any(r.get("state") == "scored" for r in rows)
                   and all(r["generate"] == "ok" and r["solved"] == r["problems"] > 0 or r["id"] == "414.2" for r in rows))
        rate = sum(r.get("TC", 0) for r in rows) / max(len(rows), 1)
        criteria.append((f"B  the released scorer gives TC:1 in at least {NEEDED} of the {total} tasks (given answers)",
                         rate >= NEEDED if len(rows) == total else None))
    for text, good in criteria:
        print(f"[demo] {'not judged' if good is None else 'PASS' if good else 'FAIL'}: {text}")
    strict = os.environ.get("STRICT") == "1"
    good = all(good for _, good in criteria) if strict else working
    print("[demo] No language model was used, so this says nothing about Table I of the paper.")
    print(f"[demo] {'all criteria (STRICT=1)' if strict else 'working parts (planner, simulator, scorer)'}: "
          f"{'OK' if good else 'NOT OK'}", flush=True)
    sys.exit(not good)


if __name__ == "__main__":
    main()
