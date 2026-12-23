"""O tour: uma pergunta por vez, dá para pular, e o que a pessoa contou chega à IA."""

import pytest

from piko.assistente.tour import MAX_TAREFAS, VOLTA, Rotina, Tour
from piko.texto import normalizar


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


@pytest.mark.parametrize(
    "fala",
    [
        "Enquanto só essas que eu me lembro agora, mas depois eu vou atualizando você",  # dito num teste de verdade
        "Por enquanto é só isso.",
        "Só isso mesmo",
        "Depois eu atualizo",
        "não lembro de mais nenhuma",
    ],
)
def test_encerrar_com_as_proprias_palavras_nao_vira_tarefa(fala):
    t = conversar("Vendas", "ERP", "lançar pedido", "ERP, todo dia", fala)
    assert t.etapa == "regra" and [x["nome"] for x in t.rotina.tarefas] == ["lançar pedido"]
    t.responder(fala)
    assert t.acabou and not t.rotina.regras


@pytest.mark.parametrize(
    ("fala", "tarefa"),
    [
        ("Conferir o estoque, e por enquanto é só isso", "Conferir o estoque"),
        ("lançar só essas notas de entrada", "lançar só essas notas de entrada"),
        ("conferir o que falta para depois eu passar pro gerente",) * 2,
    ],
)
def test_tarefa_dita_junto_do_fim_continua_valendo(fala, tarefa):
    assert conversar("x", "y", fala).rotina.tarefas == [{"nome": tarefa, "onde": ""}]


def test_volta_apaga_a_ultima_resposta():
    t = conversar("Vendas", "ERP", "lançar pedido", "ERP, todo dia", "ligar pro gerente")
    assert t.voltar() and t.etapa == "outra" and [x["nome"] for x in t.rotina.tarefas] == ["lançar pedido"]
    assert t.voltar() and t.etapa == "onde" and t.rotina.tarefas[0]["onde"] == ""
    assert all(t.voltar() for _ in range(3)) and not t.voltar() and t.rotina == Rotina()
    for fala, vale in (("Volta!", True), ("apaga a última", True), ("voltar mercadoria pro estoque", False)):
        assert bool(VOLTA.fullmatch(normalizar(fala))) == vale


def test_apagar_o_que_foi_contado():
    r = Rotina("Vendas", ["ERP", "Excel"], [{"nome": "a", "onde": "ERP"}, {"nome": "b", "onde": ""}], ["à vista"])
    assert r.linhas()[2:4] == ["Tarefa que repete: a (ERP)", "Tarefa que repete: b"]
    resto = r.sem(["Tarefa que repete: b", "Usa todo dia: ERP, Excel", "Regra: à vista"])
    assert resto == Rotina("Vendas", [], [{"nome": "a", "onde": "ERP"}], []) and r.sem([]) == r
