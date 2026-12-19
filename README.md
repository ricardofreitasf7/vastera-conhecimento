# Vastera Conhecimento

> **A Vastera Distribuição é uma empresa fictícia.** Os documentos, nomes, valores e prazos deste repositório foram inventados para o portfólio.

Projeto 1 da série Vastera: um assistente interno que responde dúvidas dos funcionários com base nos documentos dos setores, **cita a fonte**, **diz "não sei" quando a resposta não está na base** e **respeita a permissão de cada setor** (quem é do SAC não lê a política de descontos do comercial, e ninguém fora do RH vê faixa salarial).

## O problema

A Vastera é uma distribuidora atacadista de materiais elétricos com 620 funcionários e três centros de distribuição. O RH responde as mesmas perguntas sobre férias toda semana, o representante perde tempo procurando a alçada de desconto e o SAC dá respostas diferentes para o mesmo caso.

## Como funciona

```mermaid
flowchart LR
    P[Pergunta + perfil] --> F[Filtro de permissão]
    F --> B[Busca BM25 nos trechos permitidos]
    B --> D{Achou trecho relevante?}
    D -- não --> N["Não sei" + orientação]
    D -- sim --> L[LLM redige com citações: Groq ou Claude]
    L --> R[Resposta + fontes]
```

1. **Base**: 12 documentos em Markdown (`base/`) de RH, Comercial, Logística, SAC e geral. Cada um tem no cabeçalho o setor, quem pode ler e a data de atualização. Cada seção `##` vira um trecho.
2. **Permissão antes da busca**: cada perfil tem um índice só com o que pode ler. Um trecho proibido nunca entra no ranking nem chega ao modelo.
3. **"Não sei"**: se a nota da busca ou a cobertura dos termos da pergunta ficam abaixo do limite, o assistente recusa sem chamar o LLM (e sem gastar).
4. **Resposta**: o LLM redige a resposta usando só os trechos e cita cada um como `[1]`. Dá para usar o plano gratuito da Groq (`GROQ_API_KEY`, modelo aberto gpt-oss-120b) ou o Claude Haiku 5.5 (`ANTHROPIC_API_KEY`). Sem chave nenhuma, o modo extrativo devolve o trecho mais relevante.

## Evals

Os evals rodam a cada push no GitHub Actions, sem LLM e sem custo (`evals/casos.jsonl`, 42 perguntas):

| Métrica | Resultado | Mínimo |
|---|---|---|
| Acerto@3 (o trecho certo está entre os 3 primeiros) | 90% | 85% |
| "Não sei" correto (fora da base ou sem permissão) | 83% | 80% |
| Vazamentos de permissão | 0 | 0 |

O build quebra se qualquer métrica cair abaixo do mínimo.

Há também um eval da resposta do LLM (`evals/rodar_llm.py`), disparado à mão no Actions para não gastar a cota gratuita. Ele confere se a resposta traz o fato certo (prazo, valor, percentual) e cita a fonte. Rodada de 19/12/2026 com `openai/gpt-oss-120b` na Groq:

| Métrica | Resultado |
|---|---|
| Respondeu (não recusou indevidamente) | 90% |
| Trouxe o fato esperado | 90% |
| Citou a fonte | 90% |

Os 3 erros são os mesmos da busca (sinônimos): o modelo nem é chamado nesses casos.

**Bug real encontrado:** na primeira rodada o resultado foi 60%, mas as respostas estavam certas. O gpt-oss cita com `【1】` em vez de `[1]` e usa espaços unicode estreitos (`10 %`), o que quebrava a conferência. A correção (`limpar()` em `app/assistente.py`) padroniza a saída antes de devolver.

## Rodando

```bash
docker compose up --build
curl -s localhost:8000/perguntar -H 'content-type: application/json' \
  -d '{"pergunta": "Qual o prazo de entrega para o Nordeste?", "perfil": "sac"}'
```

Sem Docker: `pip install -r requirements-dev.txt`, depois `uvicorn app.api:app --reload`, `pytest` e `python -m evals.rodar`.

Perfis disponíveis: `colaborador`, `rh`, `comercial`, `logistica`, `sac`, `diretoria`.

## Decisões

- **BM25 antes de embeddings.** A primeira versão usa busca lexical em Python puro para rodar em qualquer lugar e servir de linha de base. A busca vetorial (PostgreSQL + pgvector com embeddings multilíngues abertos) entra na próxima etapa e só fica se ganhar nos mesmos evals.
- **Provedor trocável.** O assistente fala com uma interface única; a Groq gratuita serve para desenvolver, e o Claude Haiku 5.5 entra quando valer pagar centavos pela qualidade. Os mesmos evals vão comparar os dois.
- **Claude Haiku 5.5** pelo custo (US$ 0,10 por milhão de tokens de entrada e US$ 0,50 de saída): uma pergunta com 3 trechos custa uma fração de centavo.
- **Recusar antes de chamar o modelo.** Pergunta sem trecho relevante não vai para o LLM: é mais barato e reduz resposta inventada.

## Limitações conhecidas

- A busca lexical erra sinônimos: "faculdade" não encontra "graduação", "presente" não encontra "brindes" e "avariado" não encontra "avaria". Esses casos estão nos evals como falhas e são o motivo da etapa de embeddings.
- Uma pergunta sobre "o CEO" ainda recebe trechos genéricos sobre a empresa em vez de "não sei".
- Ainda não há interface web nem limite de perguntas por visitante.

## Próximos passos

- [ ] Busca vetorial com pgvector e comparação com o BM25 nos evals
- [ ] Evals da resposta do LLM (fidelidade aos trechos e citações)
- [ ] Interface web simples e demo gravada
- [ ] Base "Sobre o Ricardo", em terceira pessoa e só com fatos confirmados

## Como foi feito

Código escrito com agente de código (Claude Code) e revisado diff a diff. Licença MIT.
