"""Evals da resposta do LLM (precisa de GROQ_API_KEY ou ANTHROPIC_API_KEY).

Para cada pergunta com resposta na base, confere se o modelo:
- respondeu (não disse "não sei" indevidamente),
- trouxe o fato esperado (campo "contem" do caso),
- citou pelo menos uma fonte como [n].
As perguntas sem resposta já são barradas antes do LLM e ficam no evals.rodar.

Uso: python -m evals.rodar_llm [--pausa 8]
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
    args = ap.parse_args()

    a = Assistente()
    if a.cliente is None:
        print("Defina GROQ_API_KEY ou ANTHROPIC_API_KEY.")
        return 2
    casos = [json.loads(l) for l in CASOS.read_text(encoding="utf-8").splitlines() if l.strip()]
    casos = [c for c in casos if c.get("contem")]
    respondeu = fato = citou = 0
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
    ok = fato / n >= args.minimo_fato
    print("RESULTADO:", "PASSOU" if ok else "FALHOU")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
