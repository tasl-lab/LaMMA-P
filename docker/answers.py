"""Answers for every request of the released scripts, derived from the ground truth of the task.

They take the place of GPT-4o in the default demo. They know the goal, so they say nothing about
the language model; they test the PDDL domains, the planner, the robot skills and the scorer.
"""
import re

OPENABLE = {"Fridge", "Drawer", "Cabinet", "Microwave"}
STATES = {"OFF": ("SwitchOff", "switch-off"), "ON": ("SwitchOn", "switch-on"), "OPENED": ("OpenObject", "object-open"),
          "CLOSED": ("CloseObject", "object-close"), "BROKEN": ("BreakObject", "break")}
FUNCTIONS = {x.lower(): x for x in ("GoToObject", "PickupObject", "PutObject", "SwitchOn", "SwitchOff", "OpenObject",
                                    "CloseObject", "BreakObject", "SliceObject", "CleanObject")}
PLAN_LINE = re.compile(r"^(\w+ robot\d.*) \(\d+\)$", re.M)


def subtasks(goals, skills):
    """Turns the ground truth into single-robot subtasks: dicts with name, robot (1...), goal, objects.

    `skills` is the list of skill lists of the robots of the task. Raises LookupError when no robot has
    the skills, and ValueError for a goal that has no PDDL counterpart.
    """
    result, place = [], {}

    def add(name, needed, goal, *objects):
        for number, has in enumerate(skills, 1):
            if set(needed) <= set(has):
                break
        else:
            raise LookupError(f"no robot can {name} ({'+'.join(needed)})")
        result.append({"name": f"s{len(result) + 1:02d}_{name}", "robot": number, "objects": objects,
                       "goal": [g.replace("ROBOT", f"robot{number}") for g in goal],
                       "place": {o: place.get(o, o + "location") for o in objects}})

    def act(state, thing):
        skill, fact = STATES[state]
        add(f"{fact.replace('-', '_')}_{thing}", [skill], [f"({fact} ROBOT {thing})"], thing)

    def put(thing, target):
        if target in OPENABLE:
            act("OPENED", target)
        add(f"put_{thing}_{target}", ["PickupObject", "PutObject"],
            [f"(at-location {thing} {target})", f"(not (holding ROBOT {thing}))"], thing, target)
        place[thing] = target
        if target in OPENABLE:
            act("CLOSED", target)

    def cook(thing):
        device = "Toaster" if thing == "Bread" else "Microwave"
        if thing == "Bread":
            add("slice_Bread", ["SliceObject"], ["(sliced Bread)"], "Bread")
        put(thing, device)
        act("ON", device)
        act("OFF", device)
        if device in OPENABLE:
            act("OPENED", device)

    for goal in goals:  # first slice and cook, then move, then switch
        sliced = goal["contains"] or [goal["name"]]
        for thing in sliced if str(goal["state"]).upper() == "SLICED" else ():
            add(f"slice_{thing}", ["SliceObject"], [f"(sliced {thing})"], thing)
        if goal["state"] == "COOKED":
            cook(goal["name"])
    for goal in goals:
        for thing in goal["contains"]:
            put(thing, goal["name"])
    for goal in goals:
        if goal["state"] in STATES:
            act(goal["state"], goal["name"])
        elif goal["state"] == "HOT":
            act("ON", "CoffeeMachine")
        elif str(goal["state"]).upper() not in ("NONE", "SLICED", "COOKED"):
            raise ValueError(f"state {goal['state']} has no PDDL counterpart")
    return result


def problem(sub, domain=None):
    """PDDL problem file of one subtask. Default domain: robot<number in the team>, as the released script."""
    robot = f"robot{sub['robot']}"
    names = sorted(set(sub["objects"]) | set(sub["place"].values()) | {"start"})
    where = "\n    ".join(f"(at-location {o} {p})" for o, p in sub["place"].items())
    goal = "\n      ".join(sub["goal"])
    return (f"(define (problem {sub['name']})\n  (:domain {domain or robot})\n  (:objects\n    {robot} - robot\n"
            f"    {' '.join(names)} - object\n  )\n  (:init\n    (at {robot} start)\n    {where}\n"
            f"    (not (inaction {robot}))\n  )\n  (:goal\n    (and\n      {goal}\n    )\n  )\n)")


