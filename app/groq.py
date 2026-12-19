"""Adaptador para o plano gratuito da Groq (API compatível com a da OpenAI).

Expõe a mesma interface usada do SDK da Anthropic (messages.create), para o
assistente não precisar saber qual provedor está por trás.
"""
from __future__ import annotations

import os
from types import SimpleNamespace

import httpx

URL = "https://api.groq.com/openai/v1/chat/completions"
MODELO_GROQ = os.environ.get("VASTERA_MODELO_GROQ", "openai/gpt-oss-120b")


class ClienteGroq:
    def __init__(self, chave: str | None = None, http: httpx.Client | None = None):
        self.chave = chave or os.environ["GROQ_API_KEY"]
        self.http = http or httpx.Client(timeout=30)
        self.messages = self

    def create(self, *, system, messages, max_tokens, **_ignorados):
        r = self.http.post(URL, headers={"Authorization": f"Bearer {self.chave}"}, json={
            "model": MODELO_GROQ,
            "max_tokens": max_tokens,
            "temperature": 0,
            "messages": [{"role": "system", "content": system}, *messages],
        })
        r.raise_for_status()
        texto = r.json()["choices"][0]["message"]["content"] or ""
        return SimpleNamespace(stop_reason="end_turn",
                               content=[SimpleNamespace(type="text", text=texto)])
