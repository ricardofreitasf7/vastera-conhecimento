from types import SimpleNamespace

from app.assistente import NAO_SEI, Assistente


class ClienteFalso:
    """Imita client.messages.create da Anthropic sem chamar a API."""

    def __init__(self, texto, stop_reason="end_turn"):
        self.texto, self.stop_reason, self.chamadas = texto, stop_reason, []
        self.messages = self

    def create(self, **kwargs):
        self.chamadas.append(kwargs)
        return SimpleNamespace(stop_reason=self.stop_reason,
                               content=[SimpleNamespace(type="thinking", thinking=""),
                                        SimpleNamespace(type="text", text=self.texto)])


def test_modo_extrativo_cita_a_fonte():
    a = Assistente()
    a.cliente = None
    r = a.perguntar("Com quantos dias de antecedência peço férias?", "colaborador")
    assert r.sabe and r.modo == "extrativo"
    assert r.fontes[0]["id"] == "rh/ferias#pedido-de-ferias"
    assert "45 dias" in r.texto


def test_pergunta_fora_da_base_responde_nao_sei_sem_chamar_llm():
    falso = ClienteFalso("não deveria ser chamado")
    a = Assistente(cliente=falso)
    r = a.perguntar("Qual a previsão do tempo amanhã?", "colaborador")
    assert not r.sabe and r.texto == NAO_SEI
    assert falso.chamadas == []


def test_llm_recebe_so_trechos_permitidos_e_usa_haiku():
    falso = ClienteFalso("O pedido é feito com 45 dias de antecedência [1].")
    a = Assistente(cliente=falso)
    r = a.perguntar("Com quantos dias de antecedência peço férias?", "colaborador")
    assert r.modo == "llm" and r.sabe
    chamada = falso.chamadas[0]
    assert chamada["model"] == "claude-haiku-5-5"
    assert "folha-e-salarios" not in chamada["messages"][0]["content"]
    assert [f["n"] for f in r.fontes] == [1]


def test_llm_dizendo_nao_sei_vira_recusa():
    a = Assistente(cliente=ClienteFalso("NAO_SEI"))
    r = a.perguntar("Com quantos dias de antecedência peço férias?", "colaborador")
    assert not r.sabe


def test_recusa_de_seguranca_do_modelo_vira_nao_sei():
    a = Assistente(cliente=ClienteFalso("", stop_reason="refusal"))
    r = a.perguntar("Com quantos dias de antecedência peço férias?", "colaborador")
    assert not r.sabe


def test_adaptador_groq_traduz_a_resposta():
    import httpx

    from app.groq import ClienteGroq

    def responder(req):
        corpo = req.read().decode()
        assert '"role":"system"' in corpo.replace(" ", "")
        return httpx.Response(200, json={"choices": [{"message": {"content": "Prazo de 45 dias [1]."}}]})

    cliente = ClienteGroq("chave-de-teste", http=httpx.Client(transport=httpx.MockTransport(responder)))
    a = Assistente(cliente=cliente)
    r = a.perguntar("Com quantos dias de antecedência peço férias?", "colaborador")
    assert r.modo == "llm" and "45 dias" in r.texto


def test_limpar_padroniza_citacao_e_espacos_do_gpt_oss():
    from app.assistente import limpar
    assert limpar("Paga 10\u202f% do plano\u3010" "1\u3011.") == "Paga 10% do plano[1]."
    assert limpar("vale\u2011refeição de R$\u00a042") == "vale-refeição de R$ 42"


def test_recrutador_usa_instrucoes_em_terceira_pessoa():
    falso = ClienteFalso("Ele já construiu um conector MCP [1].")
    a = Assistente(cliente=falso)
    r = a.perguntar("Ele já construiu um conector MCP?", "recrutador")
    assert r.sabe
    assert "terceira pessoa" in falso.chamadas[0]["system"]
