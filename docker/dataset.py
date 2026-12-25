"""Loads the tasks of data/final_test, with the repairs they need. Only valid JSON lines are untouched.

Repairs: `None` -> `null`; missing `]`; missing transition counts; names that can never match an
AI2-THOR object (see NAMES); "cabinet" without expected content.
"""
import json
import re
from pathlib import Path

NAMES = {"CoffeeTable,": "CoffeeTable", "CellPhone ": "CellPhone", "GarbageCan ": "GarbageCan",
         "cabinet": "Cabinet", "lettuce": "Lettuce", "Labtop": "Laptop", "Pensil": "Pencil"}


def files(root):
    """FloorPlan<N>.json (the only names the released script can load) first, then the others."""
    found = sorted((Path(root) / "data/final_test").glob("FloorPlan*.json"),
                   key=lambda p: (not p.stem[9:].isdigit(), int(re.search(r"\d+", p.stem)[0]), p.stem))
    return [p for p in found if p.stem[9:].isdigit()], [p for p in found if not p.stem[9:].isdigit()]


def load(paths):
    """Returns a list of dicts: id ("21.5", "15vague.2"), floor, entry, valid (JSON as shipped), renamed."""
    tasks = []
    for path in paths:
        lines = [x for x in path.read_text().splitlines() if x.strip()]
        for number, line in enumerate(lines, 1):
            try:
                valid = len(json.loads(line)) == 5
            except json.JSONDecodeError:
                valid = False
            text = re.sub(r": None\b", ": null", line).replace('}, "trans"', '}], "trans"').replace("}]], ", "}], ")
            entry = json.loads(text)
            entry.setdefault("trans", 0)
            if len(entry) < 5:
                entry["max_trans"] = entry["trans"]
            before = json.dumps(entry)
            for goal in entry["object_states"]:
                goal["name"] = NAMES.get(goal["name"], goal["name"])
                goal["contains"] = [NAMES.get(x, x) for x in goal["contains"]]
                if goal["name"] == "Cabinet" and not goal["contains"]:
                    goal["contains"] = ["Plunger"]
            tasks.append({"id": f"{path.stem[9:]}.{number}", "floor": int(re.search(r"\d+", path.stem)[0]),
                          "entry": entry, "valid": valid, "renamed": json.dumps(entry) != before})
    return tasks
