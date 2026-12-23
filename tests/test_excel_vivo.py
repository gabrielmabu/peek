"""O Excel aberto. As contas de valor rodam em qualquer lugar; o resto passa pelo pywin32 de verdade, no Windows."""

import datetime as dt
from decimal import Decimal

import pytest

from piko import excel_vivo
from piko.excel_vivo import Excel, ExcelIndisponivel, _formula, _para_excel, _texto


def test_formula_perigosa_vira_texto():
    for ruim in (
        '=HYPERLINK("http://x")', "=cmd|' /C calc'!A0", '=WEBSERVICE("http://x")', "+1+cmd", "@SUM(A1)", "-abc",
        "='C:\\[x.xls]Plan1'!A1", '=IF(A1>0,WEBSERVICE("http://x"),1)', "=CALL(1)", "=INDIRECT(A1)",
    ):  # fmt: skip
        assert str(_para_excel(ruim)[0]).startswith("'"), ruim


def test_formula_comum_passa_e_a_escrita_em_portugues_e_traduzida():
    for formula in ("=SUM(A1:A9)*2", '=IF(B2>=10,"ok; sim","não")', "=SUM(Vendas!C2:C10)", "='Mês 1'!A1+1", "=A1-B1"):
        assert _formula(formula) == formula
    assert _formula("=SOMA(C2:C10)") == "=SUM(C2:C10)"
    assert _formula('=SE(A1>0;MÉDIA(B1:B9);"a;b")') == '=IF(A1>0,AVERAGE(B1:B9),"a;b")'
    assert _formula("=soma(a1:a3)") == "=SUM(a1:a3)"
    assert _formula("Total = 10") == _formula("=") == ""


def test_valor_vai_pronto_e_codigo_continua_texto():
    prontos = {
        "12,50": (12.5, "decimal"), "1.234,5": (1234.5, ""), "50": (50.0, ""), "-3": (-3.0, ""), "": ("", ""),
        "R$ 1.234,50": (1234.5, "dinheiro"), "-R$ 10": (-10.0, "dinheiro"), "12,5%": (0.125, "porcento"),
        "22/12/2026": (46378, "data"), "09:30": (9.5 / 24, "hora"), "Água 20L": ("Água 20L", ""),
    }  # fmt: skip
    for texto, esperado in prontos.items():
        assert _para_excel(texto) == esperado, texto
    for codigo in ("0012", "31/02/2026", "81999998888", "12345678000199", "1/2", "10/2026", "1E5", "Mar 2026", "TRUE"):
        assert _para_excel(codigo) == (f"'{codigo}", ""), codigo
    for comum in ("Produto 1", "Setor 10", "Março", "(vazio)", "Maria 2026"):
        assert _para_excel(comum) == (comum, ""), comum


def test_valor_lido_vira_texto_sem_perder_algarismo():
    casos = {
        None: "", 12.5: "12,5", 12345678000199.0: "12345678000199", 0.1 + 0.2: "0,3", Decimal("7.50"): "7,5",
        True: "VERDADEIRO", -2146826246: "#N/D", dt.datetime(2026, 12, 1): "01/12/2026",
        dt.datetime(2026, 12, 1, 9, 5): "01/12/2026 09:05",
    }  # fmt: skip
    for valor, texto in casos.items():
        assert _texto(valor) == texto


# --- daqui para baixo, só com o pywin32 ---


@pytest.fixture
def excel(monkeypatch):
    pytest.importorskip("win32com.client.dynamic", reason="só existe no Windows")
    import excel_com

    monkeypatch.setattr(excel_vivo.time, "sleep", lambda _: None)

    def abrir(*linhas, **opcoes):
        app = excel_com.Aplicativo(*linhas, **opcoes)
        return app, Excel(excel_com.ligar(monkeypatch, app))

    return abrir


VENDAS = (("Mês", "Galões", None), ("Out", 1200.0, None), ("Nov", 1350.5, None), ("Dez", None, "x"))


def test_o_pywin32_continua_com_a_pegadinha(excel):
    """Se um dia isto falhar, o aviso no começo do excel_vivo.py pode sair."""
    _, x = excel(*VENDAS)
    assert x.folha.Range("A1:B3").Resize(2, 2).Address == "$B$2"


def test_le_tabela_selecao_e_coluna_inteira(excel):
    app, x = excel(*VENDAS)
    lido = x.ler("tudo")
    assert lido["valores"] == [["Mês", "Galões", ""], ["Out", "1200", ""], ["Nov", "1350,5", ""], ["Dez", "", "x"]]
    assert lido["area_usada"] == lido["intervalo"] == "A1:C4" and lido["abas"] == ["Vendas", "Metas"]
    assert lido["aba"] == "Vendas" and lido["pasta_de_trabalho"] == "Vendas.xlsx" and not lido["cortado"]
    assert x.ler("B:B")["valores"] == [["Galões"], ["1200"], ["1350,5"]] and x.ler("B2")["valores"] == [["1200"]]
    x.selecionar("A2:B3")
    assert x.ler("selecao")["valores"] == [["Out", "1200"], ["Nov", "1350,5"]]
    vazio = x.ler("F20:G30")
    assert vazio["valores"] == [] and vazio["intervalo"] == "F20:G30" and not vazio["cortado"]
    for ruim in ("A1;B2", "=HYPERLINK()", "Plan1!A1", "../x"):
        with pytest.raises(ValueError):
            x.ler(ruim)


def test_planilha_grande_vem_cortada(excel):
    _, x = excel(*[tuple(float(c) for c in range(20))] * 400)
    lido = x.ler("tudo")
    assert lido["cortado"] and lido["intervalo"] == "A1:T150" and len(lido["valores"]) == 150


