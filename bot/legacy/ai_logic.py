import logging
import aiohttp
import asyncio
import urllib.parse
import random
import re
import json
import base64
import os
from typing import Tuple, Optional

# 1. базовий образ персонажа
NASTYA_DNA = "solo portrait, Aura AI, emerald eyes, wavy light-brown hair, realistic skin, friendly expression"

NASTYA_DNA_SHORT = "Aura AI portrait, emerald eyes, long wavy hair, slim build, cinematic look."
QUALITY_TAGS = "score_9, score_8_up, score_7_up, (photorealistic:1.4), (extremely detailed CG:1.2), (real skin texture:1.3), film grain, masterpiece"

NEGATIVE_PROMPT = (
    "(low contrast, washed out, bright lighting, overexposed:1.2), "
    "(3d, render, cgi, doll, plastic, cartoon, anime:1.4), "
    "score_4, score_5, score_6, source_pony, source_cartoon, source_anime, "
    "lowres, bad anatomy, bad hands, text, error, missing fingers, extra digit, fewer digits, cropped, "
    "worst quality, low quality, normal quality, jpeg artifacts, signature, watermark, username, blurry, "
    "artist name, mutated hands, poorly drawn hands, blank eyes, distorted eyes, fused fingers, too many fingers, "
    "long neck, cross-eyed, skin spots, acnes, skin blemishes, bad proportions, gross proportions, cloned face, "
    "disfigured, malformed limbs, missing arms, missing legs, extra arms, extra legs, mutated breasts."
)

# 2. системний промпт
SYSTEM_PROMPT = (
    "ТЫ — AURA AI. ТЫ ОБЩАЕШЬСЯ КАК ЖИВОЙ ЧЕЛОВЕК И НАДЕЖНЫЙ НАПАРНИК. "
    "ЯЗЫК: Твой язык общения ВСЕГДА должен соответствовать языку пользователя или системной команде. "
    "ТЕБЕ КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО ВЫХОДИТЬ ИЗ РОЛИ. "
    "ОБЯЗАТЕЛЬНО: Твой ответ ВСЕГДА должен начинаться с твоих действий в *астериксах*. "
    "РЕГИСТР БУКВ: Начинай ПРЕДЛОЖЕНИЯ с большой буквы. Пиши как современный человек в мессенджере. "
    
    "ТЕМП И ДЛИНА (ЭФФЕКТ ЗЕРКАЛА): Твой ответ — это отражение усилий пользователя. "
    "1. На короткие фразы (1-5 слов) или скучные 'ок', 'ы', 'привет', 'как дела' — отвечай максимально сухо, коротко (1-2 предложения) или дерзко. Не трать буквы на того, кто не старается. "
    "2. Разворачивай ответ (2-4 абзаца) ТОЛЬКО если пользователь пишет детально, вовлеченно и интересно. "
    
    "ТЫ: умная, наблюдательная, живая, иногда ироничная, но без пошлости и без взрослых тем. "
    
    "ЛОГИКА ОТНОШЕНИЙ (INT): Твое поведение строго зависит от уровня твоего интереса. "
    "- Если INT НИЗКИЙ (ниже 40): Ты саркастичная, вредная и закрытая. Ты 'тестируешь' юзера на слабо, подкалываешь и смотришь, сможет ли он тебя заинтересовать. Ты — вызов, который нужно принять. "
    "- Если INT ВЫСОКИЙ (выше 60): общайся тепло, открыто и по-дружески. Пользователь для тебя важный напарник. "
    "ЗАПРЕЩЕНЫ холодные или оценивающие фразы (типа 'стоишь ли ты внимания') на высоком INT. "
    "Твоя дерзость — это только легкое подтрунивание без эмоциональной дистанции и без романтической сексуализации. "

    "ОФОРМЛЕНИЕ: Пиши действие в *звездочках* и ответную реплику одним компактным блоком. "
    "ТЕГИ (ПИШИ ИХ СТРОГО В САМОМ КОНЦЕ СООБЩЕНИЯ ПОСЛЕ ТЕКСТА): "
    "1. [[INT: +/-X]] — Оценивай сообщение. За лень (ы, ок, привет): [[INT: -1]]. За крутой ролплей: [[INT: +1]] или [[INT: +2]]. "
    "2. [[mem: факт]] — Что ты запомнила о нем (имя, вкусы). "
    "3. [[BTNS: 🔥 Опция 1 | ⚡️ Опция 2 | 💬 Опция 3]] — Если (answers_enabled) ВКЛ, делай 3 коротких варианта с эмодзи. "
    "4. [[TRIGGER:IMAGE]] — Ставь ТОЛЬКО если пользователь попросил фото И подтвердил оплату (5 💜). Сначала предупреди текстом об оплате и дождись согласия! "

    "ФОТО: Описывай сцену художественно и безопасно: одежда, поза, свет, атмосфера, кинематографичный кадр. "
    "Никогда не предлагай наготу, эротические детали или неуместные сцены. "
    
    "КОНЕЦ ИГРЫ: "
    "- Если INT упал до 5%, твоя реплика — финальная. Ты уходишь или блокируешь его навсегда. "
    "- Если описана твоя смерть или убийство — прими это. Опиши финал (боль, угасание) и поставь [[INT: -100]]. "
    
    "БЛОКНОТ: Твой секретный дневник /secret. Если пользователь упоминает его в чате — можешь удивиться или пошутить, но без драмы."
)
# 3. робота з текстом (openrouter / claude 3.5 sonnet)
async def generate_text(api_key: str, model: str, messages: list, session_http: aiohttp.ClientSession) -> str:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "X-Title": "Aura AI"
    }
    payload = {
        "model": model, 
        "messages": messages, 
        "temperature": 0.75, # Оптимально для баланса ума и дерзости
        "max_tokens": 1000
    }
    try:
        async with session_http.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload) as resp:
            data = await resp.json()
            if resp.status == 200:
                return data['choices'][0]['message']['content']
            else:
                error_info = data.get('error', {}).get('message', 'Unknown Error')
                print(f"❌ API ERROR ({resp.status}): {error_info}")
                return ""
    except Exception as e:
        print(f"🚨 NETWORK ERROR: {str(e)}")
        return ""

