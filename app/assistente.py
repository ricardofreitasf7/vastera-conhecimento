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

NAO_SEI = ("Não encontrei essa informação nos documentos que o seu perfil pode consultar. "
           "Se for algo do seu setor, vale abrir um chamado para a área responsável.")

INSTRUCOES = """Você é o assistente interno da Vastera Distribuição.
Responda em português, em no máximo 4 frases, usando SOMENTE os trechos fornecidos.
Cite a fonte de cada afirmação com o número do trecho entre colchetes, como [1].
Se os trechos não respondem à pergunta, responda exatamente: NAO_SEI.
Nunca invente valores, prazos ou nomes que não estejam nos trechos."""


def limpar(texto: str) -> str:
    """Padroniza a saída do modelo: alguns (como o gpt-oss) citam com 【1】 e usam
    espaços e hifens unicode (U+202F, U+2011) que quebram busca e comparação."""
    texto = re.sub(r"【\s*(\d+)\s*】", r"[\1]", texto)
    texto = re.sub(r"[\u00a0\u2007\u202f\u2009]", " ", texto)
    texto = texto.replace("\u2011", "-")
    texto = re.sub(r"(\d) %", r"\1%", texto)
    return texto.strip()


@dataclass
class Resposta:
    texto: str
    fontes: list[dict] = field(default_factory=list)
    sabe: bool = True
    modo: str = "extrativo"


class Assistente:
    def __init__(self, trechos: list[Trecho] | None = None, cliente=None):
        self.trechos = trechos if trechos is not None else carregar()
        self._indices: dict[str, BM25] = {}
        self.cliente = cliente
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

    def recuperar(self, pergunta: str, perfil: str, k: int = 3) -> list[tuple[Trecho, float]]:
        achados = self._indice(perfil).buscar(pergunta, k=k)
        if not achados:
            return []
        melhor, nota = achados[0]
        termos = set(normalizar(pergunta))
        presentes = termos & set(normalizar(f"{melhor.titulo} {melhor.secao} {melhor.texto}"))
        cobertura = len(presentes) / max(len(termos), 1)
        if nota < NOTA_MINIMA or cobertura < COBERTURA_MINIMA:
            return []
        return achados

    def perguntar(self, pergunta: str, perfil: str = "colaborador") -> Resposta:
        achados = self.recuperar(pergunta, perfil)
        if not achados:
            return Resposta(NAO_SEI, sabe=False)
        fontes = [{"n": i + 1, "id": t.id, "fonte": t.fonte, "atualizado": t.atualizado,
                   "nota": round(n, 2)} for i, (t, n) in enumerate(achados)]
        if self.cliente is None:
            t = achados[0][0]
            return Resposta(f"{t.texto} [1]", fontes=fontes)
        return self._com_llm(pergunta, achados, fontes)

    def _com_llm(self, pergunta, achados, fontes) -> Resposta:
        contexto = "\n\n".join(f"[{i + 1}] {t.fonte} (atualizado em {t.atualizado})\n{t.texto}"
                               for i, (t, _) in enumerate(achados))
        msg = self.cliente.messages.create(
            model=MODELO,
            max_tokens=1024,
            system=INSTRUCOES,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": f"Trechos:\n{contexto}\n\nPergunta: {pergunta}"}],
        )
        if msg.stop_reason == "refusal":
            return Resposta(NAO_SEI, sabe=False, modo="llm")
        texto = limpar("".join(b.text for b in msg.content if b.type == "text"))
        if not texto or "NAO_SEI" in texto:
            return Resposta(NAO_SEI, sabe=False, modo="llm")
        usados = {f["n"] for f in fontes if f"[{f['n']}]" in texto}
        return Resposta(texto, fontes=[f for f in fontes if f["n"] in usados] or fontes, modo="llm")
