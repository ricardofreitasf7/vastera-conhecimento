"""API HTTP. Rode com: uvicorn app.api:app --reload"""
from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import permissoes
from .assistente import Assistente

app = FastAPI(title="Vastera Conhecimento", version="0.1.0",
              description="Assistente interno da Vastera Distribuição (empresa fictícia).")
assistente = Assistente()


class Pergunta(BaseModel):
    pergunta: str = Field(min_length=3, max_length=500)
    perfil: str = "colaborador"


INDEX = Path(__file__).with_name("static") / "index.html"


@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(INDEX)


@app.get("/saude")
def saude():
    return {"status": "ok", "trechos": len(assistente.trechos),
            "modo": "llm" if assistente.cliente else "extrativo", "busca": assistente.busca}


LIMITE_POR_HORA = int(os.environ.get("VASTERA_LIMITE_HORA", "30"))
_pedidos: dict[str, deque] = defaultdict(deque)


def _dentro_do_limite(ip: str) -> bool:
    """Janela deslizante de 1 hora por IP, em memória: protege a cota do LLM na demo."""
    agora = time.monotonic()
    fila = _pedidos[ip]
    while fila and agora - fila[0] > 3600:
        fila.popleft()
    if len(fila) >= LIMITE_POR_HORA:
        return False
    fila.append(agora)
    return True


@app.post("/perguntar")
def perguntar(p: Pergunta, request: Request):
    ip = request.client.host if request.client else "desconhecido"
    if not _dentro_do_limite(ip):
        raise HTTPException(429, f"Limite de {LIMITE_POR_HORA} perguntas por hora atingido. Tente mais tarde.")
    if p.perfil not in permissoes.PERFIS:
        raise HTTPException(422, f"perfil deve ser um de: {sorted(permissoes.PERFIS)}")
    return asdict(assistente.perguntar(p.pergunta, p.perfil))
