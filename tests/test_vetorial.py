import os

import pytest

from app import permissoes
from app.assistente import Assistente
from app.base import carregar
from app.embeddings import EmbeddingFalso
from app.vetorial import VetorialMemoria, VetorialPostgres

TRECHOS = carregar()


def test_vetorial_em_memoria_respeita_permissao():
    v = VetorialMemoria(TRECHOS, EmbeddingFalso())
    for perfil in permissoes.PERFIS:
        for t, _ in v.buscar("faixa salarial analista folha de pagamento", perfil, k=10):
            assert permissoes.pode_ler(perfil, t)


def test_busca_hibrida_acha_o_trecho():
    a = Assistente(TRECHOS, vetorial=VetorialMemoria(TRECHOS, EmbeddingFalso()), busca="hibrida")
    a.cliente = None
    r = a.perguntar("Qual o prazo de entrega para o Nordeste?", "sac")
    assert r.sabe and r.fontes[0]["id"] == "logistica/prazos-de-entrega#prazos-a-partir-do-faturamento"


PG = os.environ.get("VASTERA_PG_TESTE")


@pytest.mark.skipif(not PG, reason="defina VASTERA_PG_TESTE para testar com pgvector")
def test_pgvector_ingere_busca_e_filtra_no_sql():
    v = VetorialPostgres(TRECHOS, EmbeddingFalso(), PG)
    assert v.ingerir() == len(TRECHOS)
    achados = v.buscar("prazo de entrega Nordeste transportadora", "sac", k=3)
    assert achados[0][0].id == "logistica/prazos-de-entrega#prazos-a-partir-do-faturamento"
    ids_colaborador = [t.id for t, _ in v.buscar("faixa salarial analista", "colaborador", k=50)]
    assert not any(i.startswith("rh/folha-e-salarios") for i in ids_colaborador)
