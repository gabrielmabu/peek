"""Abrir pelo nome que a pessoa usa, como ela acharia no menu Iniciar."""

import json

import pytest

from piko import atalhos
from piko.assistente import ferramentas
from piko.assistente.ferramentas import Ferramentas
from piko.atalhos import dos_arquivos, endereco_do_site, escolher, soam_como
from piko.mao import ErroMao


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
    titulo, detalhes, sempre = cartoes[0]
    assert (titulo, sempre) == ("Abrir o programa “Protheus”?", "abrir protheus") and guardados == [sempre]
    assert detalhes["Atalho"] == "C:/mesa/Protheus.lnk" and "mouse" in detalhes["Vale também"]
    f.usar("abrir_programa", {"nome": "protheus"})
    assert len(cartoes) == 1 and len(abertos) == 2


def test_nao_abre_sem_sim_nem_quando_ha_duvida(bancada):
    f, _, abertos = bancada({"Protheus": "p.lnk"}, False)
    assert f.usar("abrir_programa", {"nome": "protheus"})[1] and not abertos
    f, cartoes, abertos = bancada({"Caixa 1": "a.lnk", "Caixa 2": "b.lnk"})
    saida, erro = f.usar("abrir_programa", {"nome": "caixa"})
    assert erro and "Caixa 1, Caixa 2" in saida and not cartoes and not abertos


def test_programa_ja_aberto_so_vem_para_a_frente(bancada):
    """Medido com um modelo de verdade: mandou abrir o sistema que já estava na tela, e ouviu que ele não existe."""
    f, cartoes, abertos = bancada({}, True)
    f.mao.abertas.append("Sistema Comercial - Loja 1")
    frente = []
    f.mao.trazer_para_frente = frente.append
    saida, erro = f.usar("abrir_programa", {"nome": "Sistema Comercial"})
    assert not erro and json.loads(saida)["ja_estava_aberto"] and frente == ["w-2"] and not cartoes and not abertos

    def abrir(programa, argumentos, prazo):
        raise ErroMao("APP_NOT_FOUND", "Bare launch name is not in the system directories")

    f.mao.abrir = abrir
    saida, erro = f.usar("abrir_programa", {"nome": "Gestor"})
    assert erro and "não achei o programa “Gestor”" in saida and "Bare launch" not in saida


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


def test_o_sim_de_abrir_vale_para_o_mouse_so_na_janela_que_abriu_e_so_neste_pedido(bancada):
    f, cartoes, _ = bancada({"Protheus": "p.lnk"}, True, True, True)
    f.usar("abrir_programa", {"nome": "protheus"})
    area, login = f.mao.janelas()
    f._licenca(login)
    assert len(cartoes) == 1
    f._licenca(area)  # as outras janelas continuam perguntando
    assert cartoes[-1][0].startswith("Usar o mouse") and cartoes[-1][1]["Janela"] == area["title"]
    f.novo_pedido("outro")
    f._licenca(login)
    assert len(cartoes) == 3


@pytest.mark.parametrize("caso", ["navegador", "terminal", "duas janelas", "já era sempre"])
def test_o_sim_de_abrir_nao_vale_para_o_mouse(bancada, caso):
    f, cartoes, _ = bancada({"Protheus": "p.lnk"}, True, True)
    programa = {"navegador": "chrome.exe", "terminal": "cmd.exe"}.get(caso, "erp.exe")
    antigas = f.mao.janelas
    f.mao.janelas = lambda: [{**j, "app_name": programa} for j in antigas()]
    if caso == "duas janelas":  # uma delas pode ser de outro programa
        f.abrir_caminho = lambda c: f.mao.abertas.extend(["Login - Protheus", "Lembrete"])
    if caso == "já era sempre":
        f.liberados.add("abrir protheus")
    f.usar("abrir_programa", {"nome": "protheus"})
    f._licenca(f.mao.janelas()[1])
    assert cartoes[-1][0] == "Usar o mouse e o teclado nesta janela?"


def test_nome_que_so_soa_parecido_mostra_o_que_a_pessoa_disse(bancada, monkeypatch):
    assert soam_como("Cloud Desktop", {n: n for n in ("Claude", "Docker Desktop", "Calculadora")}) == {
        "Claude": "Claude"
    }
    assert not soam_como("Sybe Browser", {"Google Chrome": "a", "Brave Browser": "b"})
    f, cartoes, abertos = bancada({}, "sempre", False)
    monkeypatch.setattr(atalhos, "parecidos", lambda nome: {"Claude": "c.lnk"})
    f.usar("abrir_programa", {"nome": "Cloud Desktop"})
    assert cartoes[0][0] == "Abrir o programa “Claude”?" and cartoes[0][1]["Você disse"] == "Cloud Desktop"
    f.usar("abrir_programa", {"nome": "Cloud Desktop"})  # é um palpite: pergunta mesmo com “sempre”
    assert len(cartoes) == 2 and abertos == ["c.lnk"]
    monkeypatch.setattr(atalhos, "parecidos", lambda nome: {"Claude": "c.lnk", "Clauder": "d.lnk"})
    saida, erro = f.usar("abrir_programa", {"nome": "Cloud"})
    assert erro and "Claude, Clauder" in saida and len(cartoes) == 2
