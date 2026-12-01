"""Serverless GPU deployment of the live engine on Modal.

    modal deploy deploy/modal/live_app.py

- One container = one live session (`max_inputs=1` concurrency, `max_containers` caps spend).
- Scales to zero: `scaledown_window` keeps a container warm briefly after a call so a quick
  reconnect doesn't pay a cold start; after that the bill is $0.
- Weights live on a Modal Volume populated once by `fetch_weights`, so cold starts don't download.
- The ticket secret comes from a Modal Secret; nothing secret is baked into the image.
"""

import modal

GPU = "RTX-PRO-6000"  # production: JoyAI-Video-Edit "full character" (96 GB); the stub engine runs anywhere

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("fastapi>=0.115", "pillow>=10", "httpx>=0.27")
    .add_local_python_source("face_common", "engine")
)
weights = modal.Volume.from_name("loki-face-weights", create_if_missing=True)
app = modal.App("loki-face-live", image=image)


@app.function(volumes={"/weights": weights}, timeout=1800)
def fetch_weights():
    """One-off: download model weights into the volume and record their sha256 (prod pins hashes)."""
    print("reference engine needs no weights")


@app.function(
    gpu=GPU,
    volumes={"/weights": weights},
    secrets=[modal.Secret.from_name("loki-face")],  # FACE_TICKET_SECRET, FACE_USAGE_URL
    max_containers=2,
    scaledown_window=120,
    timeout=3700,  # one-hour session cap + margin
)
@modal.concurrent(max_inputs=1)
@modal.asgi_app()
def serve():
    from engine.server import create_app

    return create_app()
