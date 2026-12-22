"""Mexe na planilha que está aberta no Excel, pela automação do próprio Excel (COM).

Não depende de clique, do idioma do Excel nem de a janela estar na frente.
"""

from __future__ import annotations

import datetime as dt
import re
import sys

from .relatorio import _celula

GRAFICOS = {"colunas": 51, "barras": 57, "linhas": 4, "pizza": 5}
MAX_CELULAS = 3000


class ExcelIndisponivel(Exception):
    pass


def conectar():
    if sys.platform != "win32":
        raise ExcelIndisponivel("a planilha aberta só é controlada no Windows")
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        raise ExcelIndisponivel("falta instalar: pip install pywin32") from None
    pythoncom.CoInitialize()
    try:
        return win32com.client.GetActiveObject("Excel.Application")
    except Exception:
        raise ExcelIndisponivel("não achei o Excel com uma planilha aberta") from None


class Excel:
    def __init__(self, app=None):
        self.app = app or conectar()
        if self.app.ActiveSheet is None:
            raise ExcelIndisponivel("o Excel está aberto, mas sem planilha")
        self.folha = self.app.ActiveSheet

    def _faixa(self, intervalo: str):
        limpo = intervalo.replace("$", "").strip().upper()
        if limpo in ("", "SELECAO", "SELEÇÃO"):
            return self.app.Selection
        if limpo == "TUDO":
            return self.folha.UsedRange
        if not re.fullmatch(r"[A-Z]{1,3}\d{1,7}(:[A-Z]{1,3}\d{1,7})?|[A-Z]{1,3}:[A-Z]{1,3}", limpo):
            raise ValueError(f"“{intervalo}” não é um intervalo como A1:C10")
        return self.folha.Range(limpo)

    def ler(self, intervalo: str) -> dict:
        faixa = self._faixa(intervalo)
        colunas = faixa.Columns.Count
        linhas = min(faixa.Rows.Count, max(1, MAX_CELULAS // max(1, colunas)))
        usada = self.folha.UsedRange
        cortada = linhas < faixa.Rows.Count
        valores = faixa.Resize(linhas, colunas).Value
        if not isinstance(valores, tuple):
            valores = ((valores,),)
        tabela = [["" if v is None else _texto(v) for v in linha] for linha in valores]
        while tabela and not any(tabela[-1]):
            tabela.pop()
        return {
            "pasta_de_trabalho": self.app.ActiveWorkbook.Name,
            "aba": self.folha.Name,
            "abas": [s.Name for s in self.app.ActiveWorkbook.Sheets],
            "intervalo": faixa.Address.replace("$", ""),
            "area_usada": usada.Address.replace("$", ""),
            "valores": tabela,
            "cortado": cortada,
        }

    def ocupadas(self, celula: str, linhas: int, colunas: int) -> int:
        """Quantas células com conteúdo seriam trocadas."""
        return int(self.app.WorksheetFunction.CountA(self._faixa(celula).Resize(linhas, colunas)))

    def escrever(self, celula: str, linhas: list[list[str]]) -> str:
        largura = max(len(x) for x in linhas)
        tabela = tuple(tuple(_para_excel(v) for v in [*linha, *[""] * (largura - len(linha))]) for linha in linhas)
        faixa = self._faixa(celula).Cells(1, 1).Resize(len(tabela), largura)
        faixa.Value = tabela
        faixa.Columns.AutoFit()
        return faixa.Address.replace("$", "")

    def selecionar(self, intervalo: str) -> str:
        faixa = self._faixa(intervalo)
        faixa.Select()
        return faixa.Address.replace("$", "")

    def grafico(self, intervalo: str, tipo: str, titulo: str) -> str:
        if tipo not in GRAFICOS:
            raise ValueError(f"o tipo é um destes: {', '.join(GRAFICOS)}")
        faixa = self._faixa(intervalo)
        # Ao lado dos dados, para não cobrir nada.
        moldura = self.folha.ChartObjects().Add(faixa.Left + faixa.Width + 20, faixa.Top, 460, 280)
        grafico = moldura.Chart
        grafico.SetSourceData(faixa)
        grafico.ChartType = GRAFICOS[tipo]
        if titulo:
            grafico.HasTitle = True
            grafico.ChartTitle.Text = titulo
        return moldura.Name


def _texto(valor) -> str:
    if isinstance(valor, dt.datetime):
        return f"{valor:%d/%m/%Y}" if (valor.hour, valor.minute) == (0, 0) else f"{valor:%d/%m/%Y %H:%M}"
    if isinstance(valor, float):
        return f"{valor:.10g}".replace(".", ",")
    return str(valor)


def _para_excel(valor: str):
    pronto = _celula(valor, converter=True)
    if isinstance(pronto, str):
        if m := re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", pronto):
            try:
                return dt.datetime(int(m[3]), int(m[2]), int(m[1]))
            except ValueError:
                return pronto
        # Só fórmula de conta simples passa. O resto que começa com = vira texto.
        if pronto and pronto[0] in "=+-@" and not re.fullmatch(r"=[A-Z0-9.$:;,()+\-*/% ]+", pronto):
            return "'" + pronto
    return pronto
