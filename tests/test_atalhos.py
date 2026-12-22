"""Abrir pelo nome que a pessoa usa, como ela acharia no menu Iniciar."""

import json

import pytest

from piqui import atalhos
from piqui.assistente import ferramentas
from piqui.assistente.ferramentas import Ferramentas
from piqui.atalhos import dos_arquivos, endereco_do_site, escolher


def test_acha_na_area_de_trabalho_e_no_menu(tmp_path):
    mesa, menu = tmp_path / "Área de Trabalho", tmp_path / "Programas"
    (menu / "TOTVS").mkdir(parents=True)
    mesa.mkdir()
    (mesa / "Pasta de fotos").mkdir()
    for arquivo in (mesa / "Protheus.lnk", mesa / "contrato.pdf", menu / "TOTVS" / "Protheus.lnk", menu / "Notas.url"):
        arquivo.write_text("x", encoding="utf-8")
    (menu / "TOTVS" / "Desinstalar Protheus.lnk").write_text("x", encoding="utf-8")
    achados = dos_arquivos([mesa, tmp_path / "não existe"], [menu])
    assert achados == {"Protheus": str(mesa / "Protheus.lnk"), "Notas": str(menu / "Notas.url")}


@pytest.mark.parametrize(
    ("pedido", "esperado"),
    [
        ("protheus", ["TOTVS Protheus 12"]),
        ("o sistema de pedidos", ["Sistema de Pedidos"]),
        ("Conferência", ["Conferencia"]),
        ("conferencia de notas", ["Conferência de Notas"]),
        ("caixa", ["Caixa Loja 1", "Caixa Loja 2"]),
        ("caixa loja 2", ["Caixa Loja 2"]),
        ("omie", []),
        ("o", []),
        ("", []),
    ],
)
def test_escolhe_sem_adivinhar(pedido, esperado):
    nomes = ("TOTVS Protheus 12", "Sistema de Pedidos", "Conferencia", "Conferência de Notas", "Caixa Loja 1")
    assert list(escolher(pedido, {n: n for n in (*nomes, "Caixa Loja 2")})) == esperado


def test_nome_exato_quando_ja_ha_um_site():
    lista = {"Outlook (classic)": "a", "Outlook": "b"}
    assert escolher("outlook", lista, exato=True) == {"Outlook": "b"}
    assert escolher("whatsapp", {"WhatsApp Beta": "a"}, exato=True) == {}


class Mao:
    def __init__(self):
        self.abertas = ["Área de trabalho"]

    def janelas(self):
        return [{"id": f"w-{i}", "title": t, "pid": 1, "app_name": "erp.exe"} for i, t in enumerate(self.abertas, 1)]


@pytest.fixture
def bancada(monkeypatch):
    monkeypatch.setattr(ferramentas.time, "sleep", lambda _: None)

    def montar(achados, *respostas):
        monkeypatch.setattr(atalhos, "achar", lambda nome, exato=False: achados)
        m, cartoes, abertos, fila = Mao(), [], [], list(respostas)

        def autorizar(titulo, detalhes, sempre=""):
            cartoes.append((titulo, dict(detalhes), sempre))
            return fila.pop(0)

        f = Ferramentas(m, autorizar)
        f.abrir_caminho = lambda c: abertos.append(c) or m.abertas.append("Login - Protheus")
        f.abrir_endereco = lambda e: abertos.append(e) or m.abertas.append("Notas - Chrome") or True
        return f, cartoes, abertos

    return montar


def test_abre_o_sistema_da_empresa_e_lembra_do_sempre(bancada):
    f, cartoes, abertos = bancada({"Protheus": "C:/mesa/Protheus.lnk"}, "sempre")
    guardados = []
    f.liberar = guardados.append
    saida, erro = f.usar("abrir_programa", {"nome": "o protheus"})
    assert not erro and json.loads(saida)["titulo"] == "Login - Protheus"
    esperado = ("Abrir o programa “Protheus”?", {"Atalho": "C:/mesa/Protheus.lnk"}, "abrir protheus")
    assert cartoes == [esperado] and guardados == ["abrir protheus"]
    f.usar("abrir_programa", {"nome": "protheus"})
    assert len(cartoes) == 1 and len(abertos) == 2


def test_nao_abre_sem_sim_nem_quando_ha_duvida(bancada):
    f, _, abertos = bancada({"Protheus": "p.lnk"}, False)
    assert f.usar("abrir_programa", {"nome": "protheus"})[1] and not abertos
    f, cartoes, abertos = bancada({"Caixa 1": "a.lnk", "Caixa 2": "b.lnk"})
    saida, erro = f.usar("abrir_programa", {"nome": "caixa"})
    assert erro and "Caixa 1, Caixa 2" in saida and not cartoes and not abertos


def test_terminal_nunca_ganha_sempre(bancada):
    f, cartoes, _ = bancada({"Windows PowerShell": "p.lnk"}, "sempre", True)
    f.usar("abrir_programa", {"nome": "powershell"})
    f.usar("abrir_programa", {"nome": "powershell"})
    assert [c[2] for c in cartoes] == ["", ""] and not f.liberados


def test_atalho_de_site_abre_no_navegador(bancada, tmp_path):
    atalho = tmp_path / "Notas.url"
    atalho.write_text("[InternetShortcut]\nURL=https://notas.exemplo.com.br/login\n", encoding="utf-8")
    assert endereco_do_site(str(atalho)) == "https://notas.exemplo.com.br/login" and not endereco_do_site("x.lnk")
    f, _, abertos = bancada({"Notas": str(atalho)}, True)
    assert not f.usar("abrir_programa", {"nome": "notas"})[1]
    assert abertos == ["https://notas.exemplo.com.br/login"]


def test_whatsapp_instalado_ganha_do_site(bancada):
    f, cartoes, abertos = bancada({"WhatsApp": r"shell:AppsFolder\WhatsApp!App"})
    f.usar("abrir_programa", {"nome": "WhatsApp"})
    assert abertos == [r"shell:AppsFolder\WhatsApp!App"] and not cartoes
    f, _, abertos = bancada({})
    f.usar("abrir_programa", {"nome": "whatsapp"})
    assert abertos == ["https://web.whatsapp.com/"]
