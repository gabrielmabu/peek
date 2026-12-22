"""A aula na tela: a lista dos passos, o que se diz enquanto ensina, a conferência e os outros nomes da tarefa."""

import queue
import threading
import time

import pytest
from test_app import app as app  # noqa: F401

from piko.licoes import PLANILHA, Licao, Licoes, Passo, etapas

PASSOS = [
    Passo("abrir", "Chrome", programa="chrome", etapa="Abrir o Chrome"),
    Passo("abrir", "Saibweb", "Saibweb", endereco="https://app.saibweb.com.br/", etapa="Abrir o Saibweb"),
    Passo("escrever", "Usuário", "Saibweb", entrar=True, etapa="Entrar no Saibweb"),
    Passo("clicar", "Base de vendas", "Saibweb", etapa="No Saibweb"),
    Passo("escrever", "Filial", "Saibweb", "Matriz"),
    Passo("completar", PLANILHA, "vendas - Excel", "apagou a coluna “Custo”", programa="excel", etapa="Em vendas.xlsx"),
]


class OlheiroFalso:
    def __init__(self):
        self.fila, self.pedidos, self.titulo_novo, self.vivo = queue.Queue(), [], None, False
        self.contar = lambda passos: None

    def comecar(self):
        self.vivo = True

    def terminar(self):
        self.vivo = False

    def pedir(self, *ordem):
        self.pedidos.append(ordem)


def girar(condicao, prazo=5):
    from PySide6.QtWidgets import QApplication

    fim = time.monotonic() + prazo
    while not condicao() and time.monotonic() < fim:
        QApplication.processEvents()
        time.sleep(0.005)
    return condicao()


def em_paralelo(fazer):
    """Como a thread do agente, que espera a pessoa."""
    voltou = []
    threading.Thread(target=lambda: voltou.append(fazer()), daemon=True).start()
    return voltou


@pytest.mark.parametrize(
    ("dito", "entendeu"),
    [
        ("Segundo passo, abrir o aplicativo do SabWeb.", ("novo", 2, "Abrir o aplicativo do SabWeb")),
        ("primeiro passo é abrir o Chrome", ("novo", 1, "Abrir o Chrome")),
        ("Próximo passo: eu vou exportar para o Excel", ("novo", 0, "Exportar para o Excel")),
        ("Passo 3, escolher o relatório", ("novo", 3, "Escolher o relatório")),
        ("próximo passo", ("novo", 0, "")),
        ("Apaga esse passo", ("apagar", 0, "")),
        ("desfaz o último passo", ("apagar", 0, "")),
        ("errei esse passo", ("apagar", 0, "")),
        ("passo aí mais tarde", None),
        ("nossa, que calor", None),
    ],
)
def test_o_que_ela_diz_enquanto_ensina(dito, entendeu):
    from piko.assistente.rapido import passo_dito

    assert passo_dito(dito) == entendeu


def test_apelido_dito():
    from piko.assistente.rapido import apelido_dito

    for dito, entendeu in {
        "Quando eu falar base de vendas, é o relatório do Saibweb": ("base de vendas", "relatório do Saibweb"),
        "SabWeb é o mesmo que Saibweb.": ("SabWeb", "Saibweb"),
        "quando eu disser faturamento quero dizer a base de vendas": ("faturamento", "base de vendas"),
        "o ERP é outro nome do Saibweb": ("ERP", "Saibweb"),
        "SabWeb é a mesma coisa que Saibweb?": None,  # perguntou
        "o pedido é o mesmo de ontem": None,
        "exportar a base de vendas": None,
    }.items():
        assert apelido_dito(dito) == entendeu, dito


