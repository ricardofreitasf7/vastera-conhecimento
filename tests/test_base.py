from app.base import carregar


def test_todos_os_documentos_viram_trechos_com_metadados():
    trechos = carregar()
    assert len(trechos) >= 30
    for t in trechos:
        assert t.acesso, t.id
        assert t.texto and t.secao and t.titulo
        assert "#" in t.id


def test_ids_sao_unicos():
    ids = [t.id for t in carregar()]
    assert len(ids) == len(set(ids))
