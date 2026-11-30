"""Hardened Gemini -> Groq LLM Router (Fixes Groq strict json_object 400 + smart 429 backoff)."""

import json
import os
import re
import time
import requests
from typing import Any
from src.utils import get_logger

logger = get_logger("llm_router")

GEMINI_MODELS = ("gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-pro")
GROQ_MODELS = ("qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b")

_GEMINI_DISABLED_FOR_RUN = False


def _extract_json(raw: str) -> dict[str, Any]:
    txt = (raw or "").strip()
    # Strip <think>...</think> reasoning blocks if present
    txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.DOTALL).strip()
    if "```" in txt:
        for part in txt.split("```"):
            s = part.strip()
            if s.startswith("json"):
                s = s[4:].strip()
            if s.startswith("{") and s.endswith("}"):
                return json.loads(re.sub(r",\s*([}\]])", r"\1", s), strict=False)
    s, e = txt.find("{"), txt.rfind("}")
    if s == -1 or e <= s:
        raise ValueError("No JSON object found in LLM response")
    return json.loads(re.sub(r",\s*([}\]])", r"\1", txt[s : e + 1]), strict=False)


def call_llm_json(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.80,
    max_tokens: int = 2400,
) -> dict[str, Any]:
    global _GEMINI_DISABLED_FOR_RUN
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()

    if gemini_key and not _GEMINI_DISABLED_FOR_RUN:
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
                if r.status_code == 403 and "free tier is not available" in r.text.lower():
                    logger.warning("Gemini free tier unavailable on this key — switching straight to Groq for this run.")
                    _GEMINI_DISABLED_FOR_RUN = True
                    break
                logger.warning("Gemini %s HTTP %s: %s", model, r.status_code, r.text[:140])
            except Exception as e:
                logger.warning("Gemini %s error: %s", model, e)
                time.sleep(1.5)

    if groq_key:
        strict_sys = system_prompt + " Output ONLY a single valid JSON object starting with { and ending with }. No extra prose."
        for model in GROQ_MODELS:
            max_tries = 5 if "qwen" in model else 2
            for attempt in range(max_tries):
                try:
                    # Do NOT pass response_format=json_object — Groq's strict validator rejects valid reasoning outputs on gpt-oss models!
                    r = requests.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                        json={
                            "model": model,
                            "messages": [
                                {"role": "system", "content": strict_sys},
                                {"role": "user", "content": user_prompt},
                            ],
                            "temperature": temperature,
                            "max_tokens": min(max_tokens, 3200),
                        },
                        timeout=75,
                    )
                    if r.status_code == 200:
                        raw_txt = r.json()["choices"][0]["message"]["content"]
                        parsed = _extract_json(raw_txt)
                        logger.info("Generated JSON via Groq (%s)", model)
                        return parsed
                    if r.status_code == 429:
                        retry_after = float(r.headers.get("retry-after", "20") or "20")
                        wait_s = min(max(retry_after + 2.0, 18.0), 35.0)
                        logger.warning("Groq %s HTTP 429 (attempt %d/%d) — waiting %.0fs for TPM reset...", model, attempt + 1, max_tries, wait_s)
                        time.sleep(wait_s)
                        continue
                    logger.warning("Groq %s HTTP %s: %s", model, r.status_code, r.text[:160])
                    break
                except Exception as e:
                    logger.warning("Groq %s parse/net error (attempt %d): %s", model, attempt + 1, e)
                    time.sleep(3.0)

    raise RuntimeError("Both Gemini and Groq failed to generate script JSON.")
