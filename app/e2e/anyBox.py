# The pretend box handover.mjs plugs in: firmware/sim/serve.py, holding the project.json in PROJECT_FILE each time it is
# plugged in. With no such file it is a box fresh from the flash tool. A file that is not JSON is a box that lost its work.
import asyncio
import os
import sys

FIRMWARE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "firmware")
sys.path.insert(0, FIRMWARE)
from sim import serve  # noqa: E402

PROJECT_FILE = os.environ["PROJECT_FILE"]
make = serve.SimBox


def plugged_in(**options):
    if not os.path.exists(PROJECT_FILE):
        return make(**options)
    with open(PROJECT_FILE) as f:
        return make(f.read(), **options)


serve.SimBox = plugged_in
asyncio.run(serve.main())