def test_escreve_a_tabela_inteira_no_lugar_certo(excel):
    app, x = excel(*VENDAS)
    linhas = [["Produto", "Preço", "Entrega"], ["Água 20L", "12,50", "22/12/2026"], ["0012", "R$ 1.234,50"]]
    assert x.ocupadas("E2", 3, 3) == 0 and x.ocupadas("A1", 2, 2) == 4
    assert x.escrever("E2", linhas) == "E2:G4"
    v = app.folha.valores
    assert [v.get((2, c)) for c in (5, 6, 7)] == ["Produto", "Preço", "Entrega"]
    assert [v.get((3, c)) for c in (5, 6, 7)] == ["Água 20L", 12.5, 46378.0]
    assert [v.get((4, c)) for c in (5, 6, 7)] == ["0012", 1234.5, None]
    assert app.folha.mostrar((3, 7)) == "22/12/2026" and app.folha.mostrar((4, 6)) == "R$ 1234,50"
    assert v[(1, 1)] == "Mês" and v[(2, 2)] == 1200.0  # o que já estava continua


def test_uma_celula_e_formula(excel):
    app, x = excel(*VENDAS)
    assert x.escrever("B5", [["=SOMA(B2:B4)"]]) == "B5" and app.folha.valores[(5, 2)] == "=SUM(B2:B4)"
    assert x.recusadas == []
    x.escrever("B6", [['=HYPERLINK("http://x")', "ok"]])
    assert app.folha.valores[(6, 2)] == '=HYPERLINK("http://x")' and x.recusadas == ['=HYPERLINK("http://x")']


def test_formato_vale_tambem_se_o_excel_ler_o_codigo_em_portugues(excel):
    app, x = excel(codigos="portugues")
    x.escrever("A1", [["22/12/2026", "12,50", "09:30", "5%"]])
    assert [app.folha.mostrar((1, c)) for c in range(1, 5)] == ["22/12/2026", "R$ 12,50", "09:30", "5,00%"]


def test_escrever_nao_encolhe_a_coluna_nem_estica_demais(excel):
    app, x = excel(("um nome de cliente bem comprido",))
    app.folha.larguras[1] = 40
    x.escrever("A2", [["oi", "x" * 300]])
    assert app.folha.larguras[1] == 40 and app.folha.larguras[2] == excel_vivo.LARGURA_MAXIMA


def test_retrato_diz_o_que_ela_mudou(excel):
    from piko.assistente.mudancas import Folha, o_que_mudou

    app, x = excel(("Produto", "Custo", "Valor"), ("Água", 3.0, 10.0), ("Gás", 5.0, 20.0), ("Copo", 1.0, 4.0))
    antes = Folha(**x.retrato())
    assert antes.arquivo == "Vendas.xlsx" and antes.textos[1] == ("Água", "3", "10") and antes.ao_todo == 4
    app.folha.valores |= {(1, 4): "Dobro", (2, 4): "=C2*2", (3, 4): "=C3*2", (4, 4): "=C4*2"}
    agora = Folha(**x.retrato())
    assert agora.formulas[1][3] == agora.formulas[3][3] == "=RC[-1]*2" and agora.como_escritas[1][3] == "=C2*2"
    mudou = o_que_mudou(antes, agora)
    assert "Dobro" in mudou and "=C2*2" in mudou
    vazia = Folha(**excel()[1].retrato())
    assert vazia.ao_todo == 1 and o_que_mudou(vazia, vazia) == ""


def test_grafico_usa_a_faixa_toda_e_nao_cobre_o_outro(excel):
    app, x = excel(*VENDAS)
    assert x.grafico("A1:B4", "colunas", "Galões por mês") == "Gráfico 1"
    x.grafico("A1:B4", "pizza", "")
    um, dois = app.folha.graficos
    assert um.grafico.fonte == "$A$1:$B$4" and um.grafico.tipo == 51 and um.grafico.titulo.texto == "Galões por mês"
    assert dois.grafico.tipo == 5 and dois.grafico.titulo is None and dois.lugar[1] >= um.lugar[1] + 280
    with pytest.raises(ValueError):
        x.grafico("A1:B4", "radar", "")


def test_desenho_selecionado_e_excel_sem_planilha(excel, monkeypatch):
    import excel_com

    app, x = excel(*VENDAS)
    app.selecao = excel_com.Forma()
    with pytest.raises(ExcelIndisponivel, match="não são células"):
        x.ler("selecao")
    app.sem_planilha = True
    with pytest.raises(ExcelIndisponivel, match="Modo Protegido"):
        Excel(excel_com.ligar(monkeypatch, app))


def test_excel_ocupado_espera_e_depois_explica(excel, monkeypatch):
    import excel_com
    import pythoncom

    app, x = excel(*VENDAS)
    original, vezes = excel_com.Faixa.chamar_Select, []

    def rejeitar(codigo, quantas):
        def selecionar(faixa):
            vezes.append(1)
            if len(vezes) <= quantas:
                raise pythoncom.com_error(codigo, "", None, None)
            return original(faixa)

        vezes.clear()
        monkeypatch.setattr(excel_com.Faixa, "chamar_Select", selecionar)

    rejeitar(-2147418111, 2)
    assert x.selecionar("A1") == "A1" and len(vezes) == 3
    for codigo, texto in ((-2147418111, "ocupado"), (-2146827284, "recusou")):
        rejeitar(codigo, 99)
        with pytest.raises(ExcelIndisponivel, match=texto):
            x.selecionar("A1")


def test_sem_excel_no_computador_explica():
    """No Windows do GitHub não há Excel: passa pelos dois jeitos de achar e nenhum pode dar erro estranho."""
    with pytest.raises(ExcelIndisponivel):
        excel_vivo.conectar()
