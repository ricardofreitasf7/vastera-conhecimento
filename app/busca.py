"""Busca lexical BM25 em português, sem dependências.

Primeira versão de propósito: roda em qualquer lugar (inclusive no CI) sem baixar
modelo. A busca vetorial com pgvector entra como segunda etapa e vai ser comparada
com esta pelos mesmos evals.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

from .base import Trecho

STOPWORDS = set("""a ao aos as ate com como da das de do dos e ela ele em entre era essa esse esta este eu foi ha isso ja la mais mas me mesmo meu minha muito na nao nas nem no nos o os ou para pela pelo per pode por qual quando que quem se sem ser seu sua sao so tambem tem ter um uma umas uns voce vou eh sobre posso preciso quero qto quanto quantos quantas tenho fazer faco""".split())


def normalizar(texto: str) -> list[str]:
    texto = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    tokens = re.findall(r"[a-z0-9]+", texto)
    return [_radical(t) for t in tokens if t not in STOPWORDS and len(t) > 1]


def _radical(t: str) -> str:
    """Stemmer bem simples: tira plural e algumas terminações comuns."""
    for suf in ("coes", "mente", "ados", "adas", "cao", "oes", "ais", "eis", "res", "ado", "ada", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            t = t[: -len(suf)]
            break
    # tira a vogal final: "avaria" e "avariado" viram "avari"
    if len(t) > 4 and t[-1] in "aeo":
        t = t[:-1]
    return t


class BM25:
    def __init__(self, trechos: list[Trecho], k1: float = 1.4, b: float = 0.75):
        self.trechos = trechos
        self.k1, self.b = k1, b
        self.docs = [normalizar(f"{t.titulo} {t.secao} {t.secao} {t.texto}") for t in trechos]
        self.tf = [Counter(d) for d in self.docs]
        self.media = sum(map(len, self.docs)) / max(len(self.docs), 1)
        df = Counter(term for d in self.docs for term in set(d))
        n = len(self.docs)
        self.idf = {term: math.log(1 + (n - f + 0.5) / (f + 0.5)) for term, f in df.items()}

    def buscar(self, pergunta: str, k: int = 3) -> list[tuple[Trecho, float]]:
        termos = normalizar(pergunta)
        notas = []
        for i, tf in enumerate(self.tf):
            nota = 0.0
            tam = len(self.docs[i])
            for term in termos:
                if term in tf:
                    f = tf[term]
                    nota += self.idf[term] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * tam / self.media))
            if nota > 0:
                notas.append((self.trechos[i], nota))
        notas.sort(key=lambda x: x[1], reverse=True)
        return notas[:k]
