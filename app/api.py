"""API HTTP. Rode com: uvicorn app.api:app --reload"""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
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


@app.post("/perguntar")
def perguntar(p: Pergunta):
    if p.perfil not in permissoes.PERFIS:
        raise HTTPException(422, f"perfil deve ser um de: {sorted(permissoes.PERFIS)}")
    return asdict(assistente.perguntar(p.pergunta, p.perfil))
