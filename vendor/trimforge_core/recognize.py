"""Opt-in object recognition from a render, to suggest a real-world size.

Sends one small PNG render of the object (plus its name and current proportions)
to the Anthropic Messages API and asks for the object type and typical size.
Nothing is scaled automatically: hosts show the suggestion and the user confirms.

Needs an API key: ANTHROPIC_API_KEY or the key set in the tool's preferences.
Only the render and the numbers below leave the machine.
"""
import base64
import json
import os
import re
import ssl
import urllib.request
from typing import Optional, Sequence

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-5-5"

PROMPT = """You are helping a game artist scale a 3D asset to real-world size.
The image is a neutral grey render of one 3D model. Its object name is "{name}".
Its current bounding-box proportions (width x depth x height, arbitrary units) are {props}.

Identify what the object most likely is and give its typical real-world size.
Reply with JSON only, no prose:
{{"object": "<short name>", "dims_cm": [width, depth, height], "axis": "x|y|z (the most reliable dimension)",
  "range_cm": [min, max] for that axis, "confidence": 0.0-1.0, "notes": "<one short sentence>"}}
If it is stylised or you cannot tell, set confidence below 0.3."""


def build_request(png_bytes: bytes, name: str, dims: Sequence[float], model: str = DEFAULT_MODEL) -> dict:
    m = max(dims) or 1.0
    props = " x ".join("{:.2f}".format(d / m) for d in dims)
    return {
        "model": model,
        "max_tokens": 300,
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.b64encode(png_bytes).decode("ascii")}},
            {"type": "text", "text": PROMPT.format(name=name, props=props)},
        ]}],
    }


def parse_reply(text: str) -> Optional[dict]:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return None
    dims = d.get("dims_cm")
    if not (isinstance(dims, list) and len(dims) == 3):
        return None
    d["dims_cm"] = [float(x) for x in dims]
    d["confidence"] = float(d.get("confidence", 0))
    d["axis"] = d.get("axis", "z") if d.get("axis") in ("x", "y", "z") else "z"
    d["height_cm"] = d["dims_cm"][2]
    d["source"] = "recognition"
    d["ref"] = d.get("object", "?")
    return d


def recognize(png_path: str, name: str, dims: Sequence[float], api_key: str = "", model: str = DEFAULT_MODEL,
              timeout: int = 60) -> dict:
    key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        raise RuntimeError("Recognition needs an Anthropic API key (preferences or ANTHROPIC_API_KEY)")
    with open(png_path, "rb") as f:
        body = json.dumps(build_request(f.read(), name, dims, model)).encode("utf-8")
    req = urllib.request.Request(API_URL, data=body, method="POST", headers={
        "content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        data = json.loads(r.read().decode("utf-8"))
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    res = parse_reply(text)
    if res is None:
        raise RuntimeError("Could not read the recognition reply: " + text[:200])
    return res
