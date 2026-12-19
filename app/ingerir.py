"""Grava os trechos e embeddings no PostgreSQL (pgvector). Uso: python -m app.ingerir"""
import os
import sys

from .base import carregar
from .embeddings import FastEmbed
from .vetorial import VetorialPostgres


def main() -> int:
    url = os.environ.get("VASTERA_PG")
    if not url:
        print("VASTERA_PG não definida: nada a ingerir (a busca vetorial roda em memória).")
        return 0
    n = VetorialPostgres(carregar(), FastEmbed(), url).ingerir()
    print(f"{n} trechos gravados no pgvector")
    return 0


if __name__ == "__main__":
    sys.exit(main())
