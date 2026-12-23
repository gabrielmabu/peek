"""O celular como microfone: quem não tem a chave não entra, e o que chega vale como a pessoa."""

import http.client
import os
import threading
import time

import pytest

from piko.assistente import celular
from piko.assistente.celular import Celular, Cofre, nova_chave


@pytest.fixture
def porta():
    recebidos = []
    c = Celular(nova_chave(), recebidos.append, b"png", porta=0)
    c.ligar()
    c.recebidos = recebidos
    yield c
    c.desligar()


def pagina(c, caminho="/"):
    h = http.client.HTTPConnection("127.0.0.1", c.porta, timeout=5)
    h.request("GET", caminho)
    r = h.getresponse()
    return r.status, dict(r.getheaders()), r.read()


def mandar(c, dados, chave=None, pacote=None):
    """Como a página faz. Devolve (código, resposta aberta, o que foi mandado)."""
    cofre = Cofre(chave or c.chave)
    pacote = pacote or cofre.fechar("ida", dados)
    h = http.client.HTTPConnection("127.0.0.1", c.porta, timeout=30)
    h.request("POST", "/", pacote)
    r = h.getresponse()
    corpo = r.read()
    return r.status, cofre.abrir("volta", corpo, pacote[:16])[1] if r.status == 200 else None, pacote


def test_a_pagina_abre_sem_dizer_a_chave(porta):
    codigo, cabecalhos, corpo = pagina(porta)
    assert codigo == 200 and "<title>Piko</title>" in corpo.decode()
    assert porta.chave.encode() not in corpo and "default-src 'none'" in cabecalhos["Content-Security-Policy"]
    assert pagina(porta, "/icone.png")[2] == b"png" and pagina(porta, "/../config.py")[0] == 404
    assert porta.link("10.0.0.5") == f"http://10.0.0.5:{porta.porta}/#{porta.chave}"


def test_o_pedido_chega_uma_vez_so(porta):
    vida = mandar(porta, {"o": "ver"})[1]["vida"]
    codigo, resposta, gravado = mandar(porta, {"o": "pedir", "texto": "abre o Excel", "vida": vida})
    assert (
        codigo == 200
        and resposta["certo"]
        and porta.recebidos == [{"o": "pedir", "texto": "abre o Excel", "vida": vida}]
    )
    assert not mandar(porta, None, pacote=gravado)[1]["certo"]  # alguém na rede repetiu o que viu passar
    assert not mandar(porta, {"o": "pedir", "texto": "x", "vida": "de ontem"})[1]["certo"]
    assert len(porta.recebidos) == 1


def test_sem_a_chave_ninguem_manda_nem_le(porta, monkeypatch):
    monkeypatch.setattr(celular.time, "sleep", lambda s: None)
    porta.publicar({"fio": [["piko", "o total é 1.200"]]})
    assert mandar(porta, {"o": "pedir", "texto": "apaga tudo"}, chave=nova_chave())[0] == 403
    assert (
        mandar(porta, None, pacote=b"qualquer coisa, sem cifra nenhuma, com mais de quarenta e oito letras")[0] == 403
    )
    assert mandar(porta, None, pacote=b"x" * (celular.MAIOR + 1))[0] == 403
    assert not porta.recebidos and not porta.presente
    cofre = Cofre(porta.chave)
    ida = cofre.fechar("ida", {"o": "ver"})
    volta = porta.atender(ida)
    assert b"1.200" not in volta and cofre.abrir("volta", volta, ida[:16])[1]["fio"]
    with pytest.raises(ValueError):
        cofre.abrir("volta", volta, b"x" * 16)  # é a resposta de outro pedido
    with pytest.raises(ValueError):
        cofre.abrir("ida", volta)  # nem serve de pedido
    for i in (0, 20, len(ida) - 1):
        with pytest.raises(ValueError):
            cofre.abrir("ida", ida[:i] + bytes([ida[i] ^ 1]) + ida[i + 1 :])


def test_quem_vem_da_internet_nao_entra(porta, monkeypatch):
    monkeypatch.setattr(celular, "_de_perto", lambda e: e != "127.0.0.1")
    assert pagina(porta)[0] == 403 and mandar(porta, {"o": "ver"})[0] == 403


def test_de_perto():
    assert all(map(celular._de_perto, ("192.168.0.12", "10.1.2.3", "172.20.0.4", "100.101.102.103")))
    assert not any(map(celular._de_perto, ("8.8.8.8", "200.147.3.157")))