def test_a_lista_acompanha_a_aula(app):  # noqa: F811
    olheiro = OlheiroFalso()
    voltou = em_paralelo(lambda: app.acompanhar("exportar a base de vendas", olheiro))
    assert girar(lambda: app.painel.isVisible() and olheiro.vivo) and app.painel.modo == "ensinando"
    olheiro.contar(PASSOS[:2])
    assert girar(lambda: len(app.painel.passos) == 2)
    app._final("nossa, que calor")  # conversa da sala
    app._final("primeiro passo, abrir o navegador")  # já fez: dá nome ao que está na lista
    app._final("terceiro passo, escolher o relatório")  # ainda vai fazer
    app._final("apaga esse passo")
    assert olheiro.pedidos == [
        ("nome", 0, "Abrir o navegador"),
        ("novo", "Escolher o relatório"),
        ("apagar", 1, PASSOS[1]),
    ]
    olheiro.titulo_novo = "Escolher o relatório"
    olheiro.contar(PASSOS[:1])
    assert girar(lambda: app.painel.vai_ser == "Escolher o relatório") and len(app.painel.numeros) == 2
    assert app.ensinando and not voltou
    app._final("pronto")
    assert girar(lambda: voltou == [True]) and not olheiro.vivo and not app.ensinando


def test_cancelar_fecha_a_lista(app):  # noqa: F811
    voltou = em_paralelo(lambda: app.acompanhar("exportar", OlheiroFalso()))
    assert girar(app.painel.isVisible)
    app.painel.nao.click()
    assert girar(lambda: voltou == [False]) and not app.painel.isVisible()


def test_confere_antes_de_guardar(app):  # noqa: F811
    from PySide6.QtWidgets import QPushButton

    voltou = em_paralelo(lambda: app.conferir_aula("exportar a base", PASSOS, ["perdi um clique"]))
    assert girar(lambda: app.painel.modo == "conferindo" and app.painel.isVisible())
    assert "perdi um clique" in app.painel.recado.text()
    (perguntar,) = [b for b in app.painel.findChildren(QPushButton) if b.text() == "Perguntar"]
    perguntar.click()  # a filial é outra a cada vez
    app.painel.apagou.emit([0])
    app.painel.nomeou.emit(1)  # “Entrar no Saibweb”, agora que a primeira saiu
    assert app.escrever.isVisible() and app.escrever.linha.text() == "Entrar no Saibweb"
    app.escrever.linha.setText("Fazer o login")
    app.escrever._enviar()
    app.painel.nomeou.emit(-1)
    app.escrever.linha.setText("exportar a base de vendas")
    app.escrever._enviar()
    assert app.painel.isVisible() and not app.pedidos  # nada disso virou pedido
    app._final("pode guardar")
    assert girar(lambda: bool(voltou)) and not app.painel.isVisible()
    nome, passos = voltou[0]
    assert nome == "exportar a base de vendas"
    assert [titulo for titulo, _ in etapas(passos)] == [
        "Abrir o Saibweb",
        "Fazer o login",
        "No Saibweb",
        "Em vendas.xlsx",
    ]
    assert [p.muda for p in passos if p.alvo == "Filial"] == [True]


def test_nao_guardar_nao_guarda(app):  # noqa: F811
    voltou = em_paralelo(lambda: app.conferir_aula("exportar", PASSOS, []))
    assert girar(lambda: app.painel.isVisible())
    app.tocar()  # o toque no mascote não guarda sem querer
    assert not voltou
    app.painel.nao.click()
    assert girar(lambda: voltou == [None])


def test_apagar_parte_de_um_passo_nao_apaga_o_nome_dele(app):  # noqa: F811
    from piko.assistente.aula import _sem

    fica = _sem(PASSOS, [3])
    assert [(p.alvo, p.etapa) for p in fica][3] == ("Filial", "No Saibweb") and _sem(PASSOS, [0])[0].alvo == "Saibweb"


