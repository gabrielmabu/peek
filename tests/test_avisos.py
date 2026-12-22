"""Avisos combinados: hora, texto numa janela e arquivo novo."""

import datetime as dt
import json

import pytest

from piqui.assistente import mesa
from piqui.assistente.ferramentas import Ferramentas
from piqui.assistente.rapido import interpretar
from piqui.avisos import Aviso, Avisos, JanelaFechada

AGORA = 1_800_000_000.0


@pytest.fixture
def vigia(tmp_path, monkeypatch):
    """Sem a thread: quem chama `conferir` é o teste."""
    monkeypatch.setattr(Avisos, "_vigiar", lambda self: None)
    tocou, tela = [], {"textos": ["Processando"]}

    def textos(_):
        if tela["textos"] == "fechada":
            raise JanelaFechada
        return tela["textos"]

    return Avisos(tocou.append, textos, tmp_path / "avisos.json"), tocou, tela


def test_hora_marcada_toca_uma_vez_e_sobrevive_a_reiniciar(vigia):
    avisos, tocou, _ = vigia
    avisos.somar(Aviso("ligar pra Ana", hora=AGORA + 60))
    avisos.conferir(AGORA + 59)
    assert not tocou
    outro = Avisos(tocou.append, lambda _: None, avisos.arquivo)
    assert [a.recado for a in outro.lista] == ["ligar pra Ana"]
    outro.conferir(AGORA + 61)
    outro.conferir(AGORA + 62)
    assert tocou == ["ligar pra Ana"] and json.loads(avisos.arquivo.read_text()) == []


def test_hora_que_passou_com_o_computador_desligado(vigia):
    avisos, tocou, _ = vigia
    avisos.somar(Aviso("ligar pra Ana", hora=AGORA))
    avisos.conferir(AGORA + 3600)
    assert tocou == [f"ligar pra Ana (era às {dt.datetime.fromtimestamp(AGORA):%H:%M})"]


def test_texto_na_janela(vigia):
    avisos, tocou, tela = vigia
    avisos.somar(Aviso("a nota saiu", janela="w-1", titulo="ERP", texto="Autorizada"))
    avisos.somar(Aviso("terminou", janela="w-1", titulo="ERP", texto="processando", sumir=True))
    for passou in range(0, 30, 10):
        avisos.conferir(AGORA + passou)
    tela["textos"] = None  # minimizada: não dá para saber
    avisos.conferir(AGORA + 30)
    assert not tocou
    tela["textos"] = ["NF-e 123 autorizada com sucesso"]
    avisos.conferir(AGORA + 31)
    assert not tocou  # não lê a janela a cada segundo
    avisos.conferir(AGORA + 40)
    assert sorted(tocou) == ["a nota saiu", "terminou"] and not avisos.lista


def test_janela_fechada_conta_e_para(vigia):
    avisos, tocou, tela = vigia
    avisos.somar(Aviso("a nota saiu", janela="w-1", titulo="ERP", texto="Autorizada"))
    tela["textos"] = "fechada"
    avisos.conferir(AGORA)
    assert "ERP foi fechada" in tocou[0] and not avisos.lista


def test_arquivo_novo_so_quando_termina_de_baixar(vigia, tmp_path):
    avisos, tocou, _ = vigia
    pasta = tmp_path / "Downloads"
    pasta.mkdir()
    (pasta / "antigo.pdf").write_bytes(b"x")
    avisos.somar(Aviso("baixou", pasta=str(pasta)))
    avisos.conferir(AGORA)
    (pasta / "boleto.pdf.crdownload").write_bytes(b"x")
    avisos.conferir(AGORA + 10)
    assert not tocou
    for passou, conteudo in ((20, b""), (30, b"xx"), (34, b"xxxx")):  # reservado, e ainda crescendo
        (pasta / "boleto.pdf").write_bytes(conteudo)
        avisos.conferir(AGORA + passou)
    assert not tocou
    avisos.conferir(AGORA + 35)
    assert not tocou  # espera alguns segundos entre uma olhada e outra
    avisos.conferir(AGORA + 38)
    assert tocou == ["baixou (boleto.pdf)"] and not avisos.lista