def test_a_novidade_chega_na_hora(porta):
    agora = mandar(porta, {"o": "ver"})[1]
    assert porta.presente
    chegou = []
    espera = threading.Thread(target=lambda: chegou.append(mandar(porta, {"o": "ver", **agora})[1]))
    espera.start()
    time.sleep(0.2)
    assert not chegou  # nada mudou: ele segura a linha
    porta.publicar({"agora": "Lendo a tela…"})
    espera.join(3)
    assert chegou[0]["agora"] == "Lendo a tela…" and chegou[0]["n"] == agora["n"] + 1
    porta.publicar({"agora": "Lendo a tela…"})
    assert porta.versao == chegou[0]["n"]  # o mesmo não é novidade
    assert mandar(porta, {"o": "ver", "n": porta.versao, "vida": "outra"})[1]["agora"]  # o Piko reabriu: conta tudo


def test_porta_ocupada_usa_outra(porta):
    outro = Celular(nova_chave(), print, porta=porta.porta)
    outro.ligar()
    try:
        assert outro.porta != porta.porta and pagina(outro)[0] == 200
    finally:
        outro.desligar()
    outro.desligar()  # de novo não reclama


def test_desligar_corta_quem_ja_estava_na_linha(porta):
    """O navegador guarda a conexão aberta. Desligado, nem por ela dá para mandar."""
    cofre, h = Cofre(porta.chave), http.client.HTTPConnection("127.0.0.1", porta.porta, timeout=10)

    def mandar_por_ela(dados):
        ida = cofre.fechar("ida", dados)
        h.request("POST", "/", ida)
        r = h.getresponse()
        corpo = r.read()
        return cofre.abrir("volta", corpo, ida[:16])[1] if r.status == 200 else r.status

    agora = mandar_por_ela({"o": "ver"})
    na_espera = []
    espera = threading.Thread(target=lambda: na_espera.append(mandar(porta, {"o": "ver", **agora})[0]))
    espera.start()
    time.sleep(0.2)
    porta.desligar()
    espera.join(3)
    assert na_espera == [503] and mandar_por_ela({"o": "pedir", "texto": "x", "vida": agora["vida"]}) == 503
    assert not porta.recebidos


def test_enderecos_da_rede_antes_dos_de_dentro_do_computador(monkeypatch):
    class Placa:
        def __init__(self, *_): ...
        def __enter__(self):
            return self

        def __exit__(self, *_): ...
        def connect(self, _): ...
        def getsockname(self):
            return ("192.168.0.12", 1)

    todos = ["172.28.0.1", "192.168.56.1", "192.168.0.12", "169.254.3.4", "100.90.1.2", "127.0.0.1"]
    monkeypatch.setattr(celular.socket, "socket", Placa)
    monkeypatch.setattr(celular.socket, "gethostbyname_ex", lambda _: ("pc", [], todos))
    assert celular.enderecos() == ["192.168.0.12", "100.90.1.2", "172.28.0.1", "192.168.56.1"]


# --- no Piko ---