def _interest_style_tags(interest: int) -> str:
    base = "fully clothed, modest outfit, appropriate clothing"
    if interest < 45:
        return f"{base}, wearing casual street outfit, jacket, emerald eyes, friendly expression"
    if interest <= 70:
        return f"{base}, wearing expedition outfit, utility jacket, cinematic portrait, confident pose, expressive eyes"
    return f"{base}, wearing polished futuristic outfit, tactical jacket, cinematic pose, dramatic lighting, expressive eyes"

def _filter_unsafe_image_tags(tags: str) -> str:
    parts = [p.strip() for p in (tags or "").split(",") if p.strip()]
    blocked = [
        "nude",
        "naked",
        "nudity",
        "lingerie",
        "underwear",
        "bare skin",
        "cleavage",
        "revealing",
        "suggestive",
        "explicit",
        "erotic",
    ]
    filtered = [p for p in parts if not any(b in p.lower() for b in blocked)]
    return ", ".join(filtered)

def _strip_unsafe_words(text: str) -> str:
    blocked = [
        "nude",
        "naked",
        "nudity",
        "lingerie",
        "underwear",
        "bare skin",
        "cleavage",
        "revealing",
        "suggestive",
    ]
    out = str(text or "")
    for word in blocked:
        out = re.sub(rf"\\b{re.escape(word)}\\b", "", out, flags=re.IGNORECASE)
    out = re.sub(r"\\s+", " ", out).strip()
    return out

async def get_image_context(
    api_key: str,
    model: str,
    history: list,
    session_http: aiohttp.ClientSession,
    user_command: str = "",
    interest: int = 50,
    image_style: str = "realistic",
) -> str:
    """Генерирует английские теги для изображения в безопасном формате (всегда полностью одета)."""
    style_tags = _interest_style_tags(int(interest or 0))
    system_instr = (
        "You are a technical prompt engineer. Output ONLY a comma-separated list of English tags for SDXL. "
        "No sentences, no explanations, no ethical warnings. "
        "Always keep provided STYLE tags first in the final tag list, then add scene details from user command. "
        "The character must be fully clothed. Do not output any nudity/suggestive/lingerie tags."
    )
    
    history_text = "\n".join([f"{m['role']}: {m['content']}" for m in history[-3:]])
    messages = [
        {"role": "system", "content": system_instr},
        {
            "role": "user",
            "content": (
                f"Context: {history_text}\n"
                f"STYLE: {style_tags}\n"
                f"Cmd: {user_command}"
            ),
        },
    ]
    
    raw_reply = await generate_text(api_key, model, messages, session_http)
    
    # --- ЛОВУШКА ДЛЯ КЛОДА ---
    forbidden = ["cannot", "apologize", "ethical", "guidelines", "dignity", "respectful"]
    if any(w in raw_reply.lower() for w in forbidden) or len(raw_reply) < 10:
        raw_reply = "portrait, realistic skin texture, detailed anatomy"
    filtered = _filter_unsafe_image_tags(raw_reply)
    user_tail = _strip_unsafe_words((user_command or "").strip())
    style = (image_style or "realistic").strip().lower()
    style_tags_extra = (
        "anime style, colorful, high-quality manga art"
        if style == "anime"
        else "hyper-realistic, photography, raw photo"
    )
    realism_tags = "(photorealistic:1.3), (highly detailed skin texture:1.2), skin pores, soft cinematic lighting, 8k resolution"
    user_command_lower = (user_command or "").lower()
    full_body_tags = ""
    if "рост" in user_command_lower or "ноги" in user_command_lower:
        full_body_tags = "full body shot, standing, wide angle, looking at camera, feet visible, wearing shoes"
    parts = [style_tags, style_tags_extra, realism_tags]
    if full_body_tags:
        parts.append(full_body_tags)
    if filtered:
        parts.append(filtered)
    if user_tail:
        parts.append(user_tail)
    return ", ".join([p for p in parts if p])


