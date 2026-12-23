"""Só com a NVIDIA: o que acontece quando a fila do modelo principal emperra."""

import json

import pytest
from test_assistente import preparar

from piko.assistente import compativel
from piko.assistente.compativel import NVIDIA, RESERVA, AgenteCompativel, Demorou, Lotacao, Ocupado, Recusado

PRINCIPAL = NVIDIA[0]


def diz(texto):
    return {"role": "assistant", "content": texto}


def chama(nome, **dados):
    funcao = {"name": nome, "arguments": json.dumps(dados)}
    return {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": funcao}]}


@pytest.fixture
def ela(monkeypatch):
    """O agente só com a NVIDIA. `montar(principal, reserva)` dá as respostas de cada modelo, na ordem."""
    _, f, _ = preparar()
    filas, idas, avisos, relogio = {}, [], [], [1000.0]

    def pedir(url, chave, corpo=None, prazo=0):
        assert url.startswith(NVIDIA[1]) and chave == "n"
        idas.append((corpo["model"], prazo, json.loads(json.dumps(corpo))))
        resposta = filas[corpo["model"]].pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return {"choices": [{"message": resposta}], "usage": {"prompt_tokens": 10, "completion_tokens": 1}}

    monkeypatch.setattr(compativel, "pedir", pedir)
    monkeypatch.setattr(compativel.time, "monotonic", lambda: relogio[0])
    f.avisar = avisos.append
    nada = lambda *_: None  # noqa: E731
    a = AgenteCompativel(NVIDIA[1], "n", f, nada, nada, nada, PRINCIPAL)
    a.f, a.idas, a.avisos, a.relogio = f, idas, avisos, relogio

    def montar(principal=(), reserva=()):
        idas.clear()
        filas.update({PRINCIPAL: list(principal), RESERVA: list(reserva)})

    def provou():
        if a.lotacao.prova:
            a.lotacao.prova.join(5)

    a.montar, a.provou = montar, provou
    return a


def quem(a):
    return [modelo for modelo, *_ in a.idas]


def test_o_reserva_atende_quando_o_principal_emperra(ela):
    """Numa manhã, o principal levava meio minuto por resposta, e o reserva, menos de um segundo."""
    ela.montar([Demorou("demorou")], [diz("Oi!")])
    assert ela.conversar("oi") == "Oi!" and quem(ela) == [PRINCIPAL, RESERVA]
    assert ela.idas[0][1] == compativel.PRAZO_DA_PRIMEIRA < ela.idas[1][1]
    assert RESERVA in ela.quem and "cheio" in ela.quem  # o histórico diz quem foi e por quê
    assert len(ela.avisos) == 1 and "acerta menos" in ela.avisos[0]
    assert not ela.f.enxerga  # a tela não vai para ela em imagem
    ela.montar([], [diz("De novo.")])
    assert ela.conversar("abre a agenda") == "De novo." and quem(ela) == [RESERVA]  # não espera outra vez
    assert len(ela.avisos) == 1


def test_so_o_reserva_recebe_os_lembretes(ela):
    """Ele travava pedindo o CNPJ, que ninguém tinha citado."""
    ela.montar([Demorou("demorou")], [diz("Oi!")])
    ela.conversar("oi")
    principal, reserva = (corpo["messages"][0]["content"] for *_, corpo in ela.idas)
    assert reserva.startswith(principal) and "CNPJ" in reserva and "CNPJ" not in principal


def test_avisa_tambem_quando_o_pedido_ja_comeca_pelo_reserva(ela):
    """A conferência da chave, ou o “onde eu clico?”, pode ter visto antes que a fila encheu."""
    ela.lotacao.emperrou()
    ela.montar([], [diz("Oi!"), diz("Oi!")])
    ela.conversar("oi")
    ela.conversar("oi de novo")
    assert quem(ela) == [RESERVA] * 2 and len(ela.avisos) == 1 and "acerta menos" in ela.avisos[0]


def test_o_principal_so_volta_quando_um_pedido_inteiro_mostra_que_ele_esta_rapido(ela):
    """Com a fila cheia, um “oi” sozinho já veio em menos de um segundo, e o pedido seguinte levou trinta."""
    ela.montar([Ocupado("cheio", 300)], [diz("Oi!")])
    ela.conversar("oi")
    ela.relogio[0] += compativel.DESCANSO + 1  # ele pediu cinco minutos
    ela.montar([], [diz("Oi!")])
    ela.conversar("abre a agenda")
    ela.provou()
    assert quem(ela) == [RESERVA]
    ela.relogio[0] += 300
    ela.montar([Demorou("demorou")], [diz("Oi!")])
    ela.conversar("abre a agenda")  # quem espera pela prova não é a pessoa
    ela.provou()
    prova = next(corpo for modelo, _, corpo in ela.idas if modelo == PRINCIPAL)
    assert prova["tools"] and prova["messages"][0]["role"] == "system" and prova["max_tokens"] == 1
    assert prova["messages"][1:] == [{"role": "user", "content": "oi"}]  # nada da pessoa
    ela.relogio[0] += compativel.DESCANSO + 1
    ela.montar([diz("oi")])
    ela.aquecer()  # ela começou a falar: dá tempo de saber antes do pedido
    ela.provou()
    ela.montar([diz("Voltei.")])
    assert ela.conversar("abre a agenda") == "Voltei." and quem(ela) == [PRINCIPAL] and ela.quem == PRINCIPAL


def test_troca_no_meio_do_pedido_sem_repetir_o_que_ja_foi_feito(ela):
    ela.montar([chama("listar_janelas"), Demorou("demorou")], [diz("São duas.")])
    assert ela.conversar("quantas janelas estão abertas?") == "São duas."
    assert quem(ela) == [PRINCIPAL, PRINCIPAL, RESERVA] and ela.idas[1][1] == compativel.PRAZO
    conversa = ela.idas[-1][2]["messages"]
    assert [m["role"] for m in conversa[-3:]] == ["user", "assistant", "tool"]  # o que ele já leu vai junto


def test_conta_sem_o_reserva_volta_ao_principal_com_paciencia(ela):
    ela.montar([Demorou("demorou"), diz("Demorei, mas vim.")], [Recusado("não achei esse modelo", 404)])
    assert ela.conversar("oi") == "Demorei, mas vim."
    assert quem(ela) == [PRINCIPAL, RESERVA, PRINCIPAL] and ela.idas[-1][1] == 60
    ela.montar([Demorou("a NVIDIA não respondeu em 60 segundos")])
    with pytest.raises(RuntimeError, match="Tente mais tarde, ou troque em Modelo"):
        ela.conversar("oi")


def test_chave_recusada_nao_e_fila_cheia(ela):
    ela.montar([Recusado("a chave da NVIDIA não foi aceita", 401)])
    with pytest.raises(RuntimeError, match="não foi aceita"):
        ela.conversar("oi")
    assert not ela.lotacao.cheia and quem(ela) == [PRINCIPAL]
    with pytest.raises(Recusado):
        ela.montar([Recusado("a chave da NVIDIA não foi aceita", 401)])
        Lotacao().medir("n")
