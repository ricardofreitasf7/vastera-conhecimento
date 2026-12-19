"""Adaptador para o plano gratuito da Groq (API compatível com a da OpenAI).

Expõe a mesma interface usada do SDK da Anthropic (messages.create), para o
assistente não precisar saber qual provedor está por trás.
"""
from __future__ import annotations

import os
import time
from types import SimpleNamespace

import httpx

URL = "https://api.groq.com/openai/v1/chat/completions"
MODELO_GROQ = os.environ.get("VASTERA_MODELO_GROQ", "openai/gpt-oss-120b")


class ClienteGroq:
    def __init__(self, chave: str | None = None, http: httpx.Client | None = None):
        self.chave = chave or os.environ["GROQ_API_KEY"]
        self.http = http or httpx.Client(timeout=30)
        self.messages = self
        self.modelo = MODELO_GROQ

    def create(self, *, system, messages, max_tokens, **_ignorados):
        corpo = {
            "model": MODELO_GROQ,
            "max_tokens": max_tokens,
            "temperature": 0,
            "messages": [{"role": "system", "content": system}, *messages],
        }
        if "gpt-oss" in MODELO_GROQ:
            corpo["reasoning_effort"] = "low"  # o raciocínio também consome max_tokens
        for tentativa in range(4):
            r = self.http.post(URL, headers={"Authorization": f"Bearer {self.chave}"}, json=corpo)
            if r.status_code != 429:
                break
            time.sleep(float(r.headers.get("retry-after", 10)))  # limite do plano gratuito
        r.raise_for_status()
        texto = r.json()["choices"][0]["message"]["content"] or ""
        return SimpleNamespace(stop_reason="end_turn",
                               content=[SimpleNamespace(type="text", text=texto)])
