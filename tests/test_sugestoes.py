"""Oferecer ajuda sem atrapalhar: percebe repetição, não insiste e não olha o que não pode."""

import pytest

from piko.assistente.sugestoes import DE_NOVO, INTERVALO, BomSenso, Observador, Repeticoes, Sugestao
from piko.licoes import Licao, Licoes, Passo
from piko.teclado import Gesto

BAIXA = ("Localizar", "Baixar título", "Confirmar")


def seguidas(r, nomes, inicio=0.0):
    achadas = [r.somar(("erp", "Contas", n), inicio + i) for i, n in enumerate(nomes)]
    return [tuple(p[2] for p in a) for a in achadas if a]


def test_percebe_na_terceira_vez():
    assert seguidas(Repeticoes(), BAIXA * 2) == []
    assert seguidas(Repeticoes(), BAIXA * 3) == [BAIXA]


def test_nao_se_engana_com_o_que_e_normal():
    assert seguidas(Repeticoes(), ["Próximo"] * 30) == []
    assert seguidas(Repeticoes(), ["Próximo", "Anterior"] * 20) == []
    assert seguidas(Repeticoes(), [f"Botão {i}" for i in range(60)]) == []


def test_acha_mesmo_com_outra_coisa_no_meio():
    r = Repeticoes()
    assert seguidas(r, [*BAIXA, "Imprimir", *BAIXA, "Ajuda", "Sair", *BAIXA]) == [BAIXA]


def test_esquece_depois_de_horas():
    r = Repeticoes()
    seguidas(r, BAIXA * 2)
    assert seguidas(r, BAIXA, inicio=4 * 3600) == []


def test_bom_senso():
    senso, a, b = BomSenso(), Sugestao("repetiu", "a", ""), Sugestao("repetiu", "b", "")
    assert senso.pode(a, 0)
    senso.fez(a, 0)
    assert not senso.pode(b, INTERVALO - 1) and senso.pode(b, INTERVALO)
    assert not senso.pode(a, INTERVALO) and senso.pode(a, DE_NOVO)
    senso.recusou(a)
    assert senso.pode(a, DE_NOVO)
    senso.recusou(a)
    assert not senso.pode(a, DE_NOVO * 9)


class Mao:
    titulo, programa = "Contas a Receber 4512", "erp.exe"

    def janelas(self):
        return [{"id": "w-1", "title": self.titulo, "app_name": self.programa, "pid": 7}]


@pytest.fixture
def observador(tmp_path):
    mao = Mao()
    tarefas = []
    o = Observador(
        mao, lambda j: "banco" not in j["title"], Licoes(tmp_path, prontas=None), lambda: tarefas, None, None
    )
    o.mao, o.lista = mao, tarefas
    return o


def clique(nome, papel="button"):
    return Gesto("clique", "w-1", 1, 1, nome, papel)


def test_oferece_aprender_o_que_repete(observador):
    ofertas = [observador.notar(clique(n), i * 10.0) for i, n in enumerate(BAIXA * 3)]
    (oferta,) = [o for o in ofertas if o]
    assert oferta.tipo == "repetiu" and oferta.passos == BAIXA and "3 vezes" in oferta.texto


def test_item_de_menu_conta_mesmo_sem_janela(observador):
    """Aconteceu no Windows de verdade: a janelinha do menu some com o clique, e o passo do meio se perdia."""

    def gesto(nome, janela, pid=7):
        return Gesto("clique", janela, 1, 1, nome, "menuitem", pid=pid)

    voltas = [gesto("Movimento", "w-1"), gesto("Incluir", "w-90"), gesto("Cadastros", "w-1")] * 3
    ofertas = [observador.notar(g, i * 10.0) for i, g in enumerate(voltas)]
    (oferta,) = [o for o in ofertas if o]
    assert oferta.passos == ("Movimento", "Incluir", "Cadastros")
    antes = len(observador.repeticoes.passos)
    observador.notar(gesto("Transferir", "w-91", pid=99), 200.0)  # menu de outro programa: não se sabe qual
    assert len(observador.repeticoes.passos) == antes


def test_link_e_campo_nao_contam(observador):
    assert not any(observador.notar(clique(n, "link"), i * 10.0) for i, n in enumerate(BAIXA * 5))
    assert observador.repeticoes.passos == []


def test_janela_proibida_nao_e_olhada(observador):
    observador.mao.titulo = "banco"
    assert not any(observador.notar(clique(n), i * 10.0) for i, n in enumerate(BAIXA * 5))
    assert observador.repeticoes.passos == []


def test_lembra_do_que_ja_sabe_e_do_que_falta_aprender(observador):
    observador.lista.append({"nome": "conferir o caixa", "onde": "Contas, todo dia"})
    oferta = observador.notar(clique("Novo"), 0)
    assert oferta.tipo == "quero_aprender" and "conferir o caixa" in oferta.texto
    observador.licoes.guardar(
        Licao("como", ("conferir o caixa",), "erp", "Contas a Receber", (Passo("clicar", "Conferir"),))
    )
    oferta = observador.notar(clique("Novo"), INTERVALO + 1)
    assert oferta.tipo == "sei_fazer" and oferta.nome == "conferir o caixa"
    assert observador.notar(clique("Novo"), INTERVALO + 60) is None
