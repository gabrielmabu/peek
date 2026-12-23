"""O período do relatório acompanha o calendário, em vez de ficar preso ao dia da aula."""

import datetime as dt

from piko.datas import dizer, e_data, preencher, reconhecer

DIA = dt.date(2026, 12, 22)


def test_reconhece_as_datas_de_todo_mes():
    for valor, campo, regra in (
        ("22/12/2026", "Até", "{hoje:%d/%m/%Y}"),
        ("2026-12-22", "", "{hoje:%Y-%m-%d}"),
        ("21/12/26", "Data", "{ontem:%d/%m/%y}"),
        ("01/12/2026", "De", "{comeco_do_mes:%d/%m/%Y}"),
        ("31/12/2026", "Até", "{fim_do_mes:%d/%m/%Y}"),
        ("01/11/2026", "Data inicial", "{comeco_do_mes_passado:%d/%m/%Y}"),
        ("30/11/2026", "Data final", "{fim_do_mes_passado:%d/%m/%Y}"),
        ("01/01/2026", "", "{comeco_do_ano:%d/%m/%Y}"),
    ):
        assert reconhecer(valor, campo, DIA) == regra, valor
    for valor in ("15/08/2026", "4512", "22/12", "Água 20L", "", "99/99/2026"):
        assert reconhecer(valor, "Data", DIA) == "", valor


def test_no_dia_primeiro_o_nome_do_campo_decide():
    dia = dt.date(2026, 12, 1)
    assert "comeco_do_mes" in reconhecer("01/12/2026", "De", dia)
    assert "comeco_do_mes" in reconhecer("01/12/2026", "Data de início", dia)
    assert "hoje" in reconhecer("01/12/2026", "Até", dia) and "hoje" in reconhecer("01/12/2026", "Emissão", dia)


def test_outro_dia_a_regra_da_outra_data():
    outro = dt.date(2027, 2, 10)
    assert preencher("{comeco_do_mes:%d/%m/%Y}", outro) == "01/02/2027"
    assert preencher("{fim_do_mes:%d/%m/%Y}", outro) == "28/02/2027"
    assert preencher("{fim_do_mes_passado:%d/%m/%y}", outro) == "31/01/27"
    assert preencher("{hoje:%Y-%m-%d}", outro) == "2027-02-10"
    assert preencher("50", outro) == "50" and preencher("{x:y}", outro) == "{x:y}"  # o que não é regra fica como está


def test_a_pessoa_le_em_portugues():
    assert dizer("{hoje:%d/%m/%Y}") == "a data de hoje" and dizer("{comeco_do_mes:%d/%m/%Y}") == "o primeiro dia do mês"
    assert dizer("22/12/2026") == "" and e_data("22/12/2026") and not e_data("50,00")
