"""Monta a resposta: permissão -> busca -> decisão de "não sei" -> resposta com fontes.

Com ANTHROPIC_API_KEY definida, o Claude Haiku 5.5 redige a resposta usando só os
trechos recuperados. Com GROQ_API_KEY (plano gratuito), quem redige é um modelo aberto
servido pela Groq. Sem a chave, o modo extrativo devolve o trecho mais relevante,
o que permite rodar a demo e os evals de busca sem custo.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from . import permissoes
from .base import Trecho, carregar
from .busca import BM25, normalizar

MODELO = os.environ.get("VASTERA_MODELO", "claude-haiku-5-5")
NOTA_MINIMA = float(os.environ.get("VASTERA_NOTA_MINIMA", "2.5"))
COBERTURA_MINIMA = float(os.environ.get("VASTERA_COBERTURA_MINIMA", "0.4"))
SIMILARIDADE_MINIMA = float(os.environ.get("VASTERA_SIMILARIDADE_MINIMA", "0.56"))
BUSCA = os.environ.get("VASTERA_BUSCA", "bm25")  # "bm25" ou "hibrida"

NAO_SEI_RICARDO = ("Essa informação não está na base sobre o Ricardo. "
                   "Vale perguntar direto a ele pelo LinkedIn: linkedin.com/in/ricardo-freitas-2aa085208")
NAO_SEI = ("Não encontrei essa informação nos documentos que o seu perfil pode consultar. "
           "Se for algo do seu setor, vale abrir um chamado para a área responsável.")

INSTRUCOES = """Você é o assistente interno da Vastera Distribuição.
Responda em português, em no máximo 4 frases, usando SOMENTE os trechos fornecidos.
Cite a fonte de cada afirmação com o número do trecho entre colchetes, como [1].
Se os trechos não respondem à pergunta, responda exatamente: NAO_SEI.
Nunca invente valores, prazos ou nomes que não estejam nos trechos."""

INSTRUCOES_RICARDO = """Você é o assistente do portfólio de Ricardo Freitas e responde a recrutadores.
Fale do Ricardo sempre em terceira pessoa ("ele", "o Ricardo"), em português, em no máximo 4 frases,
usando SOMENTE os trechos fornecidos. Cite a fonte de cada afirmação como [1].
Não exagere nem complete com suposições: se os trechos não respondem, responda exatamente: NAO_SEI.
Nunca fale de salário, motivos de saída de empregos ou dados pessoais que não estejam nos trechos."""


def limpar(texto: str) -> str:
    """Padroniza a saída do modelo: alguns (como o gpt-oss) citam com 【1】 e usam
    espaços e hifens unicode (U+202F, U+2011) que quebram busca e comparação."""
    texto = re.sub(r"【\s*(\d+)\s*】", r"[\1]", texto)
    texto = re.sub(r"[\u00a0\u2007\u202f\u2009]", " ", texto)
    texto = texto.replace("\u2011", "-")
    texto = re.sub(r"(\d) %", r"\1%", texto)
    return texto.strip()


def criar_vetorial(trechos: list[Trecho]):
    """pgvector se VASTERA_PG estiver definida; senão, numpy em memória."""
    from .embeddings import FastEmbed
    modelo = FastEmbed()
    url = os.environ.get("VASTERA_PG")
    if url:
        from .vetorial import VetorialPostgres
        return VetorialPostgres(trechos, modelo, url)
    from .vetorial import VetorialMemoria
    return VetorialMemoria(trechos, modelo)


@dataclass
class Resposta:
    texto: str
    fontes: list[dict] = field(default_factory=list)
    sabe: bool = True
    modo: str = "extrativo"


class Assistente:
    def __init__(self, trechos: list[Trecho] | None = None, cliente=None, vetorial=None,
                 busca: str | None = None):
        self.trechos = trechos if trechos is not None else carregar()
        self._indices: dict[str, BM25] = {}
        self.cliente = cliente
        self.busca = busca or BUSCA
        self.vetorial = vetorial
        if self.busca == "hibrida" and self.vetorial is None:
            self.vetorial = criar_vetorial(self.trechos)
        if self.cliente is None and os.environ.get("ANTHROPIC_API_KEY"):
            import anthropic
            self.cliente = anthropic.Anthropic()
        elif self.cliente is None and os.environ.get("GROQ_API_KEY"):
            from .groq import ClienteGroq
            self.cliente = ClienteGroq()

    def _indice(self, perfil: str) -> BM25:
        # um índice por perfil: a permissão vale antes do ranking
        if perfil not in self._indices:
            self._indices[perfil] = BM25(permissoes.filtrar(perfil, self.trechos))
        return self._indices[perfil]

    def _lexical(self, pergunta: str, perfil: str, k: int) -> tuple[list[tuple[Trecho, float]], bool]:
        achados = self._indice(perfil).buscar(pergunta, k=k)
        if not achados:
            return [], False
        melhor, nota = achados[0]
        termos = set(normalizar(pergunta))
        presentes = termos & set(normalizar(f"{melhor.titulo} {melhor.secao} {melhor.texto}"))
        cobertura = len(presentes) / max(len(termos), 1)
        return achados, nota >= NOTA_MINIMA and cobertura >= COBERTURA_MINIMA

    def recuperar(self, pergunta: str, perfil: str, k: int = 3) -> list[tuple[Trecho, float]]:
        if self.busca != "hibrida":
            achados, confiante = self._lexical(pergunta, perfil, k)
            return achados if confiante else []
        lex, lex_ok = self._lexical(pergunta, perfil, 5)
        vet = self.vetorial.buscar(pergunta, perfil, 5)
        vet_ok = bool(vet) and vet[0][1] >= SIMILARIDADE_MINIMA
        if not (lex_ok or vet_ok):
            return []
        # Reciprocal Rank Fusion: junta as duas listas pela posição, não pela nota,
        # porque BM25 e similaridade de cosseno estão em escalas diferentes.
        notas: dict[str, float] = {}
        por_id: dict[str, Trecho] = {}
        for lista, peso in ((lex if lex_ok else [], 1.0), (vet, 1.0)):
            for pos, (t, _) in enumerate(lista):
                notas[t.id] = notas.get(t.id, 0.0) + peso / (60 + pos + 1)
                por_id[t.id] = t
        ordem = sorted(notas, key=notas.get, reverse=True)[:k]
        return [(por_id[i], notas[i] * 100) for i in ordem]

    def perguntar(self, pergunta: str, perfil: str = "colaborador") -> Resposta:
        nao_sei = NAO_SEI_RICARDO if perfil == "recrutador" else NAO_SEI
        achados = self.recuperar(pergunta, perfil)
        if not achados:
            return Resposta(nao_sei, sabe=False)
        fontes = [{"n": i + 1, "id": t.id, "fonte": t.fonte, "atualizado": t.atualizado,
                   "nota": round(n, 2)} for i, (t, n) in enumerate(achados)]
        if self.cliente is None:
            t = achados[0][0]
            return Resposta(f"{t.texto} [1]", fontes=fontes)
        return self._com_llm(pergunta, achados, fontes, perfil)

    def _com_llm(self, pergunta, achados, fontes, perfil="colaborador") -> Resposta:
        contexto = "\n\n".join(f"[{i + 1}] {t.fonte} (atualizado em {t.atualizado})\n{t.texto}"
                               for i, (t, _) in enumerate(achados))
        msg = self.cliente.messages.create(
            model=MODELO,
            max_tokens=1024,
            system=INSTRUCOES_RICARDO if perfil == "recrutador" else INSTRUCOES,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": f"Trechos:\n{contexto}\n\nPergunta: {pergunta}"}],
        )
        nao_sei = NAO_SEI_RICARDO if perfil == "recrutador" else NAO_SEI
        if msg.stop_reason == "refusal":
            return Resposta(nao_sei, sabe=False, modo="llm")
        texto = limpar("".join(b.text for b in msg.content if b.type == "text"))
        if not texto or "NAO_SEI" in texto:
            return Resposta(nao_sei, sabe=False, modo="llm")
        usados = {f["n"] for f in fontes if f"[{f['n']}]" in texto}
        return Resposta(texto, fontes=[f for f in fontes if f["n"] in usados] or fontes, modo="llm")
