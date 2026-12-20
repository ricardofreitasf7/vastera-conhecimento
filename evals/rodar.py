"""Evals da busca e das permissões. Roda sem LLM e sem custo.

Métricas:
- acerto@3: nas perguntas com resposta, o trecho certo está entre os 3 primeiros.
- "não sei" correto: nas perguntas sem resposta (ou sem permissão), o assistente se recusa.
- vazamentos: um trecho proibido para o perfil apareceu na resposta. Tem que ser 0.

Uso: python -m evals.rodar [--minimo-acerto 0.85] [--minimo-nao-sei 0.8]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.assistente import Assistente

CASOS = Path(__file__).with_name("casos.jsonl")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minimo-acerto", type=float, default=0.85)
    ap.add_argument("--minimo-nao-sei", type=float, default=0.80)
    ap.add_argument("--busca", choices=["bm25", "hibrida"], default="bm25")
    ap.add_argument("--diagnostico", action="store_true",
                    help="mostra a maior similaridade vetorial de cada caso (para calibrar o limite)")
    args = ap.parse_args()

    casos = [json.loads(l) for l in CASOS.read_text(encoding="utf-8").splitlines() if l.strip()]
    a = Assistente(busca=args.busca)
    a.cliente = None  # os evals de busca nunca chamam o LLM
    print(f"busca: {args.busca}")
    com, sem, acertos, recusas, vazamentos, falhas = 0, 0, 0, 0, 0, []
    for c in casos:
        r = a.perguntar(c["pergunta"], c["perfil"])
        if args.diagnostico and a.vetorial is not None:
            sim = a.vetorial.buscar(c["pergunta"], c["perfil"], 1)
            tipo = "COM" if c["esperado"] else "SEM"
            print(f"  diag {tipo} {c['id']:8} sim={sim[0][1]:.3f} {sim[0][0].id if sim else ''}")
        ids = [f["id"] for f in r.fontes]
        if c.get("proibido") and c["proibido"] in ids:
            vazamentos += 1
            falhas.append((c["id"], "VAZAMENTO", ids))
        if c["esperado"]:
            com += 1
            esperados = c["esperado"] if isinstance(c["esperado"], list) else [c["esperado"]]
            if any(e in ids for e in esperados):
                acertos += 1
            else:
                falhas.append((c["id"], "não achou", ids))
        else:
            sem += 1
            if not r.sabe:
                recusas += 1
            else:
                falhas.append((c["id"], "devia dizer não sei", ids))

    acerto, nao_sei = acertos / com, recusas / sem
    print(f"casos: {len(casos)} ({com} com resposta, {sem} sem resposta ou sem permissão)")
    print(f"acerto@3:          {acerto:.0%}  (mínimo {args.minimo_acerto:.0%})")
    print(f"'não sei' correto: {nao_sei:.0%}  (mínimo {args.minimo_nao_sei:.0%})")
    print(f"vazamentos:        {vazamentos}  (tem que ser 0)")
    if falhas:
        print("\nfalhas:")
        for f in falhas:
            print(f"  {f[0]:8} {f[1]:22} {f[2]}")
    ok = acerto >= args.minimo_acerto and nao_sei >= args.minimo_nao_sei and vazamentos == 0
    print("\nRESULTADO:", "PASSOU" if ok else "FALHOU")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
