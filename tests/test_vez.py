"""Um mascote por vez na tela."""

import os
import time

import pytest

from piko.assistente.vez import VALE, Vez


def test_a_vez_passa_de_um_para_o_outro_e_vence(tmp_path):
    arquivo = tmp_path / "vez"
    um, outro = Vez(arquivo, 1), Vez(arquivo, 2)
    assert not um.minha() and not um.de_outro()
    um.pegar()
    assert um.minha() and outro.de_outro()
    outro.pegar()
    assert outro.minha() and um.de_outro()
    um.largar()
    assert outro.minha()  # só larga quem tem
    velho = time.time() - VALE - 1
    os.utime(arquivo, (velho, velho))
    assert not outro.minha() and not um.de_outro()


@pytest.fixture
def pikos(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("PIKO_PASTA", str(tmp_path))
    try:
        from PySide6.QtWidgets import QApplication

        from piko.assistente.app import Assistente
    except ImportError as erro:
        pytest.skip(f"sem tela: {erro}")
    QApplication.instance() or QApplication([])
    dois = [Assistente(conector=True), Assistente(conector=True)]
    for i, a in enumerate(dois, 1):
        a.vez = Vez(tmp_path / "vez", i)
        a.mostrar()
    yield dois
    for a in dois:
        a.rodizio.stop()
        a.vigia.stop()
        a.avatar.hide()
        a.balao.hide()


def test_o_do_claude_so_aparece_quando_trabalha(pikos):
    um, outro = pikos
    assert not um.avatar.isVisible() and not outro.avatar.isVisible()
    um._passo("excel_ler")
    assert um.avatar.isVisible()
    outro._passo("excel_ler")
    um._ver_a_vez()
    assert outro.avatar.isVisible() and not um.avatar.isVisible() and not um.balao.isVisible()


def test_quem_espera_resposta_num_cartao_nao_some(pikos):
    um, outro = pikos
    um._passo("excel_salvar")
    um._perguntar("Salvar a planilha por cima?", [], "")
    outro._passo("excel_ler")
    um._ver_a_vez()
    assert um.avatar.isVisible() and um.balao.perguntando
