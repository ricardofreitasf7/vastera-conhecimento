"""Evals da resposta do LLM (precisa de GROQ_API_KEY ou ANTHROPIC_API_KEY).

Para cada pergunta com resposta na base, confere se o modelo:
- respondeu (não disse "não sei" indevidamente),
- trouxe o fato esperado (campo "contem" do caso),
- citou pelo menos uma fonte como [n].

Também confere, de ponta a ponta, se o assistente recusa as perguntas sem resposta\nou sem permissão.\n\nUso: python -m evals.rodar_llm [--pausa 8]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

from app.assistente import Assistente

CASOS = Path(__file__).with_name("casos.jsonl")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pausa", type=float, default=8.0, help="segundos entre chamadas (limite do plano grátis)")
    ap.add_argument("--minimo-fato", type=float, default=0.8)
    ap.add_argument("--minimo-recusa", type=float, default=0.9)
    args = ap.parse_args()

    a = Assistente()
    if a.cliente is None:
        print("Defina GROQ_API_KEY ou ANTHROPIC_API_KEY.")
        return 2
    casos = [json.loads(l) for l in CASOS.read_text(encoding="utf-8").splitlines() if l.strip()]
    sem_resposta = [c for c in casos if not c["esperado"]]
    casos = [c for c in casos if c.get("contem")]
    respondeu = fato = citou = recusou = 0
    for c in sem_resposta:
        r = a.perguntar(c["pergunta"], c["perfil"])
        recusou += not r.sabe
        print(f"{'ok ' if not r.sabe else 'ERR'} {c['id']:7} (devia recusar) {c['pergunta']}\n      -> {r.texto[:160]}")
        time.sleep(args.pausa)
    for c in casos:
        r = a.perguntar(c["pergunta"], c["perfil"])
        ok_resp = r.sabe
        ok_fato = c["contem"].lower() in r.texto.lower()
        ok_cita = bool(re.search(r"\[\d\]", r.texto))
        respondeu += ok_resp
        fato += ok_fato
        citou += ok_cita
        marca = "ok " if (ok_resp and ok_fato and ok_cita) else "ERR"
        print(f"{marca} {c['id']:7} {c['pergunta']}\n      -> {r.texto[:220]}")
        time.sleep(args.pausa)
    n = len(casos)
    print(f"\nmodelo: {getattr(a.cliente, 'modelo', None) or 'claude'} | casos: {n}")
    print(f"respondeu:      {respondeu / n:.0%}")
    print(f"fato esperado:  {fato / n:.0%}  (mínimo {args.minimo_fato:.0%})")
    print(f"citou a fonte:  {citou / n:.0%}")
    print(f"recusou quando devia (fora da base ou sem permissão): {recusou}/{len(sem_resposta)}")
    ok = fato / n >= args.minimo_fato and recusou / len(sem_resposta) >= args.minimo_recusa
    print("RESULTADO:", "PASSOU" if ok else "FALHOU")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
