from __future__ import annotations

import asyncio
import base64
from typing import Optional

import aiohttp

SAFE_BASE_PROMPT = (
    "cinematic portrait, adventure scene, high detail, expressive eyes, dynamic lighting, "
    "expedition outfit, polished composition, science fiction or mystery atmosphere"
)

SAFE_NEGATIVE_PROMPT = (
    "unsafe scene, nude, naked, suggestive, cleavage, revealing clothes, lingerie, underwear, bare skin, "
    "gore, bad anatomy, lowres, watermark, text, blurry, extra fingers"
)


def build_image_prompt(scenario_hint: str, user_request: str) -> str:
    request = (user_request or "").strip()
    hint = (scenario_hint or "").strip()
    return ", ".join(part for part in [SAFE_BASE_PROMPT, hint, request] if part)


async def generate_runpod_image(
    api_key: str,
    endpoint_id: str,
    prompt: str,
    width: int = 832,
    height: int = 1216,
) -> tuple[Optional[bytes], Optional[str]]:
    if not api_key:
        return None, "RunPod API key is empty"
    if not endpoint_id:
        return None, "RunPod endpoint id is empty"

    run_url = f"https://api.runpod.ai/v2/{endpoint_id}/run"
    status_url = f"https://api.runpod.ai/v2/{endpoint_id}/status"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "input": {
            "api": {"method": "POST", "endpoint": "/sdapi/v1/txt2img"},
            "payload": {
                "prompt": prompt,
                "negative_prompt": SAFE_NEGATIVE_PROMPT,
                "steps": 25,
                "cfg_scale": 6,
                "width": width,
                "height": height,
                "sampler_name": "Euler a",
            },
        }
    }

    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=300)) as client:
            async with client.post(run_url, headers=headers, json=payload) as resp:
                if resp.status != 200:
                    return None, await resp.text()
                run_data = await resp.json()
            task_id = run_data.get("id")
            if not task_id:
                return None, "RunPod task id missing"
            for _ in range(120):
                await asyncio.sleep(3)
                async with client.get(f"{status_url}/{task_id}", headers=headers) as resp:
                    if resp.status != 200:
                        return None, await resp.text()
                    status_data = await resp.json()
                status = status_data.get("status")
                if status == "COMPLETED":
                    output = status_data.get("output") or {}
                    if isinstance(output, dict) and isinstance(output.get("output"), dict):
                        output = output["output"]
                    images = output.get("images") if isinstance(output, dict) else None
                    if not images:
                        return None, "RunPod completed with empty output"
                    image_base64 = str(images[0])
                    if "," in image_base64:
                        image_base64 = image_base64.split(",", 1)[1]
                    return base64.b64decode(image_base64), None
                if status in {"FAILED", "CANCELLED"}:
                    return None, f"RunPod status: {status}"
        return None, "RunPod timed out"
    except Exception as exc:
        return None, str(exc)