class Given:
    """One task: answers the prompts of pddlrun_llmseparate.py and plantocode.py."""

    def __init__(self, goals, skills, workspace):
        self.subs = subtasks(goals, skills)
        self.names = {}
        for sub in self.subs:
            self.names.update({o.lower(): o for o in sub["objects"]})
        self.plans = workspace / "resources/validated_subtask"
        self.steps = self.shown = 0

    def answer(self, stage, prompt):
        return getattr(self, stage)(prompt)

    def decomposition(self, _prompt):
        return "# GENERAL TASK DECOMPOSITION\n" + "\n".join(
            f"# SubTask {i}: {s['name']}" for i, s in enumerate(self.subs, 1))

    def allocation(self, _prompt):
        return "\n".join(f"# SubTask {i} is assigned to Robot {s['robot']}." for i, s in enumerate(self.subs, 1))

    def summary(self, _prompt):
        blocks = [f"#SubTask {i}: {s['name']}\n\nAssigned Robot: Robot {s['robot']}\n"
                  f"Objects Involved: {', '.join(s['objects'])}\n" for i, s in enumerate(self.subs, 1)]
        return "\n".join(blocks) + "\n#Sequence of Operations\n\n    One after the other.\n"

    def problem(self, prompt):
        text = prompt.rsplit("Subtask examination from action perspective:", 1)[1]
        return problem(self.subs[int(re.search(r"SubTask (\d+)", text)[1]) - 1])

    def validation(self, prompt):
        return prompt.split("Problem Description:\n", 1)[1].split("\n\nValidate the preconditions", 1)[0]

    def combination(self, prompt):
        """Reads the planner logs, because the prompt lacks part of the actions (counted in `shown`)."""
        lines, time = [], 0
        for path in sorted(self.plans.glob("*_plan.txt")):
            steps = PLAN_LINE.findall(path.read_text())
            self.steps += len(steps)
            lines.append(f"; {path.stem[4:-5]}")
            for step in steps:
                action, *words = step.split()
                words = [self.names.get(w.removesuffix("location"), w) for w in words]
                lines.append(f"{time}.000: ({FUNCTIONS[action]} {' '.join(words)})")
                time += 1
        self.shown = len(PLAN_LINE.findall(prompt.split("allocation examination", 1)[0]))
        return "\n".join(lines)

    def matching(self, prompt):
        return prompt.split("no exception.\n\n", 1)[1]

    def code(self, prompt):
        """Same layout as the example in the prompt of plantocode.py."""
        plan = prompt.rsplit("Complete PDDL Plan: ", 1)[1].split("\n\n# IMPORTANT", 1)[0]
        blocks, calls = [], []
        for number, part in enumerate(re.split(r"^; ", plan, flags=re.M)[1:], 1):
            name, body = part.split("\n", 1)
            blocks.append(f"def {name}(robots):\n    # Task: {name}")
            for action, robot, *words in re.findall(r"\((\w+) robot(\d) (\w+)(?: (\w+))?\)", body):
                words = [w for w in words if w][:2 if action == "PutObject" else 1]
                blocks[-1] += f"\n    {action}(robots[{int(robot) - 1}], {', '.join(map(repr, words))})"
            thread = f"task{number}_thread"
            calls.append(f"{thread} = threading.Thread(target={name}, args=(robots,))\n\n"
                         f"# Start\n{thread}.start()\n\n# Wait\n{thread}.join()")
        end = "# Done\naction_queue.append({'action':'Done'})\n\ntask_over = True\ntime.sleep(5)"
        return "\n\n".join([*blocks, *calls, end])

    def repair(self, prompt):
        return prompt.split("Generated code to fix:\n", 1)[1].split("\n\nPlease analyze this code and:", 1)[0]

    def check(self, _prompt):
        return "VALID: true\nISSUES: \nSUGGESTIONS: "
