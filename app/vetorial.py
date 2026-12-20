"""Busca vetorial: em memória (numpy) ou no PostgreSQL com pgvector.

Nos dois casos a permissão é aplicada na própria consulta: o trecho que o perfil
não pode ler não entra no cálculo de similaridade.
"""
from __future__ import annotations

import numpy as np

from . import permissoes
from .base import Trecho


def texto_para_embedding(t: Trecho) -> str:
    return f"{t.titulo}. {t.secao}. {t.texto}"


class VetorialMemoria:
    def __init__(self, trechos: list[Trecho], modelo):
        self.trechos, self.modelo = trechos, modelo
        self.matriz = modelo.embed([texto_para_embedding(t) for t in trechos])

    def buscar(self, pergunta: str, perfil: str, k: int = 3) -> list[tuple[Trecho, float]]:
        idx = [i for i, t in enumerate(self.trechos) if permissoes.pode_ler(perfil, t)]
        if not idx:
            return []
        q = self.modelo.embed([pergunta])[0]
        sims = self.matriz[idx] @ q
        ordem = np.argsort(-sims)[:k]
        return [(self.trechos[idx[i]], float(sims[i])) for i in ordem]


class VetorialPostgres:
    """Mesma interface, com os vetores numa tabela pgvector.

    URL de conexão em VASTERA_PG (ex.: postgresql://vastera:vastera@db:5432/vastera).
    """

    def __init__(self, trechos: list[Trecho], modelo, url: str):
        import psycopg
        self.trechos = {t.id: t for t in trechos}
        self.modelo = modelo
        self.conn = psycopg.connect(url, autocommit=True)

    @staticmethod
    def _vetor(v) -> str:
        return "[" + ",".join(f"{x:.6f}" for x in v) + "]"

    def ingerir(self) -> int:
        """Recria a tabela e grava todos os trechos. Idempotente."""
        dim = self.modelo.dim
        lista = list(self.trechos.values())
        vetores = self.modelo.embed([texto_para_embedding(t) for t in lista])
        with self.conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
            cur.execute("DROP TABLE IF EXISTS trechos")
            cur.execute(f"""CREATE TABLE trechos (
                id text PRIMARY KEY, documento text NOT NULL, setor text NOT NULL,
                acesso text[] NOT NULL, texto text NOT NULL, embedding vector({dim}) NOT NULL)""")
            for t, v in zip(lista, vetores):
                cur.execute("INSERT INTO trechos VALUES (%s, %s, %s, %s, %s, %s::vector)",
                            (t.id, t.documento, t.setor, list(t.acesso), t.texto, self._vetor(v)))
        return len(lista)

    def buscar(self, pergunta: str, perfil: str, k: int = 3) -> list[tuple[Trecho, float]]:
        if perfil not in permissoes.PERFIS:
            raise ValueError(f"perfil desconhecido: {perfil}")
        q = self._vetor(self.modelo.embed([pergunta])[0])
        with self.conn.cursor() as cur:
            # permissão no WHERE: o banco nem compara vetores que o perfil não pode ler
            cur.execute("""SELECT id, 1 - (embedding <=> %s::vector) AS similaridade
                           FROM trechos WHERE acesso && %s::text[]
                           ORDER BY embedding <=> %s::vector LIMIT %s""",
                        (q, [perfil, "todos"] if perfil in permissoes.FUNCIONARIOS else [perfil], q, k))
            return [(self.trechos[i], float(s)) for i, s in cur.fetchall() if i in self.trechos]