def test_enquanto_trabalha_nao_le_a_janela(vigia):
    avisos, tocou, tela = vigia
    avisos.somar(Aviso("a nota saiu", janela="w-1", titulo="ERP", texto="Autorizada"))
    tela["textos"] = ["Autorizada"]
    avisos.pausado = lambda: True
    avisos.conferir(AGORA)
    assert not tocou
    avisos.pausado = lambda: False
    avisos.conferir(AGORA + 1)
    assert tocou == ["a nota saiu"]


@pytest.fixture
def ferramentas(tmp_path, monkeypatch):
    from test_mesa import MaoDeMesa

    monkeypatch.setenv("PIQUI_PASTA", str(tmp_path))
    monkeypatch.setattr(mesa.time, "sleep", lambda _: None)
    monkeypatch.setattr(Avisos, "_vigiar", lambda self: None)
    f = Ferramentas(MaoDeMesa(), lambda *_: False)
    f.usar("listar_janelas", {})
    return f


def usar(f, nome, **dados):
    texto, erro = f.usar(nome, dados)
    return json.loads(texto), erro


def test_ferramenta_confere_o_pedido(ferramentas):
    f, daqui_a_pouco = ferramentas, (dt.datetime.now() + dt.timedelta(minutes=5)).isoformat(timespec="minutes")
    vazio = {"recado": "x", "hora": "", "janela": "", "texto": "", "sumir": False, "pasta": ""}
    for ruim in (
        {},
        {"hora": "amanhã"},
        {"hora": "2020-01-01T10:00"},
        {"hora": daqui_a_pouco, "pasta": "downloads"},
        {"janela": "j1"},
        {"janela": "j9", "texto": "pronto"},
        {"pasta": "inventada"},
    ):
        assert usar(f, "me_avisar", **{**vazio, **ruim})[1], ruim
    assert not f.avisos.lista
    saida, erro = usar(f, "me_avisar", **{**vazio, "hora": daqui_a_pouco})
    assert not erro and saida["combinado"].endswith(": x")
    assert usar(f, "avisos_combinados", cancelar="")[0]["avisos"].keys() == {saida["codigo"]}
    assert usar(f, "avisos_combinados", cancelar="todos")[0] == {"cancelados": 1, "avisos": {}}


def test_texto_que_ja_esta_na_tela_nao_vira_aviso(ferramentas):
    f = ferramentas
    escrito = next(t for t in f._escrito_em("w-1") if t)
    comum = {"recado": "x", "hora": "", "janela": "j1", "pasta": ""}
    assert "já está" in usar(f, "me_avisar", **comum, texto=escrito, sumir=False)[0]["erro"]
    assert "não está" in usar(f, "me_avisar", **comum, texto="Autorizada", sumir=True)[0]["erro"]
    assert not usar(f, "me_avisar", **comum, texto="Autorizada", sumir=False)[1]
    with pytest.raises(JanelaFechada):
        f._escrito_em("w-77")


@pytest.mark.parametrize(
    ("fala", "esperado"),
    [
        ("Me avisa daqui a 10 minutos.", "10|"),
        ("me lembra em cinco minutos de ligar pra Ana Conceição", "5|ligar pra Ana Conceição"),
        ("Me lembre daqui a uma hora e meia de tirar o relatório.", "90|tirar o relatório"),
        ("me chama daqui a meia hora", "30|"),
        ("me avisa em 2 horas que a reunião começou", "120|a reunião começou"),
        ("me avisa quando a nota sair", None),
        ("me lembra em dezembro de pagar", None),
        ("me lembra em 40 horas", None),
    ],
)
def test_lembrete_simples_nao_gasta_ia(fala, esperado):
    achado = interpretar(fala)
    assert (achado[1] if achado else None) == esperado
    assert not achado or achado[0] == "lembrar"
