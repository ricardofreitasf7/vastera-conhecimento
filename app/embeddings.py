"""Modelos de embedding.

- FastEmbed: modelo multilíngue aberto (paraphrase-multilingual-MiniLM-L12-v2, 384
  dimensões, ~220 MB, ONNX). Roda na CPU, sem custo e sem mandar texto para fora.
- Falso: vetores determinísticos por hashing, só para os testes rodarem offline.
"""
from __future__ import annotations

import hashlib
import os

import numpy as np

MODELO_EMBEDDING = os.environ.get("VASTERA_EMBEDDING", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")


def _normalizar(m: np.ndarray) -> np.ndarray:
    return m / np.clip(np.linalg.norm(m, axis=1, keepdims=True), 1e-9, None)


class FastEmbed:
    def __init__(self, modelo: str = MODELO_EMBEDDING):
        from fastembed import TextEmbedding
        self.nome = modelo
        self._m = TextEmbedding(modelo)
        self.dim = len(next(iter(self._m.embed(["teste"]))))

    def embed(self, textos: list[str]) -> np.ndarray:
        return _normalizar(np.array(list(self._m.embed(textos)), dtype=np.float32))


class EmbeddingFalso:
    """Bag-of-words com hashing: parecido o bastante para testar a mecânica."""

    nome, dim = "falso", 256

    def embed(self, textos: list[str]) -> np.ndarray:
        from .busca import normalizar
        m = np.zeros((len(textos), self.dim), dtype=np.float32)
        for i, t in enumerate(textos):
            for tok in normalizar(t):
                m[i, int(hashlib.md5(tok.encode()).hexdigest(), 16) % self.dim] += 1
        return _normalizar(m)
