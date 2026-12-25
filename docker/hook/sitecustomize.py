"""Loaded by Python at start (PYTHONPATH), so that the released scripts can stay unchanged.

DEMO_THOR   JSON with extra arguments for ai2thor's Controller, e.g. {"platform": "CloudRendering"}.
DEMO_FLOOR  floor plan of the task. scripts/execute_plan.py writes `floor_no = 1` for every task; with
            this variable the reset goes to the floor plan of the data set instead.
DEMO_STATE  file that receives the final objects of the simulator, for docker/score.py, and the
            actions of the plan that were still queued when the released code stopped its action thread.
"""
import atexit
import json
import os
import sys


def patch_controller(extra, floor):
    from ai2thor.controller import Controller
    init, reset = Controller.__init__, Controller.reset

    def new_init(self, *args, **kwargs):
        init(self, *args, **{**kwargs, **extra})

    def new_reset(self, scene=None, **kwargs):
        if floor and scene == "FloorPlan1":
            scene = f"FloorPlan{floor}"
        return reset(self, scene, **kwargs)

    Controller.__init__, Controller.reset = new_init, new_reset


def save_state():
    script = sys.modules.get("__main__")
    controller = getattr(script, "c", None)
    path = os.environ.get("DEMO_STATE")
    if path and hasattr(controller, "last_event"):
        with open(path, "w") as out:
            queued = [x["action"] for x in getattr(script, "action_queue", []) if x["action"] != "Done"]
            json.dump({"objects": controller.last_event.metadata["objects"], "lost": queued,
                       "scene": controller.last_event.metadata["sceneName"]}, out)


if os.environ.get("DEMO_THOR"):
    patch_controller(json.loads(os.environ["DEMO_THOR"]), os.environ.get("DEMO_FLOOR"))
atexit.register(save_state)
