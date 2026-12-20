from fastapi.testclient import TestClient

from app import api

api.assistente.cliente = None
cliente = TestClient(api.app)


def test_saude():
    r = cliente.get("/saude")
    assert r.status_code == 200 and r.json()["trechos"] > 0


def test_perguntar_devolve_fontes():
    r = cliente.post("/perguntar", json={"pergunta": "Qual o prazo de entrega para o Nordeste?", "perfil": "sac"})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["sabe"] and corpo["fontes"][0]["id"].startswith("logistica/prazos-de-entrega")


def test_perfil_invalido_da_422():
    r = cliente.post("/perguntar", json={"pergunta": "férias", "perfil": "hacker"})
    assert r.status_code == 422


def test_pagina_inicial():
    r = cliente.get("/")
    assert r.status_code == 200 and "Vastera" in r.text


def test_limite_por_hora(monkeypatch):
    monkeypatch.setattr(api, "LIMITE_POR_HORA", 2)
    api._pedidos.clear()
    corpo = {"pergunta": "Qual o prazo de entrega para o Nordeste?", "perfil": "sac"}
    assert cliente.post("/perguntar", json=corpo).status_code == 200
    assert cliente.post("/perguntar", json=corpo).status_code == 200
    assert cliente.post("/perguntar", json=corpo).status_code == 429
    api._pedidos.clear()
