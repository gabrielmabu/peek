"""O programa sem tela: de quem é a vez de falar, quem ouve e quando um aviso aparece."""

import os

import pytest


class OuvidoFalso:
    local = False

    def __init__(self):
        self.vivo = self.em_fala = self.largou = False
        self.vezes = 0

    def ligar(self):
        self.vivo, self.vezes = True, self.vezes + 1

    def desligar(self, largar=True):
        self.vivo, self.largou = False, largar


@pytest.fixture
def app(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("PIQUI_PASTA", str(tmp_path))
    try:
        from PySide6.QtWidgets import QApplication

        from piqui.assistente.app import Assistente
    except ImportError as erro:
        pytest.skip(f"sem tela: {erro}")
    QApplication.instance() or QApplication([])
    a = Assistente(cliente=object())
    a.config.escuta, a.config.microfone_ligado, a.config.falar = "gemini", True, False
    a._ajustar_atencao()
    a.ouvido, a.relogio, a.pedidos = OuvidoFalso(), [100.0], []
    a.atencao.relogio = lambda: a.relogio[0]
    a.fila.put = lambda par: a.pedidos.append(par[0])

    def passar(segundos):
        a.relogio[0] += segundos
        a._porta()

    a.passar = passar
    yield a
    a.porteiro.stop()
    a.vigia.stop()


def test_microfone_fechado_ate_a_pessoa_chamar(app):
    app.passar(1)
    assert not app.ouvido.vivo and app._acordado()
    app.tocar()
    assert app.ouvido.vivo and app.avatar.estado == "ouvindo"
    app.passar(9)  # ninguém falou
    assert not app.ouvido.vivo and not app.conversa and app.avatar.estado == "repouso"
    app.tocar()
    app.tocar()  # o segundo toque fecha
    assert not app.ouvido.vivo


def test_frase_comprida_nao_e_cortada_e_vira_um_pedido_so(app):
    app.tocar()
    app.ouvido.em_fala = True
    app._parcial("…")
    app.passar(20)
    assert app.ouvido.vivo  # começou a falar no prazo: termina a frase
    app.ouvido.em_fala = False
    app._final("abre o Excel e cria uma tabela", True)
    assert app.pedidos == ["abre o Excel e cria uma tabela"] and app.ocupado
    app.passar(3)
    assert app.ouvido.vivo  # quem fez uma pausa no meio ainda completa
    app.passar(2)
    assert not app.ouvido.vivo and app.conversa  # trabalhando, não ouve a sala
    assert not app.ouvido.largou  # fechou sozinho: a frase que ainda estava na internet vale


def test_so_reabre_se_a_resposta_for_uma_pergunta(app):
    app.tocar()
    app._final("lança o pedido da Ana", True)
    app.passar(5)
    assert not app.ouvido.vivo
    app._respondeu("Achei duas. É a Ana Prado ou a Ana Lima?")
    app.passar(0.2)
    assert app.ouvido.vivo and app.ouvido.vezes == 2
    app._final("a Prado", True)
    app.passar(5)
    app._respondeu("Pronto, lancei.")
    app.passar(0.2)
    assert not app.ouvido.vivo and not app.conversa and app.ouvido.vezes == 2


def test_conversa_da_sala_nao_vira_resposta(app):
    """Sem o nome, a IA fica sabendo que pode não ser com ela, e o silêncio dela não aparece nem é falado."""
    certezas, falou = [], []
    app.fila.put = certezas.append
    app.tocar()
    app._final("lança o pedido da Ana", True)
    app._respondeu("De qual Ana?")
    app._final("você viu o jogo ontem", True)
    app._respondeu("")
    app.tocar()
    app._final("Piqui, que horas são?", False)
    assert certezas == [("lança o pedido da Ana", True), ("você viu o jogo ontem", False), ("que horas são?", True)]

    class Voz:
        falando = False
        falar = falou.append

        def parar(self):
            pass

    app.voz, app.config.falar, app.resposta = Voz(), True, ""
    app.balao.mostrar("você viu o jogo", "")
    for pedaco in ("[na", "da]"):
        app._pedaco(pedaco)
    app._falar("[nada]")
    assert app.balao.texto.text() == "" and not falou
    app._respondeu("[nada]")
    assert app.balao.isHidden() and not app.atencao.aberta
    app.resposta = ""
    app._pedaco("Pronto.")
    app._falar("Pronto.")
    assert app.balao.texto.text() == "Pronto." and falou == ["Pronto."]


def test_enquanto_ele_fala_o_microfone_fica_fechado(app):
    class Voz:
        falando = True

        def parar(self):
            self.falando = False

    app.voz = Voz()
    app.conversa = True
    app.atencao.prolongar()
    app._porta()
    assert not app.ouvido.vivo and app.conversa
    app.voz.falando = False
    app._porta()
    assert app.ouvido.vivo


def test_cartao_abre_o_microfone_so_se_aceita_voz(app):
    app.tocar()
    app._final("salva o pedido", True)
    app.passar(6)
    app._perguntar("Clicar em Excluir?", [], "")
    app.passar(0.2)
    assert not app.ouvido.vivo  # só com clique: não há por que ouvir
    app.decidir("nao")
    app._perguntar("Clicar em Salvar pedido?", [], "")
    app.passar(0.2)
    assert app.ouvido.vivo
    app._final("Sim.", True)
    assert app._sim is True
    app.passar(0.2)
    assert not app.ouvido.vivo and app.pedidos == ["salva o pedido"]


def test_pedido_escrito_nao_abre_o_microfone(app):
    app.pedir("abre o Excel")
    app._perguntar("Clicar em Salvar?", [], "")
    app.passar(0.2)
    app.decidir("sim")
    app._respondeu("Pronto.")
    app.passar(0.2)
    assert app.ouvido.vezes == 0


def test_atalho_serve_para_falar_e_para_escrever(app):
    app._atalho()
    assert app.escrever.isVisible() and app.ouvido.vivo and "Fale" in app.escrever.linha.placeholderText()
    app._parcial("…")  # começou a falar: a caixa sai da frente
    assert not app.escrever.isVisible() and app.balao.isVisible()
    app._final("que horas são", True)
    app._respondeu("São três horas.")
    app._atalho()
    app.escrever.linha.setText("abre o Excel")
    app.escrever.digitou.emit()  # começou a escrever: o microfone fecha
    assert not app.ouvido.vivo and not app.conversa and app.escrever.isVisible()
    app.escrever._enviar()
    assert app.pedidos == ["que horas são", "abre o Excel"] and not app.escrever.isVisible()
    app._acabou()
    app.config.microfone_ligado = False
    app._atalho()
    assert app.escrever.isVisible() and not app.ouvido.vivo and "Fale" not in app.escrever.linha.placeholderText()
    app.escrever.hide()


def test_chave_recusada_e_pedida_de_novo(app, monkeypatch):
    from piqui.assistente import app as modulo
    from piqui.assistente.compativel import Ocupado, Recusado

    chaves, pediu = {"gemini": "errada"}, []
    monkeypatch.setattr(modulo, "ler_chave", lambda conta="anthropic": chaves.get(conta, ""))
    monkeypatch.setattr(modulo, "apagar_chave", lambda conta: chaves.pop(conta))
    monkeypatch.setattr(app, "_pedir_chave", lambda texto, conta: pediu.append(conta))
    app.ouvido = None
    app._voz_pronta(Ocupado("cheio", 3))
    assert chaves  # não foi culpa da chave
    app._voz_pronta(Recusado("o modelo recusou o pedido (API key not valid)", 400))
    assert not chaves and "colar outra chave" in app.balao.texto.text()
    app.tocar()
    assert pediu == ["gemini"] and not app.preparando


def test_escolher_quem_ouve(app, monkeypatch):
    from piqui.assistente import app as modulo

    chaves = {}
    monkeypatch.setattr(modulo, "ler_chave", lambda conta="anthropic": chaves.get(conta, ""))
    monkeypatch.setattr(app, "_pedir_chave", lambda texto, conta: bool(chaves.setdefault(conta, "abc")))
    ligou = []
    monkeypatch.setattr(app, "ligar_microfone", lambda: ligou.append(app.config.escuta))
    app._trocar_escuta("local")
    assert app.ouvido is None and app.config.escuta == "local" and app.atencao.segundos == 12
    app._trocar_escuta("gemini")
    assert ligou == ["local", "gemini"] and chaves == {"gemini": "abc"} and app.atencao.segundos == 8
    assert modulo.Config.ler().escuta == "gemini"


def test_aviso_espera_o_que_esta_em_curso(app, monkeypatch):
    from piqui.assistente import app as modulo

    depois = []
    monkeypatch.setattr(modulo.QTimer, "singleShot", lambda *a: depois.append(a[-1]))
    app.ocupado = True
    app._tocar_aviso("ligar pra Ana")
    assert app.balao.texto.text() != "ligar pra Ana" and len(depois) == 1
    app.ocupado = False
    app._perguntar("Clicar em Salvar?", [], "")
    depois.pop()()
    assert len(depois) == 1  # o cartão continua na frente
    app.decidir("sim")
    depois.pop()()
    assert app.balao.texto.text() == "ligar pra Ana" and app.avatar.estado == "falando"
    depois.pop()()
    assert app.avatar.estado == "repouso"


def test_lembrete_falado_vira_aviso_guardado(app):
    class Mao:
        def janelas(self):
            return []

    app.mao = Mao()
    try:
        assert app._na_hora("lembrar", "10|ligar pra Ana Conceição").startswith("Combinado, às ")
        assert "ligar pra Ana Conceição" in app._arquivo_de_avisos().read_text(encoding="utf-8")
        assert app._na_hora("avisos", "").endswith("ligar pra Ana Conceição")
        assert any("Avisos combinados" in a.text() for a in app._menu().actions())
        assert app._na_hora("avisos", "todos") == "Cancelei os avisos."
    finally:
        app.ferramentas.avisos.tirar()