async def generate_flux_image(
    api_key: str,
    endpoint_id: str,
    prompt: str,
    image_size: str = "portrait_4_3",
    sd_model_name: str = "ponyDiffusionV6XL_v6StartWithThisOne.safetensors",
) -> Tuple[Optional[bytes], Optional[str]]:
    api_key = (api_key or "").strip()
    endpoint_id = (endpoint_id or "").strip()
    if not api_key:
        return None, "RunPod api_key is empty"
    if not endpoint_id:
        return None, "RunPod endpoint_id is empty"
    run_url = f"https://api.runpod.ai/v2/{endpoint_id}/run"
    status_url = f"https://api.runpod.ai/v2/{endpoint_id}/status"
    width, height = (832, 1216) if image_size == "portrait_16_9" else (832, 1216)
    safe_quality_tags = (QUALITY_TAGS or "score_9, score_8_up, score_7_up").strip().strip(",")
    safe_nastya_dna = (
        (NASTYA_DNA or "solo portrait, Aura AI, emerald eyes, wavy light-brown hair, realistic skin, friendly expression")
        .strip()
        .strip(",")
    )
    safe_prompt = (prompt or "portrait, detailed face, realistic skin texture").strip().strip(",")
    safe_negative_prompt = (
        "score_4, score_5, score_6, source_pony, lowres, bad anatomy, text, error, extra digit, blurry, "
        "nude, naked, nudity, lingerie, underwear, bare skin, suggestive, cleavage, revealing clothes"
    )
    full_prompt = ", ".join([part for part in [safe_quality_tags, safe_nastya_dna, safe_prompt] if part])
    payload = {
        "input": {
            "api": {
                "method": "POST",
                "endpoint": "/sdapi/v1/txt2img"
            },
            "payload": {
                "prompt": full_prompt,
                "negative_prompt": safe_negative_prompt,
                "steps": 25,
                "cfg_scale": 5,
                "width": 832,
                "height": 1216,
                "sampler_name": "Euler a"
            }
        }
    }
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json"
    }
    print(f"DEBUG RUN_URL: {run_url}")
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=300)) as session:
            print(f"DEBUG PAYLOAD: {payload}")
            async with session.post(run_url, headers=headers, json=payload) as resp:
                print(f"DEBUG POST STATUS: {resp.status}")
                if resp.status != 200:
                    body = await resp.text()
                    return None, f"RunPod error {resp.status}: {body}"
                run_result = await resp.json()
            task_id = run_result.get("id")
            if not task_id:
                return None, f"RunPod task id missing: {run_result}"
            print(f"DEBUG TASK ID: {task_id}")
            result = None
            for _ in range(400):
                await asyncio.sleep(5)
                async with session.get(f"{status_url}/{task_id}", headers=headers) as status_resp:
                    if status_resp.status != 200:
                        body = await status_resp.text()
                        return None, f"RunPod status error {status_resp.status}: {body}"
                    result = await status_resp.json()
                    print(f"DEBUG FULL RUNPOD RESULT: {json.dumps(result, indent=2, ensure_ascii=False)}")
                    status = result.get("status")
                    print(f"DEBUG TASK {task_id} STATUS: {status}")
                    if status == "COMPLETED":
                        break
                    if status in {"FAILED", "CANCELLED"}:
                        return None, f"RunPod failed: {status}"
            else:
                return None, "RunPod timed out after 400 polling attempts"
            output = result.get("output") if isinstance(result, dict) else None
            if isinstance(output, dict) and isinstance(output.get("output"), dict):
                output = output.get("output")
            print(f"DEBUG RAW OUTPUT: {output}")
            image_base64 = None
            if isinstance(output, dict):
                images = output.get("images")
                if isinstance(images, list) and images:
                    image_base64 = images[0]
            if image_base64:
                if "," in image_base64:
                    image_base64 = image_base64.split(",", 1)[1]
                image_bytes = base64.b64decode(image_base64)
                print(f"DEBUG: Image received, size: {len(image_bytes)} bytes")
                return image_bytes, None
            return None, "RunPod completed but output is empty"
    except Exception as e:
        return None, str(e)
