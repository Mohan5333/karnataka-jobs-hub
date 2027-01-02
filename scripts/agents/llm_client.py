"""
Lightweight multi-provider LLM client for the 4-Agent AI Editorial Team.
Supports Gemini, Groq, OpenRouter (for GitHub Actions), and local FreeLLMAPI.
Uses only Python stdlib so zero extra packages are required.
"""

from __future__ import annotations

import json
import os
import re
import ssl
import urllib.error
import urllib.request
from typing import Any


def _extract_json_from_text(text: str) -> dict[str, Any] | None:
    text = (text or "").strip()
    if not text:
        return None
    # Strip markdown code fences if present
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except Exception:
        pass
    # Fallback: find outermost JSON object
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            data = json.loads(text[start : end + 1])
            return data if isinstance(data, dict) else None
        except Exception:
            return None
    return None


def _call_gemini(prompt: str, api_key: str, timeout: int = 25) -> str | None:
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = json.dumps(
        {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"x-goog-api-key": api_key, "content-type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    candidates = body.get("candidates") or []
    if not candidates:
        return None
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip() or None


def _call_openai_compat(
    url: str,
    model: str,
    prompt: str,
    api_key: str = "",
    timeout: int = 25,
) -> str | None:
    headers = {"content-type": "application/json"}
    if api_key:
        headers["authorization"] = f"Bearer {api_key}"
    payload = json.dumps(
        {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "You are a precise Indian government job portal editor. Return ONLY valid JSON."},
                {"role": "user", "content": prompt},
            ],
        }
    ).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    ctx = ssl.create_default_context() if url.startswith("https://") else None
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    choices = body.get("choices") or []
    if not choices:
        return None
    return ((choices[0].get("message") or {}).get("content") or "").strip() or None


def call_llm_json(prompt: str, timeout: int = 25) -> tuple[dict[str, Any] | None, str]:
    """
    Calls the first available LLM provider and returns (parsed_json, provider_name).
    Returns (None, 'heuristic') if no provider is configured or reachable.
    """
    gemini_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    if gemini_key:
        try:
            raw = _call_gemini(prompt, gemini_key, timeout=timeout)
            parsed = _extract_json_from_text(raw or "")
            if parsed:
                return parsed, "gemini"
        except Exception:
            pass

    groq_key = (os.environ.get("GROQ_API_KEY") or "").strip()
    if groq_key:
        try:
            raw = _call_openai_compat(
                "https://api.groq.com/openai/v1/chat/completions",
                os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
                prompt,
                api_key=groq_key,
                timeout=timeout,
            )
            parsed = _extract_json_from_text(raw or "")
            if parsed:
                return parsed, "groq"
        except Exception:
            pass

    openrouter_key = (os.environ.get("OPENROUTER_API_KEY") or "").strip()
    if openrouter_key:
        try:
            raw = _call_openai_compat(
                "https://openrouter.ai/api/v1/chat/completions",
                os.environ.get("OPENROUTER_MODEL", "google/gemini-2.0-flash-001"),
                prompt,
                api_key=openrouter_key,
                timeout=timeout,
            )
            parsed = _extract_json_from_text(raw or "")
            if parsed:
                return parsed, "openrouter"
        except Exception:
            pass

    # Local FreeLLMAPI router fallback when running on local PC
    freellm_url = os.environ.get("FREELLMAPI_URL", "http://127.0.0.1:3001/v1/chat/completions").strip()
    if freellm_url and not os.environ.get("GITHUB_ACTIONS"):
        try:
            raw = _call_openai_compat(
                freellm_url,
                os.environ.get("FREELLMAPI_MODEL", "auto"),
                prompt,
                api_key="",
                timeout=12,
            )
            parsed = _extract_json_from_text(raw or "")
            if parsed:
                return parsed, "freellmapi"
        except Exception:
            pass

    return None, "heuristic"
