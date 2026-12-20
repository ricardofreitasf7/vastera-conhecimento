import pytest

from app import permissoes
from app.assistente import Assistente
from app.base import carregar

TRECHOS = carregar()


def _trecho(id_):
    return next(t for t in TRECHOS if t.id == id_)


def test_documento_para_todos_e_visivel_a_qualquer_funcionario():
    t = _trecho("geral/codigo-de-conduta#brindes-e-presentes")
    assert all(permissoes.pode_ler(p, t) for p in permissoes.FUNCIONARIOS)
    assert not permissoes.pode_ler("recrutador", t)


def test_salarios_so_para_rh_e_diretoria():
    t = _trecho("rh/folha-e-salarios#faixas-salariais")
    visiveis = {p for p in permissoes.PERFIS if permissoes.pode_ler(p, t)}
    assert visiveis == {"rh", "diretoria"}


def test_perfil_desconhecido_e_recusado():
    with pytest.raises(ValueError):
        permissoes.pode_ler("estagiario", TRECHOS[0])


@pytest.mark.parametrize("perfil", sorted(permissoes.PERFIS))
def test_nenhum_perfil_recebe_trecho_que_nao_pode_ler(perfil):
    a = Assistente(TRECHOS)
    a.cliente = None
    for t in TRECHOS:
        r = a.perguntar(f"{t.secao} {t.texto[:80]}", perfil)
        for f in r.fontes:
            assert permissoes.pode_ler(perfil, _trecho(f["id"])), (perfil, f["id"])


def test_recrutador_le_so_a_base_do_ricardo():
    for t in TRECHOS:
        assert permissoes.pode_ler("recrutador", t) == (t.setor == "ricardo"), t.id


def test_funcionario_nao_le_a_base_do_ricardo():
    for t in TRECHOS:
        if t.setor == "ricardo":
            assert not permissoes.pode_ler("colaborador", t)
