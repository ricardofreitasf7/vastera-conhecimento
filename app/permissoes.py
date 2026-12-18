"""Quem pode ler o quê. A permissão é aplicada ANTES da busca: um trecho que o
perfil não pode ver nunca chega ao ranking, nem ao LLM."""
from __future__ import annotations

from .base import Trecho

# Perfis de usuário da Vastera (fictícios). "colaborador" é qualquer funcionário.
PERFIS = {"colaborador", "rh", "comercial", "logistica", "sac", "diretoria"}


def pode_ler(perfil: str, trecho: Trecho) -> bool:
    if perfil not in PERFIS:
        raise ValueError(f"perfil desconhecido: {perfil}")
    return "todos" in trecho.acesso or perfil in trecho.acesso


def filtrar(perfil: str, trechos: list[Trecho]) -> list[Trecho]:
    return [t for t in trechos if pode_ler(perfil, t)]