def test_mostra_em_que_passo_esta(app):  # noqa: F811
    licao = Licao("como", ("exportar",), "chrome", "Saibweb", tuple(PASSOS))
    estados = lambda: [n.property("estado") or "" for n, _ in app.painel.numeros]  # noqa: E731
    app._ver_andamento(licao, 3, "agora")
    assert app.painel.modo == "repetindo" and estados() == ["pronto", "pronto", "pronto", "agora", ""]
    assert "4 de 6: clicar em Base de vendas" in app.painel.recado.text()
    app._mostrar_andamento("Passo 4 de 6: clicar em Base de vendas")
    assert not app.balao.isVisible()  # já está na lista
    app._ver_andamento(licao, 4, "parou")
    app._falhou("Não achei Filial.")
    assert estados()[3] == "parou" and app.painel.recado.text() == "Não achei Filial." and app.painel.isVisible()
    app.painel.nao.click()
    assert not app.painel.isVisible()
    app._ver_andamento(licao, 6, "pronto")
    assert set(estados()) == {"pronto"} and app.some_painel.isActive()


@pytest.fixture
def com_licao(app, monkeypatch):  # noqa: F811
    """O programa com uma tarefa guardada, em que nada muda: ela dispensa a IA."""
    cartoes, feitas = [], []
    app.mao = type("Mao", (), {"janelas": lambda self: []})()
    f = app._ferramentas()
    f.licoes = Licoes(prontas=None)
    f.licoes.guardar(Licao("como", ("exportar a base de vendas",), "chrome", "Saibweb", tuple(PASSOS[:4])))
    app.resposta = True
    monkeypatch.setattr(app, "autorizar", lambda *a: cartoes.append(a[0]) or app.resposta)
    f.perguntar_a_pessoa = app.autorizar
    f.repetir = lambda licao, valores: feitas.append(licao.nome)
    metodos = {"modelo": "ia", "conversar": lambda self, pedido: "pela IA", "recomecar": lambda self: None}
    app.agente = type("IA", (), metodos)()
    return f, cartoes, feitas


def test_outro_nome_ele_pergunta_uma_vez_e_aprende(app, com_licao):  # noqa: F811
    f, cartoes, feitas = com_licao
    dito, como = app._atender("Exportar relatório do SabWeb", True)
    assert cartoes == ["É a tarefa “exportar a base de vendas”, que você me ensinou?"] and feitas and "sem IA" in como
    app._atender("exporta o relatório do SabWeb", True)
    assert len(cartoes) == 1 and len(feitas) == 2  # já sabe
    assert app._atender("Como está o tempo?", True)[1] == "ia" and len(cartoes) == 1


def test_se_nao_era_ele_nao_insiste(app, com_licao):  # noqa: F811
    f, cartoes, feitas = com_licao
    app.resposta = False
    assert app._atender("Exportar relatório do SabWeb", True)[1] == "ia" and not feitas
    assert app._atender("exporta o relatório do SabWeb", True)[1] == "ia" and len(cartoes) == 1


def test_apelido_vale_para_os_pedidos_seguintes(app, com_licao):  # noqa: F811
    f, cartoes, feitas = com_licao
    dito, como = app._atender("Quando eu falar faturamento, é a base de vendas", True)
    assert "Anotado" in dito and "“faturamento” é o mesmo que “base de vendas”" in app.config.notas
    assert "faturamento" in app.config.pessoal()  # a IA também fica sabendo
    app._atender("Exportar o faturamento", True)
    assert feitas == ["exportar a base de vendas"] and not cartoes


def test_a_ia_so_segue_a_duvidosa_com_o_sim(app, com_licao):  # noqa: F811
    from piko.assistente.ensino import Ensino

    f, cartoes, _ = com_licao
    f.repetir = lambda licao, valores, passo: {"feito": True, "licao": licao.nome}
    f.novo_pedido("tira a planilha do mês")
    (talvez,) = f.tarefas_ensinadas("tira a planilha do mês")
    assert talvez == {"licao": "l1", "tarefa": "exportar a base de vendas", "talvez": True}
    assert Ensino._seguir_licao(f, "l1", [])["feito"] and len(cartoes) == 1
    assert f.licoes.igual("tira a planilha do mês")
    assert f.tarefas_ensinadas("que horas são?") == []
