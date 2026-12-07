"""Loopback TCP stream impairment for Windows-native MQTT trials."""
import asyncio,os
import json
import time
from pathlib import Path

CONTROL = Path("results/proxy-profile.json")
# One delay per forwarded stream chunk, rate cap per direction (bytes/s).
LIMITS = {"normal": (.005, 2500000), "weak": (.10, 32000), "severe": (.35, 4000)}

def profile():
    try:
        return json.loads(CONTROL.read_text())["profile"]
    except FileNotFoundError:
        return "normal"

async def session(reader, writer):
    upstream = None
    tasks = []
    try:
        if profile() == "offline":
            return
        remote, upstream = await asyncio.open_connection("127.0.0.1", int(os.getenv("ALLERLINK_BROKER_PORT","1883")))
        async def forward(src, dst):
            while chunk := await src.read(4096):
                mode = profile()
                if mode == "offline":
                    return
                delay, rate = LIMITS[mode]
                await asyncio.sleep(delay + len(chunk) / rate)
                dst.write(chunk)
                await dst.drain()

        async def monitor():
            while profile() != "offline":
                await asyncio.sleep(.05)

        tasks = [asyncio.create_task(coro) for coro in (
            forward(reader, upstream), forward(remote, writer), monitor())]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if upstream:
            upstream.close()
        writer.close()

async def main():
    server = await asyncio.start_server(session, "127.0.0.1", int(os.getenv("ALLERLINK_PROXY_PORT","1884")))
    async with server:
        await server.serve_forever()

if __name__ == "__main__":
    asyncio.run(main())

