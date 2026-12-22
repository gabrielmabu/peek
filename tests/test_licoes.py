"""O que a pessoa ensina: guardar, achar de novo e não misturar uma tela com outra."""

import os
from pathlib import Path

import pytest

from piko.licoes import (
    PRONTAS,
    Licao,
    LicaoInvalida,
    Licoes,
    Lugar,
    Passo,
    escrever,
    generalizar,
    interpretar,
    mesma_janela,
    parecidas,
)


@pytest.fixture
def licoes(tmp_path):
    return Licoes(tmp_path / "licoes", prontas=None)


def onde(nome, alvo, janela="Contas a Receber"):
    return Licao("onde", (nome,), "erp", janela, (Passo("clicar", alvo, janela),))


BAIXA = Licao(
    "como",
    ("dar baixa no boleto",),
    "erp",
    "Contas a Receber",
    (
        Passo("clicar", "Localizar", "Contas a Receber"),
        Passo("escrever", "Número", "Localizar título", "4512", muda=True),
        Passo("escrever", "Vendedor", "Localizar título", 'Ana "Matriz"'),
        Passo("teclas", "f10", "Contas a Receber"),
        Passo("clicar", "", "Contas a Receber", lugar=Lugar("cima-direita", 40, 30, "iVBOR")),
    ),
)


def test_o_arquivo_vai_e_volta_igual():
    assert interpretar(escrever(BAIXA), "x") == BAIXA
    para_fora = escrever(BAIXA, com_exemplos=False)
    assert "4512" not in para_fora and "iVBOR" not in para_fora and "Matriz" in para_fora
    assert interpretar(para_fora, "x").passos[1].muda


def test_arquivo_com_erro_explica_e_nao_atrapalha_os_outros(licoes):
    licoes.guardar(BAIXA)
    (licoes.pasta / "torta.toml").write_text('tipo = "como"\nquando = ["x"]\n', encoding="utf-8")
    assert [x.nome for x in licoes.lista] == ["dar baixa no boleto"]
    for texto, motivo in (
        ("tipo = 1", "tipo"),
        ('tipo = "como"\nquando = ["x"]\n[[passos]]\nvoar = "x"', "use um destes"),
        ('tipo = "valor"\ncampo = "Produto"', "faltam"),
        ('tipo = "onde"\nquando = ["x"]\n[[passos]]\nclicar = ""\nlugar = { canto = "meio", x = 1, y = 2 }', "canto"),
    ):
        with pytest.raises(LicaoInvalida, match=motivo):
            interpretar(texto, "x")


def test_passo_que_a_ia_completa_vai_sem_o_exemplo_para_o_projeto():
    passos = (Passo("completar", "escolher na tabela", "Contas", "PADARIA SOL"), Passo("clicar", "Baixar", "Contas"))
    licao = Licao("como", ("dar baixa",), "erp", "Contas", passos)
    assert interpretar(escrever(licao), "x") == licao and licao.muda
    assert "PADARIA SOL" not in escrever(licao, com_exemplos=False)


def test_acha_o_lugar_do_jeito_que_a_pessoa_fala(licoes):
    licoes.guardar(onde("dar baixa", "Baixar título"))
    achada = licoes.onde("dar baixa", "erp", "Contas a Receber - Empresa 01")
    assert achada and achada.alvo.alvo == "Baixar título"
    assert licoes.onde("a baixa", "erp", "Contas a Receber") and licoes.onde("dar a baixa", "erp", "Contas a Receber")
    assert licoes.onde("a baixa", "erp", "Contas a Receber", exato=True) is None
    assert licoes.onde("baixa parcial", "erp", "Contas a Receber") is None  # é outra coisa
    assert licoes.onde("dar baixa", "erp", "Contas a Pagar") is None
    assert licoes.onde("dar baixa", "chrome", "Contas a Receber") is None


def test_ensinar_de_novo_vale_a_ultima(licoes):
    licoes.guardar(onde("dar baixa", "Estornar"))
    licoes.guardar(onde("dar baixa", "Baixar título"))
    assert [x.alvo.alvo for x in licoes.lista] == ["Baixar título"]
    licoes.guardar(onde("quitar o boleto", "Baixar título"))  # outro nome para o mesmo botão
    (unica,) = licoes.lista
    assert unica.quando == ("dar baixa", "quitar o boleto")
    licoes.apagar(unica)
    assert licoes.lista == []


