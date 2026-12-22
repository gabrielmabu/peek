"""O Excel aberto, com um Excel de mentira no lugar do COM."""

import datetime as dt

import pytest

from piqui.excel_vivo import Excel, ExcelIndisponivel, _para_excel


class Faixa:
    def __init__(self, folha, endereco):
        self.folha, self.endereco = folha, endereco
        self.Left, self.Top, self.Width = 10, 20, 200
        self.Value = folha.valores
        self.Address = endereco

    @property
    def Columns(self):
        return self

    @property
    def Rows(self):
        return self

    Count = 2

    def Resize(self, linhas, colunas):
        self.tamanho = (linhas, colunas)
        self.folha.ultima = self
        return self

    def Cells(self, *onde):
        self.folha.celulas.append(onde)
        return self

    def AutoFit(self): ...

    def Select(self):
        self.folha.selecionada = self.endereco


class Falso:
    Name = "Vendas.xlsx"
    valores = (("Mês", "Total"), (dt.datetime(2026, 12, 1), 12.5))

    def __init__(self):
        self.celulas = []
        self.ActiveSheet = self.ActiveWorkbook = self
        self.Sheets = [self]
        self.UsedRange = Faixa(self, "$A$1:$B$2")
        self.Selection = Faixa(self, "$B$2")

    def Range(self, endereco):
        return Faixa(self, endereco)


def test_le_escreve_e_seleciona():
    app = Falso()
    x = Excel(app)
    lido = x.ler("tudo")
    assert lido["valores"] == [["Mês", "Total"], ["01/12/2026", "12,5"]] and lido["area_usada"] == "A1:B2"
    x.escrever("B2", [["Água", "12,50"], ["=SUM(A1:A3)"]])
    assert app.ultima.Value == (("Água", 12.5), ("=SUM(A1:A3)", ""))
    x.selecionar("A1:C9")
    assert app.selecionada == "A1:C9"
    for ruim in ("A1;B2", "=HYPERLINK()", "Plan1!A1", "../x"):
        with pytest.raises(ValueError):
            x.ler(ruim)


def test_formula_perigosa_vira_texto():
    for ruim in ('=HYPERLINK("http://x")', "=cmd|' /C calc'!A0", '=WEBSERVICE("http://x")', "+1+cmd", "@SUM(A1)"):
        assert str(_para_excel(ruim)).startswith("'"), ruim
    assert _para_excel("=SUM(A1:A9)*2") == "=SUM(A1:A9)*2"
    assert _para_excel("22/12/2026") == dt.datetime(2026, 12, 22)


def test_sem_planilha_aberta():
    app = Falso()
    app.ActiveSheet = None
    with pytest.raises(ExcelIndisponivel):
        Excel(app)


def test_data_vai_como_serie_com_formato():
    app = Falso()
    Excel(app).escrever("A1", [["Entrega"], ["22/12/2026"]])
    assert app.ultima.Value == (("Entrega",), (46378,)) and app.ultima.NumberFormat == "dd/mm/yyyy"
    assert app.celulas[-1] == (2, 1)


class com_error(Exception):  # mesmo nome do erro do pywin32
    pass


def test_excel_ocupado_espera_e_depois_explica(monkeypatch):
    from piqui import excel_vivo

    monkeypatch.setattr(excel_vivo.time, "sleep", lambda _: None)
    app, vezes = Falso(), []

    def rejeitar(codigo, quantas):
        def faixa(endereco):
            vezes.append(1)
            if len(vezes) <= quantas:
                raise com_error(codigo)
            return Faixa(app, endereco)

        return faixa

    app.Range = rejeitar(-2147418111, 2)
    assert Excel(app).selecionar("A1") == "A1" and len(vezes) == 3
    for codigo, texto in ((-2147418111, "ocupado"), (-2146827284, "recusou")):
        app.Range = rejeitar(codigo, 99)
        with pytest.raises(ExcelIndisponivel, match=texto):
            Excel(app).selecionar("A1")
