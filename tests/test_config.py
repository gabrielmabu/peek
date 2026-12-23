"""As preferências, com mais de um Piko aberto guardando no mesmo arquivo."""

import json
import sys
import threading

import pytest

from piko.assistente import config
from piko.assistente.config import Config, ligado_ao_claude, ligar_ao_claude


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("PIKO_PASTA", str(tmp_path))
    return tmp_path


def test_um_piko_nao_desfaz_o_que_o_outro_guardou(pasta):
    """O do programa fica aberto o dia todo, e o do Claude guarda um “sempre”. Ao sair, o primeiro grava a posição."""
    Config().salvar()
    programa, claude = Config.ler(), Config.ler()
    claude.liberados = ["salvar x"]
    claude.salvar()
    programa.x, programa.modelo = 7, "outro"
    programa.salvar()
    agora = Config.ler()
    assert (agora.x, agora.modelo, agora.liberados) == (7, "outro", ["salvar x"])
    assert programa.liberados == ["salvar x"]


def test_os_dois_mudaram_a_mesma_lista(pasta):
    Config(liberados=["a", "b"], notas=["um"], recusadas={"x": 1, "y": 1}).salvar()
    um, outro = Config.ler(), Config.ler()
    um.liberados, um.notas, um.recusadas = ["b", "c"], ["um", "dois"], {"x": 2, "y": 1}
    outro.liberados, outro.notas, outro.recusadas = ["a", "b", "d"], ["um", "três"], {"y": 1, "z": 1}
    um.salvar()
    outro.salvar()
    agora = Config.ler()
    assert sorted(agora.liberados) == ["b", "c", "d"]  # o “a” que a pessoa tirou não volta
    assert agora.notas == ["um", "dois", "três"] and agora.recusadas == {"y": 1, "z": 1}
    agora.notas = ["dois", "três", "um"]
    agora.salvar()
    assert Config.ler().notas == ["dois", "três", "um"]


def test_tirar_num_piko_vale_no_outro_na_mesma_hora(pasta):
    Config(liberados=["salvar x", "excel"], ver_tela=True, x=1).salvar()
    programa, claude = Config.ler(), Config.ler()
    programa.liberados, programa.ver_tela, programa.x = ["excel"], False, 9
    programa.salvar()
    claude.reler("liberados", "ver_tela")
    assert claude.liberados == ["excel"] and not claude.ver_tela and claude.x == 1
    (pasta / "assistente.json").unlink()
    claude.reler("liberados")
    assert claude.liberados == ["excel"]


def test_arquivo_pela_metade_espera_quem_esta_gravando(pasta):
    Config(notas=["guarda"]).salvar()
    arquivo = pasta / "assistente.json"
    inteiro = arquivo.read_text(encoding="utf-8")
    arquivo.write_text(inteiro[:40], encoding="utf-8")
    fio = threading.Timer(0.08, lambda: arquivo.write_text(inteiro, encoding="utf-8"))
    fio.start()
    assert Config.ler().notas == ["guarda"]
    fio.join()
    for ruim in ("{quebrado", "[1, 2]", ""):
        arquivo.write_text(ruim, encoding="utf-8")
        assert Config.ler() == Config()


def test_sabe_se_ja_esta_no_aplicativo_do_claude(tmp_path, monkeypatch):
    arquivo = tmp_path / "claude_desktop_config.json"
    monkeypatch.setattr(config, "configs_do_claude", lambda: [tmp_path / "nao_existe.json", arquivo])
    assert not ligado_ao_claude()
    arquivo.write_text('{"mcpServers": {"outro": {"command": "x"}}}', encoding="utf-8")
    assert not ligado_ao_claude()
    ligar_ao_claude([arquivo])
    assert ligado_ao_claude()
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    dados["mcpServers"]["piko"]["command"] = sys.executable + "-que-mudou-de-lugar"
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    assert not ligado_ao_claude()
