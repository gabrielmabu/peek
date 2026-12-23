"""Um mascote por vez na tela."""

import mmap
import os
import subprocess
import sys

import pytest

from piko.assistente import palco
from piko.assistente.palco import RECADO, VALE, Palco


def test_quem_trabalha_entra_em_cena_e_sai_quando_para(monkeypatch):
    memoria, agora = mmap.mmap(-1, RECADO.size), [1000.0]
    monkeypatch.setattr(palco.time, "monotonic", lambda: agora[0])
    um, outro = Palco(memoria, 1), Palco(memoria, 2)
    assert not um.sou_eu() and not um.ha_outro()
    um.entrar()
    assert um.sou_eu() and outro.ha_outro() and not um.ha_outro()
    outro.entrar()
    assert outro.sou_eu() and um.ha_outro()
    um.sair()
    assert outro.sou_eu()  # só sai quem está
    agora[0] += VALE + 1
    assert not outro.sou_eu() and not um.ha_outro()
    outro.entrar()
    outro.sair()
    assert um.em_cena() == 0


def test_vale_de_um_programa_para_o_outro(tmp_path, monkeypatch):
    monkeypatch.setenv("PIKO_PASTA", str(tmp_path))
    aqui = Palco(eu=1)
    assert aqui.em_cena() in (0, 1)
    codigo = "from piko.assistente.palco import Palco; Palco(eu=77).entrar()"
    subprocess.run([sys.executable, "-c", codigo], check=True, env=dict(os.environ))
    assert aqui.em_cena() == 77 and aqui.ha_outro()
    aqui.entrar()
    aqui.sair()


def test_sem_memoria_compartilhada_ele_ainda_funciona(tmp_path, monkeypatch):
    def recusa():
        raise PermissionError

    monkeypatch.setattr(palco, "pasta_de_dados", recusa)
    if sys.platform == "win32":
        de_verdade = mmap.mmap

        def sem_nome(*args, tagname=None):
            return recusa() if tagname else de_verdade(*args)

        monkeypatch.setattr(palco.mmap, "mmap", sem_nome)
    p = Palco(eu=5)
    p.entrar()
    assert p.sou_eu()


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
    memoria = mmap.mmap(-1, RECADO.size)
    dois = [Assistente(conector=True), Assistente(conector=True)]
    for i, a in enumerate(dois, 1):
        a.palco = Palco(memoria, i)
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
    um._ver_o_palco()
    assert outro.avatar.isVisible() and not um.avatar.isVisible() and not um.balao.isVisible()


def test_quem_espera_resposta_num_cartao_nao_some(pikos):
    um, outro = pikos
    um._passo("excel_salvar")
    um._perguntar("Salvar a planilha por cima?", [], "")
    outro._passo("excel_ler")
    um._ver_o_palco()
    assert um.avatar.isVisible() and um.balao.perguntando


def test_o_programa_aberto_da_lugar_e_volta(pikos):
    programa, claude = pikos
    programa.conector = False
    programa._ver_o_palco()
    assert programa.avatar.isVisible()
    claude._passo("excel_ler")
    programa._ver_o_palco()
    assert not programa.avatar.isVisible() and claude.avatar.isVisible()
    claude.palco.sair()
    programa._ver_o_palco()
    claude._ver_o_palco()
    assert programa.avatar.isVisible() and not claude.avatar.isVisible()
