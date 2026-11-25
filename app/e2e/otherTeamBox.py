# A pretend box that another team already saved to, for handover.mjs: firmware/sim/serve.py with a team id and a sound of
# theirs in its project. Its tempo is 77, so a test can tell whose beat was kept.
import asyncio
import json
import os
import sys

FIRMWARE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "firmware")
sys.path.insert(0, FIRMWARE)
from sim import serve  # noqa: E402

with open(os.path.join(FIRMWARE, "CIRCUITPY", "project.json")) as f:
    project = json.load(f)
project["name"] = "The other team"
project["brief"] = {"team": "them5678"}
project["sounds"]["theirs"] = {"wave": "saw", "pitch": 222, "decay_ms": 200, "volume": 0.5}
project["pads"][0] = "theirs"
project["beat"]["tempo"] = 77
make = serve.SimBox
serve.SimBox = lambda **options: make(json.dumps(project), **options)
asyncio.run(serve.main())
