# Run a pretend box that 313 Studio can connect to while the real hardware is not here.
#   python3 firmware/sim/serve.py            then open the app at  http://localhost:5173/?sim=ws://localhost:8313
# Each browser connection gets its own fresh box. Nothing leaves this computer (it only listens on 127.0.0.1).
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sim.serial import SimSerial  # noqa: E402
from sim.simbox import SimBox  # noqa: E402
from sim.websocket import handshake_response, read_frame, text_frame  # noqa: E402

PORT = int(os.environ.get("PORT", "8313"))      # the preview launcher may pick another free port
STEP = 0.02          # seconds of real time between ticks


async def handle(reader, writer):
    try:
        request = (await reader.readuntil(b"\r\n\r\n")).decode(errors="replace")
    except asyncio.IncompleteReadError:     # a port check connected and hung up
        writer.close()
        return
    reply = handshake_response(request)
    if reply is None:
        writer.close()
        return
    writer.write(reply)
    box = SimBox(boot=True)
    port = SimSerial(box)
    print("browser connected: new box on disk", box.root)
    pending = b""
    try:
        while True:
            try:
                pending += await asyncio.wait_for(reader.read(65536), STEP)
            except asyncio.TimeoutError:
                pass
            else:
                if not pending:
                    break
            frame = read_frame(pending)
            while frame:
                opcode, payload, pending = frame
                if opcode == 8:
                    return
                if opcode == 1:
                    port.write(payload.decode())
                frame = read_frame(pending)
            port.tick(STEP)
            out = port.read()
            if out:
                writer.write(text_frame(out))
                await writer.drain()
    except (ConnectionError, asyncio.IncompleteReadError):
        pass
    finally:
        box.close()
        writer.close()
        print("browser left")


async def main():
    server = await asyncio.start_server(handle, "127.0.0.1", PORT)
    print("pretend box listening on ws://localhost:%d" % PORT)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