@pytest.fixture
def app(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("PIKO_PASTA", str(tmp_path))
    try:
        from PySide6.QtWidgets import QApplication

        from piko.assistente import pelo_celular
        from piko.assistente.app import Assistente
    except ImportError as erro:
        pytest.skip(f"sem tela: {erro}")
    QApplication.instance() or QApplication([])
    cofre = {}
    monkeypatch.setattr(pelo_celular, "ler_chave", lambda conta: cofre.get(conta, ""))
    monkeypatch.setattr(pelo_celular, "guardar_chave", lambda chave, conta: cofre.update({conta: chave}))
    monkeypatch.setattr(pelo_celular, "apagar_chave", lambda conta: cofre.pop(conta, None))
    monkeypatch.setattr(celular, "PORTA", 0)
    a = Assistente(cliente=object())
    a.config.falar, a.pedidos, a.cofre = False, [], cofre
    a.fila.put = lambda par: a.pedidos.append(par[0])
    yield a
    a.desligar_celular()
    a.vigia.stop()


def pedir(app, texto):
    app._do_celular({"o": "pedir", "texto": texto})


def tocar(app, botao, qual):
    app._do_celular({"o": "responder", "texto": botao, "qual": qual})


def test_pedido_do_celular_e_a_resposta(app):
    from piko.assistente.agente import NADA

    pedir(app, "  quero ver as vendas de hoje ")
    assert app.pedidos == ["quero ver as vendas de hoje"] and app.ocupado
    app.andamento.emit("Lendo a tela…")
    visto = app._retrato()
    assert visto["fio"] == [["voce", "quero ver as vendas de hoje"]] and visto["agora"] == "Lendo a tela…"
    assert visto["ocupado"] and not visto["cartao"] and not visto["lista"]
    app._pedaco("Foram 40 galões.")
    app._respondeu("Foram 40 galões.")
    visto = app._retrato()
    assert visto["fio"][-1] == ["piko", "Foram 40 galões."] and not visto["agora"] and not visto["ocupado"]
    pedir(app, "aumenta o volume")
    app._respondeu("")  # no computador dá para ouvir. No celular, ele diz que fez
    assert app._retrato()["fio"][-1] == ["piko", "Pronto."]
    app.pedir("e aí, vai chover hoje?", com_ele=False)  # alguém na sala, perto do microfone do computador
    app._respondeu(NADA)
    assert app._retrato()["fio"][-1] == ["piko", "Pronto."] and app.pedidos.pop()
    pedir(app, "")
    app._do_celular({"o": "qualquer"})
    assert len(app.pedidos) == 2


def test_quem_dita_tambem_chama_pelo_nome(app):
    pedir(app, "Piko, quero ver as vendas de hoje")
    assert app.pedidos == ["quero ver as vendas de hoje"]
    app._acabou()
    app._enviou("Pico, quero ver as de ontem")
    assert app.pedidos[-1] == "quero ver as de ontem"


def test_parar_pelo_botao_ou_escrevendo(app):
    for parar in (lambda: app._do_celular({"o": "parar"}), lambda: pedir(app, "Para!")):
        pedir(app, "uma tarefa comprida")
        assert not app._parar.is_set()
        parar()
        assert app._parar.is_set()
        app._respondeu("ia dizer outra coisa")
        assert app._retrato()["fio"][-1] == ["piko", "Parei."]
    assert app.pedidos == ["uma tarefa comprida"] * 2


def test_o_sim_do_celular_so_vale_para_o_cartao_que_estava_la(app):
    detalhes = [("Cliente", "Ana & Filhos"), ("Total", "1.200,00")]
    app._perguntar("Salvar em Pedido?", detalhes, "")
    primeiro = app._retrato()["cartao"]
    assert primeiro["titulo"] == "Salvar em Pedido?" and primeiro["detalhes"] == [list(d) for d in detalhes]
    assert [b[0] for b in primeiro["botoes"]] == ["nao", "sim"]
    tocar(app, "sempre", primeiro["qual"])  # esse botão não existe neste cartão
    assert app.balao.perguntando
    tocar(app, "nao", primeiro["qual"])
    assert app._sim is False and app._decidiu.is_set() and not app._retrato()["cartao"]
    app._decidiu.clear()
    app._perguntar("Apagar o pedido?", [], "excel")
    tocar(app, "sim", primeiro["qual"])  # o dedo ainda estava no cartão de antes
    assert app.balao.perguntando and not app._decidiu.is_set()
    segundo = app._retrato()["cartao"]
    assert [b[0] for b in segundo["botoes"]] == ["nao", "sim", "sempre"]
    tocar(app, "sim", segundo["qual"])
    assert app._sim is True and app._decidiu.is_set()


def test_sim_ditado_no_celular_segue_a_regra_da_voz(app):
    app._perguntar("Apagar o pedido?", [], "")
    pedir(app, "sim")
    assert app.balao.perguntando and app._retrato()["fio"][-1] == ["piko", "Para isto, toque no botão."]
    pedir(app, "não")
    assert not app.balao.perguntando and app._sim is False
    app._perguntar("Salvar em Pedido?", [], "")
    pedir(app, "sim")
    assert not app.balao.perguntando and app._sim is True and not app.pedidos


def test_ensinando_a_lista_vai_para_o_celular_e_a_fala_nomeia_o_passo(app):
    from piko.licoes import Passo

    ordens = []
    app.ensinando, app.olheiro = True, type("O", (), {"pedir": lambda s, *o: ordens.append(o)})()
    app.painel.ensinar("exportar a base", True)
    app.painel.atualizar([Passo("abrir", "Chrome", etapa="Abrir o Chrome")], "Abrir o Saibweb")
    lista = app._retrato()["lista"]
    assert lista["nome"] == "exportar a base" and lista["passos"] == [
        ["Abrir o Chrome", ""],
        ["Abrir o Saibweb", "agora"],
    ]
    assert lista["botoes"] == [["nao", "Cancelar"], ["sim", "Pronto"]]
    pedir(app, "próximo passo, conferir a planilha")
    assert ordens == [("novo", "Conferir a planilha")] and not app.pedidos
    tocar(app, "sim", lista["qual"])
    assert app._sim is True
    app.revisao = ["exportar a base", [Passo("abrir", "Chrome", etapa="Abrir o Chrome")]]
    app._sim = False
    app._abrir_conferencia([])
    tocar(app, "sim", lista["qual"])  # tocou duas vezes em Pronto: não guarda sem conferir
    assert app._sim is False
    tocar(app, "sim", app._retrato()["lista"]["qual"])
    assert app._sim is True
    app.revisao, app.ensinando, app.olheiro = None, False, None


def test_liga_desliga_e_lembra(app):
    assert not app.config.celular and app.ligar_celular() and app.config.celular
    chave = app.celular.chave
    assert app.cofre == {"celular": chave} and app.celular.icone.startswith(b"\x89PNG")
    app.celular.receber({"o": "parar"})  # vem de outra thread, pelo sinal
    app.celular.desligar()  # fechou o Piko
    app.celular = None
    app.ligar_celular()
    assert app.celular.chave == chave  # a página guardada no celular continua valendo
    app.desligar_celular()
    assert not app.cofre and not app.config.celular and not app.celular
    app.ligar_celular()
    assert app.celular.chave != chave


def test_sem_microfone_ele_indica_o_celular(app):
    app._ha_microfone = lambda: False
    app.config.escuta = "local"  # o microfone que havia foi tirado
    app.ligar_microfone()
    assert "Falar pelo celular" in app.balao.texto.text() and not app.preparando


@pytest.mark.parametrize("ha_microfone", [True, False])
def test_escolhe_o_celular_ja_no_comeco(app, monkeypatch, ha_microfone):
    from piko.assistente import app as modulo

    perguntou, abriu = [], []

    class Escuta:
        escolha = "celular"

        def __init__(self, ha_microfone):
            perguntou.append(ha_microfone)

        def exec(self):
            return 1

    monkeypatch.setattr(modulo, "Escuta", Escuta)
    monkeypatch.setattr(app, "abrir_celular", lambda: abriu.append(app.ligar_celular()))
    app._ha_microfone = lambda: ha_microfone
    app.ligar_microfone()
    assert perguntou == [ha_microfone] and abriu == [True] and modulo.Config.ler().escuta == "celular"
    assert not app.preparando and not app.config.microfone_ligado  # o microfone daqui continua fechado
    app.tocar()
    assert len(abriu) == 2 and len(perguntou) == 1  # sem a página aberta, um toque mostra o QR code de novo
    app.avatar.mudar("dormindo")
    app.celular.visto = float("inf")  # a página abriu
    app._contar_ao_celular()
    assert app.avatar.estado == "repouso"
    app.tocar()
    assert len(abriu) == 2 and "Pode falar pelo celular" in app.balao.texto.text()
    app._microfone_do_menu()
    assert len(perguntou) == 1 + ha_microfone  # pediu o microfone daqui: se há um, escolhe quem transcreve
    app.config.escuta = "celular"
    app.desligar_celular()
    assert not app.config.escuta


def test_o_desenho_leva_ao_endereco(app):
    from piko.assistente.janelas import LigarCelular, desenho_do_link

    mapa = desenho_do_link("http://192.168.0.12:7456/#" + "a" * 22)
    assert mapa.width() == 264 and mapa.toImage().pixelColor(2, 2).lightness() == 255
    chegou = []
    janela = LigarCelular(["http://192.168.0.12:7456/#x", "http://100.90.1.2:7456/#x"], lambda: bool(chegou))
    assert janela.endereco.text() == "192.168.0.12:7456" and "Esperando" in janela.estado.text()
    janela.abriu_em -= 60
    janela._olhar()
    assert "mesmo Wi-Fi" in janela.estado.text()
    janela._outro()
    assert janela.endereco.text() == "100.90.1.2:7456"
    chegou.append(1)
    janela._olhar()
    assert "Pode falar" in janela.estado.text()
    janela._desligar()
    assert janela.desligar
