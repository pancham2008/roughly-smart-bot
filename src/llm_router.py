import json
import os
import re
import time
import requests
from typing import Any
from src.utils import get_logger

logger = get_logger("llm_router")

GEMINI_MODELS = ("gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-pro")
GROQ_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b", "llama-3.3-70b-versatile")


def _extract_json(raw: str) -> dict[str, Any]:
    txt = (raw or "").strip()
    if "```" in txt:
        for part in txt.split("```"):
            s = part.strip()
            if s.startswith("json"):
                s = s[4:].strip()
            if s.startswith("{") and s.endswith("}"):
                return json.loads(re.sub(r",\s*([}\]])", r"\1", s), strict=False)
    s, e = txt.find("{"), txt.rfind("}")
    if s == -1 or e <= s:
        raise ValueError("No JSON object in LLM response")
    return json.loads(re.sub(r",\s*([}\]])", r"\1", txt[s : e + 1]), strict=False)


def call_llm_json(system_prompt: str, user_prompt: str, temperature: float = 0.85, max_tokens: int = 6500) -> dict[str, Any]:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()

    if gemini_key:
        for model in GEMINI_MODELS:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
                payload = {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {
                        "temperature": temperature,
                        "maxOutputTokens": max_tokens,
                        "responseMimeType": "application/json",
                    },
                }
                r = requests.post(url, json=payload, timeout=75)
                if r.status_code == 200:
                    parts = (r.json().get("candidates") or [{}])[0].get("content", {}).get("parts") or []
                    parsed = _extract_json("".join(str(p.get("text", "")) for p in parts))
                    logger.info("Generated JSON via Gemini (%s)", model)
                    return parsed
                logger.warning("Gemini %s HTTP %s: %s", model, r.status_code, r.text[:140])
            except Exception as e:
                logger.warning("Gemini %s error: %s", model, e)
                time.sleep(1.5)

    if groq_key:
        for model in GROQ_MODELS:
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": temperature,
                        "max_tokens": min(max_tokens, 6000),
                        "response_format": {"type": "json_object"},
                    },
                    timeout=75,
                )
                if r.status_code == 200:
                    parsed = _extract_json(r.json()["choices"][0]["message"]["content"])
                    logger.info("Generated JSON via Groq (%s)", model)
                    return parsed
                logger.warning("Groq %s HTTP %s: %s", model, r.status_code, r.text[:140])
            except Exception as e:
                logger.warning("Groq %s error: %s", model, e)
                time.sleep(2.0)

    raise RuntimeError("Both Gemini and Groq failed to generate script JSON.")
