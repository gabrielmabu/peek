"""A atividade com nome: cada pedido vira uma etapa na lista, com o que ele fez."""

import pytest
from test_app import app as app  # noqa: F401
from test_aula import girar

from piko.assistente.atividade import atividade_dita

PEDIDO = (
    "A gente vai realizar uma tarefa simples agora chamada exportar base de vendas no meu Chrome Google Chrome no meu "
    "navegador tem uma aba aberta você vai clicar no menu superior nesses três tracinhos"
)
NAO_DEU = "não deu: a tela mudou"


@pytest.mark.parametrize(
    ("dito", "nome"),
    [
        (PEDIDO, "Exportar base de vendas"),
        ("Vamos fazer uma atividade chamada “fechar o caixa”. Abre o sistema", "Fechar o caixa"),
        ("vamos começar a tarefa de conferir e baixar notas", "Conferir e baixar notas"),
        ("Inicia uma tarefa com o nome relatório do mês, primeiro abre o Excel", "Relatório do mês"),
        ("cria uma tarefa chamada pagar boleto na agenda", None),
        ("abre a tarefa chamada pagar boleto", None),
        ("clica em exportadores", None),
    ],
)
def test_nome_da_atividade(dito, nome):
    assert (atividade_dita(dito) or (None,))[0] == nome


def lista(app):  # noqa: F811
    return app._retrato()["lista"]["passos"]


def linhas(app):  # noqa: F811
    return [p.descrever() for p in app.painel.passos if p.descrever()]


def test_etapas_continuam_de_um_pedido_para_o_outro(app):  # noqa: F811
    app.agente = type("A", (), {"acrescentar": lambda s, t: None})()
    app.pedir("clica em Relatórios")
    assert not app.painel.modo  # sem nome, nada de lista
    app._respondeu("Pronto.")

    app.pedir(PEDIDO)
    assert app.painel.isVisible() and app.painel.nome.toolTip() == "Exportar base de vendas"
    assert lista(app)[0][0].startswith("No meu Chrome") and lista(app)[0][1] == "agora"
    app.fez.emit("Clicar em open drawer", "")
    app._acrescentar("Pronto agora o próximo passo é clicar em exportadores")
    assert [e for _, e in lista(app)] == ["pronto", "agora"] and lista(app)[1][0] == "Clicar em exportadores"
    app.fez.emit("Clicar em EXPORTADORES", "")
    app._respondeu("Cliquei.")
    assert app.painel.isVisible() and [e for _, e in lista(app)] == ["pronto", "pronto"]

    app.pedir("Seleciona vendas com impostos")
    app.fez.emit("Preencher Módulo", NAO_DEU)
    app.fez.emit("Preencher Módulo", NAO_DEU)
    app._respondeu("Não consegui.")
    assert lista(app)[2] == ["Seleciona vendas com impostos", "parou"]
    assert linhas(app)[-1] == f"Preencher Módulo: {NAO_DEU}" and len(linhas(app)) == 3
    app.pedir("Tenta novamente eu não estou usando o teclado nem o mouse")  # ainda é a mesma etapa
    assert len(lista(app)) == 3 and lista(app)[2][1] == "agora"
    app.fez.emit("Preencher Módulo", "")
    app._respondeu("Pronto.")
    assert lista(app)[2][1] == "pronto" and linhas(app)[-1] == "Preencher Módulo"

    app.pedir("que horas são")
    app._respondeu("São dez horas.")
    assert len(lista(app)) == 3  # conversa não vira etapa


def test_fechar_mostrar_trocar_o_nome_e_encerrar(app):  # noqa: F811
    app.pedir("vamos fazer uma tarefa chamada fechar o caixa")
    app._respondeu("Vamos lá.")
    assert app.painel.isVisible() and not app.painel.passos
    app._dar_nome(-1, "Fechar o caixa do dia")
    assert app.painel.nome.isEnabled() and app.painel.nome.toolTip() == "Fechar o caixa do dia"
    app.painel.nao.click()
    assert not app.painel.isVisible()
    app.pedir("clica em Caixa")
    app.fez.emit("Clicar em Caixa", "")
    app._falhou("sem internet")
    assert not app.painel.isVisible()  # ela fechou: não volta sozinha
    antes = len(app.pedidos)
    app.pedir("Mostra as etapas")
    assert app.painel.isVisible() and lista(app) == [["Clica em Caixa", "parou"]]
    assert app.painel.nome.toolTip() == "Fechar o caixa do dia"
    app.pedir("Encerra a atividade.")
    assert not app.painel.isVisible() and app.atividade is None and len(app.pedidos) == antes and not app.ocupado
    app.pedir("mostra as etapas")
    assert len(app.pedidos) == antes + 1  # sem atividade, é um pedido como outro


def test_volta_depois_da_licao_que_usou_o_painel(app):  # noqa: F811
    from test_aula import PASSOS

    from piko.licoes import Licao

    app.pedir("vamos fazer uma tarefa chamada fechar o caixa")
    licao = Licao("como", ("exportar",), passos=tuple(PASSOS))
    app._ver_andamento(licao, 0, "agora")
    app.fez.emit("Fazer a tarefa que você ensinou", "")
    assert app.painel.modo == "repetindo"
    app._fechar_painel()
    assert app.painel.modo == "fazendo" and app.painel.isVisible()


def test_acoes_chegam_da_ferramenta_sem_o_que_foi_escrito(app):  # noqa: F811
    from piko.assistente import relato
    from piko.tela import Campo, Tela

    tela = Tela("w-1", "ERP", True, campos=(Campo("c1", "Senha do lote", "texto", "", "@1"),))
    dados = {"janela": "j1", "campos": [{"campo": "c1", "valor": "segredo"}]}
    assert relato.acao("preencher", dados, tela) == "Preencher Senha do lote"
    assert relato.acao("digitar", {"texto": "segredo"}, tela) == "Digitar no campo"
    assert relato.acao("clicar", {"botao": "Exportar"}, tela) == "Clicar em Exportar"
    assert relato.acao("ler_tela", {"janela": "j1"}, tela) == ""

    class Mao:
        def janelas(self):
            return []

    app.mao, vistas = Mao(), []
    app.fez.connect(lambda *a: vistas.append(a))
    app._ferramentas().usar("clicar", {"janela": "j9", "botao": "Exportar"})
    assert girar(lambda: vistas) and vistas[0][0] == "Clicar em Exportar" and vistas[0][1].startswith("não deu")