def test_valor_corrigido_nos_dois_sentidos_nao_briga(licoes):
    um = Licao("valor", (), "erp", "Pedido", campo="Produto", de="Água 20L", para="Água 20L Retornável")
    licoes.guardar(um)
    licoes.guardar(Licao("valor", (), "erp", "Pedido", campo="Produto", de="Água 20L Retornável", para="Água 20L"))
    assert [(x.de, x.para) for x in licoes.lista] == [("Água 20L Retornável", "Água 20L")]


def test_dois_arquivos_na_mesma_hora_nao_enganam(licoes, monkeypatch):
    """No Windows, o relógio do disco anda aos saltos: a lição trocada tinha a mesma hora e o mesmo tamanho."""
    hora = 1_700_000_000_000_000_000
    escreve = Path.write_text

    def na_mesma_hora(self, *partes, **resto):
        escreve(self, *partes, **resto)
        os.utime(self, ns=(hora, hora))

    monkeypatch.setattr(Path, "write_text", na_mesma_hora)
    for de, para in (("A", "B"), ("B", "A")):
        licoes.guardar(Licao("valor", (), "erp", "Pedido", campo="Produto", de=de, para=para))
        assert [(x.de, x.para) for x in licoes.lista] == [(de, para)]


def test_tarefa_pelo_pedido(licoes):
    licoes.guardar(BAIXA)
    licoes.guardar(Licao("como", ("fechar o caixa",), "erp", "Caixa", (Passo("clicar", "Fechar"),)))
    assert [x.nome for x in licoes.tarefas("Dá baixa no boleto 9981 da Padaria Sol")] == ["dar baixa no boleto"]
    assert licoes.tarefas("Que horas são?") == []
    assert licoes.igual("Fecha o caixa").nome == "fechar o caixa"
    assert licoes.igual("Fecha o caixa de ontem") is None
    assert licoes.igual("Fecha o caixa 2") is None  # o número é novo: quem entende o pedido é a IA


def test_o_mesmo_verbo_de_varios_jeitos(licoes):
    for ensinado, pedido in {
        "dar baixa": "Dá baixa no 9981",
        "abrir o dia": "Abre o dia",
        "tirar as notas": "Tira a nota da Padaria Sol",
        "fechar os caixas": "Fecha o caixa",
    }.items():
        assert parecidas(ensinado, pedido) == 1, ensinado
    assert parecidas("abrir o dia", "Fecha o dia") < 0.6


def test_titulos_de_janela():
    assert mesma_janela("Pedido", "Pedido 4512 - Padaria Sol")
    assert mesma_janela("Sistema X - Contas a Receber", "Sistema X - Contas a Receber (3)")
    assert not mesma_janela("Contas a Receber", "Contas a Pagar")
    assert not mesma_janela("Sistema X - Contas a Receber", "Sistema X - Contas a Pagar")


def test_o_que_muda_sai_do_nome():
    assert generalizar("dar baixa no boleto 4512 da Padaria Sol", ["4512", "Padaria Sol"]) == "dar baixa no boleto"
    assert generalizar("lança 50 galões pro Mercado São João", ["50", "Mercado São João"]) == "lança galões"
    assert generalizar("4512") == "4512"


def test_lugar_acompanha_o_canto_mais_perto():
    janela = {"x": 100, "y": 50, "width": 800, "height": 600}
    lugar = Lugar.de(860, 90, janela)
    assert lugar.canto == "cima-direita" and lugar.na_tela(janela) == (860, 90)
    assert lugar.na_tela({"x": 0, "y": 0, "width": 1200, "height": 700}) == (1160, 40)
    assert Lugar.de(120, 640, janela).canto == "baixo-esquerda"


def test_o_que_vem_com_o_programa_e_valido():
    for arquivo in PRONTAS.glob("*.toml"):
        assert interpretar(arquivo.read_text(encoding="utf-8"), arquivo.stem).nome
