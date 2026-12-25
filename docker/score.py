"""Second score, next to the upstream one: every goal condition counts once.

data/aithor_connect/end_thread.py counts one goal per ground-truth entry but adds one completion
per matching object and content. A plate that holds the egg AND the tomato gives GCR = 2.0, and
the test `gcr == 1.0` then fails. It also has no rule for the state "BROKEN". Here GCR is the
fraction of conditions that hold (each expected content and each state is one condition), as the
text of the paper says; the transition count (RU) is taken from the upstream line.
"""
STATES = {
    "SLICED": lambda o: o["isSliced"], "BROKEN": lambda o: o["isBroken"],
    "ON": lambda o: o["isToggled"], "OFF": lambda o: not o["isToggled"],
    "HOT": lambda o: o["temperature"] == "Hot", "COOKED": lambda o: o["isCooked"],
    "OPENED": lambda o: o["isOpen"], "CLOSED": lambda o: not o["isOpen"],
    "PICKED": lambda o: o["isPickedUp"],
}


def recall(goals, objects):
    """Goal condition recall in [0, 1]; 1 when there is no goal (FloorPlan414 task 1), as upstream."""
    held = []
    for goal in goals:
        same = [o for o in objects if goal["name"] in o["name"]]
        for content in goal["contains"]:
            held.append(any(content in i for o in same for i in o["receptacleObjectIds"] or []))
        if goal["state"] in STATES:
            held.append(any(STATES[goal["state"]](o) for o in same))
    return sum(held) / len(held) if held else 1.0
