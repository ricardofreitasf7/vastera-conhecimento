# Vastera Conhecimento

> **A Vastera Distribuição é uma empresa fictícia.** Os documentos, nomes, valores e prazos deste repositório foram inventados para o portfólio.

Projeto 1 da série Vastera: um assistente interno que responde dúvidas dos funcionários com base nos documentos dos setores, **cita a fonte**, **diz "não sei" quando a resposta não está na base** e **respeita a permissão de cada setor** (quem é do SAC não lê a política de descontos do comercial, e ninguém fora do RH vê faixa salarial).

## O problema

A Vastera é uma distribuidora atacadista de materiais elétricos com 620 funcionários e três centros de distribuição. O RH responde as mesmas perguntas sobre férias toda semana, o representante perde tempo procurando a alçada de desconto e o SAC dá respostas diferentes para o mesmo caso.

<p align="center"><img src="docs/img/resposta-com-fonte.png" width="49%" alt="Resposta com fonte citada"> <img src="docs/img/sem-permissao.png" width="49%" alt="Colaborador sem permissão para ver faixa salarial"></p>

## Como funciona

```mermaid
flowchart LR
    P[Pergunta + perfil] --> F[Filtro de permissão]
    F --> B1[BM25: palavras]
    F --> B2[pgvector: significado]
    B1 --> R[Fusão RRF]
    B2 --> R
    R --> D{Algum trecho relevante?}
    D -- não --> N["Não sei" sem chamar o LLM]
    D -- sim --> L[LLM redige só com os trechos]
    L --> C{Os trechos respondem?}
    C -- não --> N
    C -- sim --> S[Resposta + fontes]
```

1. **Base**: 12 documentos em Markdown (`base/`) de RH, Comercial, Logística, SAC e geral, mais uma segunda base, **"Sobre o Ricardo"**, para recrutadores (perfil `recrutador`, que só enxerga essa base e responde em terceira pessoa, só com fatos confirmados por ele). Cada documento diz no cabeçalho o setor, quem pode ler e a data de atualização. Cada seção `##` vira um trecho (54 ao todo).
2. **Permissão antes da busca**: o trecho que o perfil não pode ler não entra no ranking nem chega ao modelo. No PostgreSQL, isso é um `WHERE acesso && ARRAY[perfil, 'todos']` na própria consulta vetorial.
3. **Busca híbrida**: BM25 acha palavras exatas (valores, siglas) e os embeddings acham sinônimos ("faculdade" encontra "graduação"). As duas listas são unidas por Reciprocal Rank Fusion, que usa a posição e não a nota, porque as escalas são diferentes.
4. **"Não sei" em duas camadas**: a busca barra o que claramente não tem relação, sem gastar chamada. O LLM recebe a instrução de responder `NAO_SEI` quando os trechos não respondem, e essa é a recusa final.
5. **LLM trocável**: Groq gratuita (`openai/gpt-oss-120b`) ou Claude Haiku 5.5. Sem chave, o modo extrativo devolve o trecho mais relevante.

## Evals

Tudo roda no GitHub Actions. O build quebra se uma métrica cair abaixo do mínimo.

**Busca** (a cada push, 53 perguntas, sem LLM e sem custo):

| Métrica | BM25 | Híbrida (BM25 + mpnet) |
|---|---|---|
| Acerto@3 (trecho certo entre os 3 primeiros) | 95% | **100%** |
| "Não sei" já na busca | 88% | 81% |
| Vazamentos de permissão | 0 | 0 |

**De ponta a ponta com LLM** (disparado à mão para não gastar a cota grátis; busca híbrida + gpt-oss-120b na Groq, 20/12/2026):

| Métrica | Resultado |
|---|---|
| Trouxe o fato certo (prazo, valor, percentual) | **100%** (37 de 37) |
| Citou a fonte | 100% |
| Recusou quando devia (fora da base ou sem permissão) | **16 de 16** |

A busca híbrida deixa passar mais perguntas sem resposta do que a BM25, porque o modelo de embedding acha "parecido" o que não é. Isso foi aceito de propósito: a recusa final é do LLM, e de ponta a ponta ela ficou em 16 de 16.

**Cuidado com esses 100%:** parte dos ajustes (o stemmer, o limite de similaridade) foi feita olhando estas mesmas perguntas. O número mostra que as correções funcionam nos casos conhecidos, não que o assistente acerta tudo. O próximo passo é testar com perguntas novas, escritas por outra pessoa.

### O que os evals mostraram no caminho

- **Bug do 【1】**: na primeira rodada com LLM o resultado foi 60%, com as respostas certas. O gpt-oss cita com `【1】` e usa espaço unicode estreito (`10 %`), o que quebrava a conferência. `limpar()` em `app/assistente.py` padroniza a saída.
- **Modelo de embedding**: o MiniLM (220 MB) não melhorou nada sobre o BM25 (90%), porque as notas de perguntas com e sem resposta se misturavam. O mpnet (1 GB) separou melhor e subiu o acerto para 97%. O CI continua rodando os dois para comparação.
- **Limite de similaridade** calibrado olhando a distribuição de notas de cada caso (`--diagnostico`), e não no chute.
- **"Avariado" não achava "avaria"**: o stemmer passou a tirar terminações como "-ado" e a vogal final, e os dois viraram "avari".

## Rodando

```bash
cp .env.example .env        # opcional: coloque GROQ_API_KEY para respostas redigidas
docker compose up --build   # sobe PostgreSQL com pgvector, grava os embeddings e a API
```

Abra http://localhost:8000 para a interface, ou use a API:

```bash
curl -s localhost:8000/perguntar -H 'content-type: application/json' \
  -d '{"pergunta": "Qual o prazo de entrega para o Nordeste?", "perfil": "sac"}'
```

Na primeira subida o modelo de embedding (~1 GB) é baixado e fica guardado num volume.

Sem Docker: `pip install -r requirements-dev.txt`, depois `pytest`, `python -m evals.rodar --busca hibrida` e `uvicorn app.api:app --reload`.

Perfis: `colaborador`, `rh`, `comercial`, `logistica`, `sac`, `diretoria`.

## Decisões

- **BM25 primeiro, embeddings depois, e só porque ganharam nos evals.** A busca por palavra é a linha de base; a híbrida entrou ao subir o acerto de 90% para 97%.
- **Embeddings locais e abertos** (mpnet multilíngue via FastEmbed/ONNX, na CPU): sem custo e sem mandar texto da empresa para fora.
- **Permissão no banco, não no prompt.** Pedir ao modelo para "não revelar" não é controle de acesso.
- **Provedor de LLM trocável** atrás de uma interface única: a Groq gratuita para desenvolver e o Claude Haiku 5.5 quando valer pagar centavos.

## Limitações conhecidas

- 53 perguntas é pouco, e parte dos ajustes foi feita olhando essas perguntas (ver o aviso acima).
- O perfil é escolhido na tela, sem login: é uma demo. O limite de 30 perguntas por hora por IP fica em memória e zera quando a API reinicia.
- O modelo de 1 GB deixa a primeira subida lenta.
- A base "Sobre o Ricardo" é escrita à mão e precisa ser atualizada quando algo mudar.

## Próximos passos

- [ ] Perguntas novas nos evals, escritas por outra pessoa
- [ ] Demo pública hospedada
- [ ] Painel de custo e latência por pergunta

## Como foi feito

Código escrito com agente de código (Claude Code) e revisado diff a diff. Licença MIT.
