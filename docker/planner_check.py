"""Part A of the demo (CPU only): Fast Downward on the PDDL files of the authors.

A1  the two problems with recorded planner logs in branch "previous" (downloaded by the Dockerfile)
A2  the 28 robot domains, one problem per skill of resources/robots.py
Then, without a verdict: the example problems in the prompts and in resources/, and one problem per
subtask derived from the ground truth of every task (docker/answers.py).
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import answers
import dataset

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from resources.robots import robots  # noqa: E402

PLANNER = Path("/opt/downward/fast-downward.py")
RECORDED = Path("/opt/recorded")
GOALS = {"GoToObject": "(at ROBOT thing)", "PickupObject": "(holding ROBOT thing)",
         "PutObject": "(at-location thing place)", "SwitchOn": "(switch-on ROBOT thing)",
         "SwitchOff": "(switch-off ROBOT thing)", "OpenObject": "(object-open ROBOT thing)",
         "CloseObject": "(object-close ROBOT thing)", "BreakObject": "(break ROBOT thing)", "SliceObject": "(sliced thing)"}


def outcome(log, code):
    cost = re.search(r"Plan cost: (\d+)", log)
    return code, int(cost[1]) if cost else None, sorted(answers.PLAN_LINE.findall(log))


def plan(domain, problem):
    """Same command as run_planners() in scripts/pddlrun_llmseparate.py."""
    with tempfile.TemporaryDirectory() as work:
        run = subprocess.run([PLANNER, "--alias", "seq-opt-lmcut", domain, problem], cwd=work,
                             capture_output=True, text=True, timeout=300, check=False)
    return outcome(run.stdout, run.returncode), run.stdout + run.stderr


def plan_text(domain, text):
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "problem.pddl"
        path.write_text(text)
        return plan(domain, path)


def domain_file(name):
    return ROOT / f"resources/{name}.pddl"


def recorded():
    good = len(list(RECORDED.glob("*.pddl"))) == 2
    for path in sorted(RECORDED.glob("*.pddl")):
        log = path.with_name(path.stem + "_plan.txt").read_text()
        theirs = outcome(log, int(re.search(r"search exit code: (\d+)", log)[1]))
        domain = re.search(r":domain (\w+)", path.read_text())[1]
        ours, _ = plan(domain_file(domain), path)
        good &= theirs[:2] == ours[:2]
        print(f"[planner] recorded {path.stem}: authors exit {theirs[0]} cost {theirs[1]}, "
              f"here exit {ours[0]} cost {ours[1]}, same actions: {theirs[2] == ours[2]}")
    return good


def domains():
    """Returns the robots whose domain fails for at least one skill."""
    solved, total, bad = 0, 0, set()
    for number, robot in enumerate(robots, 1):
        path = domain_file(f"robot{number}")
        actions = {a.lower() for a in re.findall(r":action (\w+)", path.read_text())}
        skills = {s for s in robot["skills"] if s in GOALS}
        for skill in sorted(skills):
            # PutObject needs PickupObject, or an object that is already in the hand
            held = "(holding robot thing)" if skill == "PutObject" else ""
            text = (f"(define (problem p) (:domain robot{number}) (:objects robot - robot thing place start - object)"
                    f"(:init (at robot start) (at-location thing start) {held}) (:goal (and {GOALS[skill]})))")
            result, log = plan_text(path, text.replace("ROBOT", "robot"))
            total += 1
            solved += result[0] == 0
            if result[0]:
                if number not in bad:  # the same message for every skill
                    why = " ".join(log[log.find("Undeclared predicate"):].split()[:4]) if "Undeclared" in log else ""
                    print(f"[planner] robot{number}.pddl {skill}: planner exit {result[0]} {why}")
                bad.add(number)
        extra = {a for a in GOALS if a.lower() in actions} - skills
        if extra:
            print(f"[planner] robot{number}.pddl allows {sorted(extra)}, which robots.py does not list")
    print(f"[planner] robot domains: {solved}/{total} skill problems solved")
    return bad


def examples():
    found = []
    for path in sorted((ROOT / "data/pythonic_plans").glob("*problem.py")):
        text = path.read_text()
        for match in re.finditer(r"^\(define \(problem.*?^\)", text, re.S | re.M):
            found.append((f"{path.stem} line {text[:match.start()].count(chr(10)) + 1}", match[0]))
    found += [(p.name, p.read_text()) for p in sorted((ROOT / "resources").glob("*problem.pddl"))]
    for name, text in found:
        domain = domain_file(re.search(r":domain (\w+)", text)[1])
        if not domain.is_file():
            print(f"[planner] example {name}: domain {domain.stem} is not in resources/")
            continue
        result, log = plan_text(domain, text)
        why = [x for x in log.splitlines() if re.search(r"rror|No relaxed|undefined|Undeclared|arity|mismatch", x)]
        print(f"[planner] example {name}: exit {result[0]} cost {result[1]} {why[:2]}")


def derived():
    loadable, others = dataset.files(ROOT)
    for path in loadable:  # as load_dataset() in scripts/pddlrun_llmseparate.py, which also stops at an empty line
        good = 0
        for line in path.read_text().splitlines():
            try:
                good += len(json.loads(line)) >= 5
            except json.JSONDecodeError as error:
                print(f"[planner] {path.name}: the released script stops at line {good + 1}: {error}")
                break
    tasks = dataset.load(loadable) + dataset.load(others)
    print(f"[planner] data set: {len(tasks)} tasks, {sum(t['valid'] for t in tasks)} complete and valid JSON lines")
    count = dict.fromkeys(("tasks", "subtasks", "solved", "solved_own"), 0)
    for task in tasks:
        team = task["entry"]["robot list"]
        try:
            subs = answers.subtasks(task["entry"]["object_states"], [robots[r - 1]["skills"] for r in team])
        except (LookupError, ValueError) as error:
            print(f"[planner] {task['id']}: {error}")
            continue
        count["tasks"] += 1
        for sub in subs:
            own = f"robot{team[sub['robot'] - 1]}"
            count["subtasks"] += 1
            count["solved"] += plan_text(domain_file(f"robot{sub['robot']}"), answers.problem(sub))[0][0] == 0
            count["solved_own"] += plan_text(domain_file(own), answers.problem(sub, own))[0][0] == 0
    print(f"[planner] derived from the ground truth: {count['subtasks']} subtasks of {count['tasks']} tasks; solved "
          f"with the domain the released script takes (robot1, robot2, ...): {count['solved']}, "
          f"with the domain of the robot of the data set: {count['solved_own']}")


def main():
    """Returns (A1 passed, set of robots with a rejected domain)."""
    a1, bad = recorded(), domains()
    examples()
    derived()
    return a1, bad


if __name__ == "__main__":
    main()
