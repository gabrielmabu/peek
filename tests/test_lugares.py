"""Em que programa, site e documento a pessoa está, e como abrir de novo outro dia."""

import os
import threading
import time
from pathlib import Path

import pytest

from piko.assistente import lugares
from piko.assistente.lugares import Onde, onde
from piko.tela import Campo, Tela


def janela(titulo, programa="chrome"):
    return {"title": titulo, "app_name": f"{programa}.exe", "pid": 0, "id": "w-1"}


def pagina(site="", endereco="", **mais):
    return Tela("w-1", "", True, pagina=True, site=site, endereco=endereco, **mais)


def test_o_site_ganha_o_nome_que_a_pessoa_conhece():
    j = janela("Saibweb - Vendas - Google Chrome")
    aqui = onde(j, pagina("https://app.saibweb.com.br/vendas?token=abc#x"), "chrome")
    assert (aqui.nome, aqui.chave) == ("Saibweb", "app.saibweb.com.br")
    assert aqui.endereco == "https://app.saibweb.com.br/vendas"  # o que vem depois de ? pode ser um código de acesso
    assert onde(janela("SAIB WEB | Login"), pagina("https://saibweb.com.br/"), "chrome").nome == "SAIB WEB"
    assert onde(janela("Vendas - Google Chrome"), pagina("https://erp.empresa.com.br/"), "chrome").nome == "Empresa"
    assert onde(janela("Saibweb - Início"), pagina("http://192.168.0.10:8080/x"), "chrome").nome == "Saibweb"


def test_no_login_vale_so_o_comeco_do_endereco():
    login = pagina("https://app.saibweb.com.br/login", secretos=1)
    assert onde(janela("Entrar"), login, "chrome").endereco == "https://app.saibweb.com.br/"
    campos = tuple(Campo(f"c{i}", f"Campo {i}", "texto", "", "") for i in range(5))
    assert lugares.pede_login(login) and not lugares.pede_login(pagina(secretos=1, campos=campos))  # a do gerente


def test_enquanto_ela_escreve_o_endereco_ainda_nao_ha_lugar():
    assert onde(janela("Nova guia"), pagina(endereco="saib", foco_na_barra=True), "chrome") is None
    nova = onde(janela("Nova guia - Google Chrome"), pagina(endereco="chrome://newtab"), "chrome")
    assert nova == Onde("chrome", "Chrome") and lugares.e_busca(nova)
    assert lugares.e_busca(onde(janela("x"), pagina("https://www.google.com.br/search?q=a"), "chrome"))


def test_documentos_e_programas():
    tela = Tela("w-1", "", True)
    excel = onde(janela("vendas.xlsx  -  Modo de Exibição Protegido - Excel", "excel"), tela, "excel")
    assert excel.documento == "vendas.xlsx" and excel.mesmo(onde(janela("vendas.xlsx - Excel"), tela, "excel"))
    assert onde(janela("Excel", "excel"), tela, "excel") == Onde("excel", "Excel")
    assert onde(janela("*notas.txt - Bloco de Notas", "notepad"), tela, "notepad").documento == "notas.txt"
    assert onde(janela("Contas a Receber", "siga32"), tela, "siga32").nome == "Siga32"
    assert lugares.com_artigo(excel) == "vendas.xlsx" and lugares.com_artigo(Onde("chrome", "Chrome")) == "o Chrome"


def test_o_numero_do_arquivo_e_outro_a_cada_vez():
    for nome, modelo in {
        "base_vendas_20261222.xlsx": "base_vendas*.xlsx",
        "base_vendas (1).xlsx": "base_vendas*.xlsx",
        "20261222-1944.csv": "*.csv",
        "Relatório.pdf": "Relatório*.pdf",
    }.items():
        assert Path(lugares.com_curinga(Path("/d") / nome)).name == modelo


def test_acha_o_documento_pelo_titulo(tmp_path):
    velho, novo = tmp_path / "Vendas.xlsx", tmp_path / "vendas.csv"
    for i, arquivo in enumerate((velho, novo)):
        arquivo.write_text("x")
        os.utime(arquivo, (1000 + i, 1000 + i))
    assert (
        lugares.achar_documento("vendas", [tmp_path]) == novo
        and lugares.achar_documento("Vendas.xlsx", [tmp_path]) == velho
    )
    assert lugares.achar_documento("outra", [tmp_path]) is None


@pytest.mark.parametrize("trocado", [False, True])
def test_so_serve_o_arquivo_que_chegou_agora(tmp_path, trocado):
    modelo = str(tmp_path / "base*.xlsx")
    velho = tmp_path / "base_1.xlsx"
    velho.write_text("de ontem")
    antes = lugares.que_servem(modelo)
    assert lugares.esperar_novo(modelo, antes, 0.1) is None

    def baixar():
        (tmp_path / "base_2.xlsx.crdownload").write_text("pela metade")
        time.sleep(0.2)
        novo = velho if trocado else tmp_path / "base_2.xlsx"
        novo.write_text("de hoje")
        os.utime(novo, (time.time() + 5,) * 2)

    threading.Thread(target=baixar).start()
    assert lugares.esperar_novo(modelo, antes, 5).name == ("base_1.xlsx" if trocado else "base_2.xlsx")
