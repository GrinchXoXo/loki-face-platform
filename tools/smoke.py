"""End-to-end smoke test: start a live session, stream 3 s of synthetic 30 fps video, check the leak guard.

python tools/smoke.py [--base http://localhost:8090]
"""

import argparse
import asyncio
import base64
import io
import json
import struct
import sys
import time

import httpx
from PIL import Image, ImageDraw
from websockets.asyncio.client import connect


def jpeg(face: bool, shift: int = 0) -> bytes:
    img = Image.new("RGB", (320, 240), "#202830" if face else "black")
    if face:
        ImageDraw.Draw(img).ellipse((110 + shift, 40, 210 + shift, 200), fill="#c08060")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return buf.getvalue()


async def main(base: str) -> int:
    hdr = {"X-Demo-User": "demo"}
    async with httpx.AsyncClient(base_url=base, timeout=10, trust_env=False) as c:
        while True:
            r = await c.post("/v1/face/sessions/start", json={"mode": "live.character"}, headers=hdr)
            if r.status_code != 202:
                break
            print("GPU pool warming…")
            await asyncio.sleep(int(r.headers.get("Retry-After", "3")))
        r.raise_for_status()
        s = r.json()
        flags = {1: 0, 2: 0, 4: 0}
        rtts = []
        async with connect(s["ws_url"], max_size=2**22) as ws:
            await ws.send(
                json.dumps(
                    {
                        "type": "session_start",
                        "ticket": s["ticket"],
                        "reference_b64": base64.b64encode(jpeg(True)).decode(),
                    }
                )
            )
            print("engine:", json.loads(await ws.recv())["engine"])
            for i in range(90):
                face = not (40 <= i < 70)  # 1 s with no face: expect ~0.6 s held, then blurred
                await asyncio.sleep(1 / 30)
                await ws.send(struct.pack(">II", i, int(time.time() * 1000) & 0xFFFFFFFF) + jpeg(face, i % 20))
                out = await ws.recv()
                _, ts, _, fl = struct.unpack(">IIHH", out[:12])
                rtts.append((int(time.time() * 1000) & 0xFFFFFFFF) - ts)
                flags[fl] += 1
            await ws.send(json.dumps({"type": "session_end"}))
            print("engine:", await ws.recv())
        await asyncio.sleep(1)
        bal = (await c.get("/v1/face/me", headers=hdr)).json()["balance_seconds"]
        print(f"swapped={flags[1]} held={flags[2]} blurred={flags[4]} median rtt={sorted(rtts)[45]} ms balance={bal}s")
        return 0 if flags[1] == 60 and flags[2] and flags[4] and flags[2] + flags[4] == 30 else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8090")
    sys.exit(asyncio.run(main(ap.parse_args().base)))
