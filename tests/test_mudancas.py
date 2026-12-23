"""O que a pessoa fez na planilha, contado de um jeito que sirva para a do mês que vem."""

from piko.assistente.mudancas import Folha, letra, o_que_mudou

TITULOS = ("Produto", "Custo", "Qtd", "Preço")
LINHAS = (("Água 20L", "8", "50", "12,50"), ("Água 500ml", "1", "10", "1,20"), ("Copo", "3", "7", "4,00"))


def folha(*linhas, formulas=(), escritas=(), **mais):
    linhas = linhas or (TITULOS, *LINHAS)
    return Folha(
        "vendas.xlsx", "Plan1", 1, 1, linhas, formulas or linhas, escritas or linhas, **{"ao_todo": len(linhas), **mais}
    )


def test_nada_mudou():
    assert o_que_mudou(folha(), folha()) == ""
    assert folha().mesma(Folha("vendas", "Plan1", 1, 1, ())) and not folha().mesma(Folha("vendas", "Plan2", 1, 1, ()))


def test_apagou_e_criou_colunas():
    sem_custo = tuple((a, *resto[1:]) for a, *resto in (TITULOS, *LINHAS))
    assert o_que_mudou(folha(), folha(*sem_custo)) == "apagou a coluna “Custo”"
    com_total = ((*TITULOS, "Total"), *((*linha, "625") for linha in LINHAS))
    formulas = ((*TITULOS, "Total"), *((*linha, "=RC[-2]*RC[-1]") for linha in LINHAS))
    escritas = ((*TITULOS, "Total"), *((*linha, f"=C{n}*D{n}") for n, linha in enumerate(LINHAS, 2)))
    dito = o_que_mudou(folha(), folha(*com_total, formulas=formulas, escritas=escritas))
    assert dito == "criou a coluna “Total” em E, com =C2*D2 na linha 2, repetida até a linha 4"


def test_renomeou_e_trocou_de_ordem():
    outro = (("Produto", "Custo", "Quantidade", "Preço"), *LINHAS)
    assert o_que_mudou(folha(), folha(*outro)) == "trocou o título da coluna “Qtd” para “Quantidade”"
    ordenada = (TITULOS, LINHAS[1], LINHAS[2], LINHAS[0])
    assert o_que_mudou(folha(), folha(*ordenada)) == "mudou a ordem das linhas, pela coluna “Custo”, em ordem crescente"


def test_apagou_linhas():
    assert o_que_mudou(folha(), folha(TITULOS, LINHAS[0])) == "apagou 2 linhas, como “Água 500ml  1  10  1,20”"
    grande = folha(ao_todo=9000)  # só o começo foi lido
    assert o_que_mudou(grande, folha(TITULOS, *LINHAS[1:], LINHAS[0], ao_todo=8990)) == "apagou 10 linhas"


def test_celulas_soltas():
    nova = (TITULOS, ("Água 20L", "8", "50", "13,00"), *LINHAS[1:])
    assert o_que_mudou(folha(), folha(*nova)) == "D2 = 13,00 (era 12,50)"
    vazia = (TITULOS, ("Água 20L", "", "50", "12,50"), *LINHAS[1:])
    assert o_que_mudou(folha(), folha(*vazia)) == "apagou B2"


def test_letras_das_colunas():
    assert [letra(n) for n in (1, 26, 27, 28, 703)] == ["A", "Z", "AA", "AB", "AAA"]
