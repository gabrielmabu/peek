"""O tour: uma pergunta por vez, dá para pular, e o que a pessoa contou chega à IA."""

from piko.assistente.tour import MAX_TAREFAS, Rotina, Tour


def conversar(*respostas, rotina=None):
    t = Tour(rotina)
    for r in respostas:
        t.responder(r)
    return t


def test_conversa_inteira():
    t = conversar(
        "Coordenador comercial.",
        "ERP, Excel, WhatsApp e Power BI",
        "lançar pedido dos distribuidores",
        "no ERP, todo dia de manhã",
        "conferir as metas",
        "Excel, toda segunda",
        "não",
        "pedido acima de 500 galões precisa de aprovação",
    )
    assert t.acabou and t.pergunta == ("", "")
    texto = t.rotina.texto()
    assert t.rotina.programas == ["ERP", "Excel", "WhatsApp", "Power BI"]
    assert "Função: Coordenador comercial" in texto
    assert "Tarefa que repete: conferir as metas (Excel, toda segunda)" in texto
    assert "Regra: pedido acima de 500 galões precisa de aprovação" in texto


def test_da_para_pular_tudo():
    t = conversar("", "não sei", "nenhuma", "Não.")
    assert t.acabou and t.rotina == Rotina() and t.rotina.texto() == ""


def test_mostra_a_tarefa_ao_perguntar_onde():
    t = conversar("x", "y", "fechar o caixa")
    assert "fechar o caixa" in t.pergunta[0] and t.quanto == "3 de 4"


def test_refazer_o_tour_nao_repete_tarefa():
    antiga = Rotina("Vendas", ["ERP"], [{"nome": "Lançar pedido", "onde": "ERP"}], ["sempre à vista"])
    t = conversar("Vendas", "ERP", "lançar pedido", "ERP novo", "não", "sempre à vista", rotina=antiga)
    assert t.rotina.tarefas == [{"nome": "Lançar pedido", "onde": "ERP novo"}] and t.rotina.regras == ["sempre à vista"]


def test_tem_limite_de_tarefas():
    t = conversar("x", "y")
    for i in range(MAX_TAREFAS):
        t.responder(f"tarefa {i}")
        t.responder("ERP")
    assert t.etapa == "regra"


def test_arquivo_mexido_a_mao():
    r = Rotina.de(
        {"funcao": None, "programas": ["ERP", " "], "tarefas": ["x", {"onde": "y"}, {"nome": "z"}], "outra": 1}
    )
    assert r == Rotina("", ["ERP"], [{"nome": "z", "onde": ""}], [])
