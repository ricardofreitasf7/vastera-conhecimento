"""Carrega os documentos da base e divide em trechos por seção (## título)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

BASE_PADRAO = Path(__file__).resolve().parent.parent / "base"


@dataclass(frozen=True)
class Trecho:
    id: str            # ex.: rh/ferias#divisao-do-periodo
    documento: str     # ex.: rh/ferias
    titulo: str        # título do documento
    secao: str         # título da seção
    setor: str
    acesso: tuple[str, ...]
    atualizado: str
    texto: str
    meta: dict = field(default_factory=dict, compare=False, hash=False)

    @property
    def fonte(self) -> str:
        return f"{self.titulo} › {self.secao}"


def _slug(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def _front_matter(texto: str) -> tuple[dict, str]:
    if not texto.startswith("---"):
        raise ValueError("documento sem front matter")
    _, cab, corpo = texto.split("---", 2)
    meta: dict = {}
    for linha in cab.strip().splitlines():
        chave, _, valor = linha.partition(":")
        valor = valor.strip()
        if valor.startswith("[") and valor.endswith("]"):
            meta[chave.strip()] = tuple(v.strip() for v in valor[1:-1].split(",") if v.strip())
        else:
            meta[chave.strip()] = valor
    for obrigatoria in ("titulo", "setor", "acesso", "atualizado"):
        if obrigatoria not in meta:
            raise ValueError(f"front matter sem '{obrigatoria}'")
    return meta, corpo


def carregar(pasta: Path = BASE_PADRAO) -> list[Trecho]:
    trechos: list[Trecho] = []
    for arq in sorted(pasta.rglob("*.md")):
        meta, corpo = _front_matter(arq.read_text(encoding="utf-8"))
        doc = arq.relative_to(pasta).with_suffix("").as_posix()
        partes = re.split(r"^## +(.+)$", corpo, flags=re.M)
        # partes = [introdução, seção1, texto1, seção2, texto2, ...]
        for i in range(1, len(partes), 2):
            secao, texto = partes[i].strip(), partes[i + 1].strip()
            if not texto:
                continue
            trechos.append(Trecho(
                id=f"{doc}#{_slug(secao)}", documento=doc, titulo=meta["titulo"], secao=secao,
                setor=meta["setor"], acesso=tuple(meta["acesso"]), atualizado=meta["atualizado"],
                texto=texto,
            ))
    return trechos
