"""Mexe na planilha que está aberta no Excel, pela automação do próprio Excel (COM).

Não depende de clique, do idioma do Excel nem de a janela estar na frente.

Cuidado com o pywin32: propriedade com parâmetro não funciona como no VBA. `faixa.Resize(3, 2)` devolve uma célula só.
Para um bloco, use `_bloco`. Os testes no Windows passam pelo código de verdade do pywin32.
"""

from __future__ import annotations

import datetime as dt
import functools
import itertools
import re
import sys
import time
from decimal import Decimal

from .formatos import numero
from .relatorio import _celula

GRAFICOS = {"colunas": 51, "barras": 57, "linhas": 4, "pizza": 5}
MAX_CELULAS = 3000
MAX_RETRATO = 20_000  # células, para comparar a planilha de antes com a de depois
MAX_COLUNAS = 100
LARGURA_MAXIMA = 60  # de coluna, para um texto longo não empurrar o resto para fora da tela

# O código do formato é em inglês em qualquer Excel. O segundo é a reserva, se algum ler na língua dele.
FORMATOS = {
    "data": ("dd/mm/yyyy", "dd/mm/aaaa"),
    "hora": ("hh:mm", "hh:mm"),
    "decimal": ("#,##0.00", "#.##0,00"),
    "dinheiro": ('"R$" #,##0.00', '"R$" #.##0,00'),
    "porcento": ("0.00%", "0,00%"),
}
ERROS = {
    -2146826281: "#DIV/0!",
    -2146826246: "#N/D",
    -2146826259: "#NOME?",
    -2146826288: "#NULO!",
    -2146826252: "#NÚM!",
    -2146826265: "#REF!",
    -2146826273: "#VALOR!",
}
OCUPADO = (-2147418111, -2147417846, -2146777998)  # chamada rejeitada, tente mais tarde, célula em edição

SEM_PLANILHA = (
    "não achei uma planilha aberta no Excel. Para uma nova, use criar_planilha. "
    "Se ela está em Modo Protegido, a pessoa precisa clicar em Habilitar Edição"
)
EXCEL_OCUPADO = "o Excel está ocupado. Saia da célula que está sendo editada e feche as janelas dele"


class ExcelIndisponivel(Exception):
    pass


# --- achar o Excel ---


def _pelo_registro():
    import pythoncom
    import pywintypes
    import win32com.client.dynamic

    aberto = pythoncom.GetActiveObject(pywintypes.IID("Excel.Application"))
    # Sempre pelo modo dinâmico: o outro depende de um cache que muda de computador para computador.
    return win32com.client.dynamic.Dispatch(aberto.QueryInterface(pythoncom.IID_IDispatch))


def _pela_janela():
    """O Excel só entra no registro depois de perder o foco uma vez. Pela janela, ele é achado sempre."""
    import pythoncom
    import win32com.client.dynamic
    import win32gui

    janelas = []
    win32gui.EnumWindows(lambda h, _: janelas.append(h), None)
    for topo in janelas:  # da frente para o fundo
        if win32gui.GetClassName(topo) != "XLMAIN":
            continue
        mesa = win32gui.FindWindowEx(topo, 0, "XLDESK", None)
        folha = win32gui.FindWindowEx(mesa, 0, "EXCEL7", None) if mesa else 0
        if folha:
            # WM_GETOBJECT com OBJID_NATIVEOM: a janela entrega o próprio objeto de automação.
            _, resposta = win32gui.SendMessageTimeout(folha, 0x003D, 0, -16, 2, 2000)
            objeto = pythoncom.ObjectFromLresult(resposta, pythoncom.IID_IDispatch, 0)
            return win32com.client.dynamic.Dispatch(objeto).Application
    return None


def conectar():
    if sys.platform != "win32":
        raise ExcelIndisponivel("a planilha aberta só é controlada no Windows")
    try:
        import pythoncom
        import win32com.client.dynamic  # noqa: F401
    except ImportError:
        raise ExcelIndisponivel("falta instalar: pip install pywin32") from None
    pythoncom.CoInitialize()
    ocupado = False
    for achar in (_pelo_registro, _pela_janela):
        try:
            app = achar()
            if app is not None and app.ActiveSheet is not None:
                return app
        except AttributeError:
            ocupado = True  # é assim que o pywin32 conta que o Excel não respondeu
        except Exception as erro:  # pywintypes.error e com_error não têm uma base própria
            ocupado = ocupado or (erro.args and erro.args[0] in OCUPADO)
    raise ExcelIndisponivel(EXCEL_OCUPADO if ocupado else SEM_PLANILHA)


def com_paciencia(metodo):
    """O Excel recusa tudo enquanto alguém edita uma célula ou há uma janela aberta nele."""

    @functools.wraps(metodo)
    def tentar(self, *args):
        for tentativa in range(4):
            try:
                return metodo(self, *args)
            except AttributeError as erro:
                motivo, causa = "o Excel não respondeu, ou o que está selecionado não são células", erro
            except Exception as erro:
                if type(erro).__name__ != "com_error":
                    raise
                if erro.args[0] not in OCUPADO:
                    raise ExcelIndisponivel(
                        "o Excel recusou. A planilha pode estar protegida ou o intervalo não existe"
                    ) from erro
                motivo, causa = EXCEL_OCUPADO, erro
            if tentativa == 3:
                raise ExcelIndisponivel(motivo) from causa
            time.sleep(0.6)

    return tentar


# --- usar o Excel ---


class Excel:
    def __init__(self, app=None):
        self.app = app or conectar()
        self.folha = self.app.ActiveSheet
        if self.folha is None:
            raise ExcelIndisponivel(SEM_PLANILHA)
        self.recusadas: list[str] = []  # fórmulas que viraram texto na última escrita

    def _faixa(self, intervalo: str):
        limpo = intervalo.replace("$", "").strip().upper()
        if limpo in ("", "SELECAO", "SELEÇÃO"):
            return self.app.Selection
        if limpo == "TUDO":
            return self.folha.UsedRange
        if not re.fullmatch(r"[A-Z]{1,3}\d{1,7}(:[A-Z]{1,3}\d{1,7})?|[A-Z]{1,3}:[A-Z]{1,3}", limpo):
            raise ValueError(f"“{intervalo}” não é um intervalo como A1:C10")
        return self.folha.Range(limpo)

    @staticmethod
    def _cantos(faixa) -> tuple[int, int, int, int]:
        linha, coluna = faixa.Row, faixa.Column
        return linha, coluna, linha + faixa.Rows.Count - 1, coluna + faixa.Columns.Count - 1

    def _bloco(self, l1: int, c1: int, l2: int, c2: int):
        celulas = self.folha.Cells
        return self.folha.Range(celulas(l1, c1), celulas(l2, c2))

    def _a_partir_de(self, celula: str, linhas: int, colunas: int):
        linha, coluna, *_ = self._cantos(self._faixa(celula))
        return self._bloco(linha, coluna, linha + linhas - 1, coluna + colunas - 1)

    @com_paciencia
    def ler(self, intervalo: str) -> dict:
        faixa, usada = self._faixa(intervalo), self.folha.UsedRange
        l1, c1, l2, c2 = self._cantos(faixa)
        *_, ultima_linha, ultima_coluna = self._cantos(usada)
        l2, c2 = min(l2, ultima_linha), min(c2, ultima_coluna)  # coluna inteira tem um milhão de linhas vazias
        tabela, cortado = [], False
        if l1 <= l2 and c1 <= c2:
            colunas = min(c2 - c1 + 1, MAX_COLUNAS)
            linhas = min(l2 - l1 + 1, MAX_CELULAS // colunas)
            cortado = (linhas, colunas) != (l2 - l1 + 1, c2 - c1 + 1)
            faixa = self._bloco(l1, c1, l1 + linhas - 1, c1 + colunas - 1)
            tabela = [[_texto(v) for v in linha] for linha in _tabela(faixa.Value)]
        while tabela and not any(tabela[-1]):
            tabela.pop()
        abas = self.app.ActiveWorkbook.Sheets
        return {
            "pasta_de_trabalho": self.app.ActiveWorkbook.Name,
            "aba": self.folha.Name,
            "abas": [abas(i).Name for i in range(1, min(abas.Count, 40) + 1)],
            "intervalo": _endereco(faixa),
            "area_usada": _endereco(usada),
            "valores": tabela,
            "cortado": cortado,
        }

    def retrato(self) -> dict:
        """As células em uso, para comparar depois. Sem insistir: com o Excel ocupado, quem chama tenta mais tarde."""
        usada = self.folha.UsedRange
        l1, c1, l2, c2 = self._cantos(usada)
        colunas = min(c2 - c1 + 1, MAX_COLUNAS)
        linhas = min(l2 - l1 + 1, MAX_RETRATO // colunas)
        faixa = self._bloco(l1, c1, l1 + linhas - 1, c1 + colunas - 1)
        ler = lambda valor: tuple(tuple(_texto(v) for v in linha) for linha in _tabela(valor))  # noqa: E731
        return {
            "arquivo": self.app.ActiveWorkbook.Name,
            "nome": self.folha.Name,
            "linha": l1,
            "coluna": c1,
            "textos": ler(faixa.Value),
            "formulas": ler(faixa.FormulaR1C1),
            "como_escritas": ler(faixa.Formula),
            "ao_todo": l2 - l1 + 1,
        }

    @com_paciencia
    def ocupadas(self, celula: str, linhas: int, colunas: int) -> int:
        """Quantas células com conteúdo seriam trocadas."""
        valores = _tabela(self._a_partir_de(celula, linhas, colunas).Value)
        return sum(v is not None for linha in valores for v in linha)

    @com_paciencia
    def escrever(self, celula: str, linhas: list[list[str]]) -> str:
        largura = max(len(x) for x in linhas)
        tabela = [[_para_excel(v) for v in [*linha, *[""] * (largura - len(linha))]] for linha in linhas]
        self.recusadas = [str(v) for linha in linhas for v in linha if str(v).startswith("=") and not _formula(str(v))]
        faixa = self._a_partir_de(celula, len(tabela), largura)
        celulas = faixa.Cells
        antes = [celulas(1, j).ColumnWidth for j in range(1, largura + 1)]
        valores = tuple(tuple(v for v, _ in linha) for linha in tabela)
        faixa.Value = valores if len(tabela) * largura > 1 else valores[0][0]
        trechos = self._trechos(faixa, tabela)
        for tipo, _, bloco, _ in trechos:
            bloco.NumberFormat = FORMATOS[tipo][0]
        self._alargar(faixa, antes)
        conferidos = {}
        for tipo, valor, bloco, primeira in trechos:
            if tipo not in conferidos:
                aparece = str(primeira.Text)
                conferidos[tipo] = "#" in aparece or re.sub(r"\D", "", aparece) == _digitos(valor, tipo)
            if not conferidos[tipo]:
                bloco.NumberFormat = FORMATOS[tipo][1]
        if not all(conferidos.values()):
            self._alargar(faixa, antes)
        return _endereco(faixa)

    def _trechos(self, faixa, tabela: list) -> list[tuple]:
        """(formato, primeiro valor, bloco, primeira célula) de cada pedaço de coluna com o mesmo formato."""
        linha, coluna, *_ = self._cantos(faixa)
        trechos = []
        for j in range(len(tabela[0])):
            for tipo, grupo in itertools.groupby(range(len(tabela)), key=lambda i, j=j: tabela[i][j][1]):
                i, *resto = grupo
                if tipo:
                    bloco = self._bloco(linha + i, coluna + j, linha + (resto or [i])[-1], coluna + j)
                    trechos.append((tipo, tabela[i][j][0], bloco, self.folha.Cells(linha + i, coluna + j)))
        return trechos

    @staticmethod
    def _alargar(faixa, antes: list[float]) -> None:
        """Ajusta a largura ao que foi escrito. Nunca encolhe: esconderia o que já estava na coluna."""
        faixa.Columns.AutoFit()
        celulas = faixa.Cells
        for j, largura in enumerate(antes, 1):
            agora = celulas(1, j).ColumnWidth
            certa = max(largura, min(agora, LARGURA_MAXIMA))
            if certa != agora:
                celulas(1, j).ColumnWidth = certa

    @com_paciencia
    def selecionar(self, intervalo: str) -> str:
        faixa = self._faixa(intervalo)
        faixa.Select()
        return _endereco(faixa)

    @com_paciencia
    def grafico(self, intervalo: str, tipo: str, titulo: str) -> str:
        if tipo not in GRAFICOS:
            raise ValueError(f"o tipo é um destes: {', '.join(GRAFICOS)}")
        faixa, molduras = self._faixa(intervalo), self.folha.ChartObjects()
        # Ao lado dos dados, e abaixo dos outros gráficos, para não cobrir nada.
        topo = faixa.Top + 300 * molduras.Count
        moldura = molduras.Add(faixa.Left + faixa.Width + 20, topo, 460, 280)
        grafico = moldura.Chart
        grafico.SetSourceData(faixa)
        grafico.ChartType = GRAFICOS[tipo]
        if titulo:
            grafico.HasTitle = True
            grafico.ChartTitle.Text = titulo
        return moldura.Name


# --- valores ---


def _tabela(valor) -> tuple:
    """Uma célula sozinha vem sem as linhas em volta."""
    return valor if isinstance(valor, tuple) else ((valor,),)


def _endereco(faixa) -> str:
    return faixa.Address.replace("$", "")


def _texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "VERDADEIRO" if valor else "FALSO"
    if isinstance(valor, dt.datetime):
        return f"{valor:%d/%m/%Y}" if (valor.hour, valor.minute) == (0, 0) else f"{valor:%d/%m/%Y %H:%M}"
    if isinstance(valor, int):
        return ERROS.get(valor, str(valor))
    if isinstance(valor, float | Decimal):
        valor = float(valor)
        return str(int(valor)) if valor.is_integer() and abs(valor) < 1e15 else f"{valor:.15g}".replace(".", ",")
    return str(valor)


_NUMERO = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?"
_MES = (
    r"(?:jan(?:eiro|uary)?|fev(?:ereiro)?|feb(?:ruary)?|mar(?:ço|ch)?|abr(?:il)?|apr(?:il)?|maio?|may|jun(?:ho|e)?|"
    r"jul(?:ho|y)?|ago(?:sto)?|aug(?:ust)?|set(?:embro)?|sep(?:tember)?|out(?:ubro)?|oct(?:ober)?|nov(?:embro|ember)?|"
    r"dez(?:embro)?|dec(?:ember)?)\.?"
)


def _para_excel(texto) -> tuple[object, str]:
    """(valor, formato).

    O Excel relê todo texto que chega, como se alguém tivesse digitado em inglês: 0012 viraria 12, e 1/2 viraria data.
    Por isso número, data e hora já vão prontos, e o que é código vai com o apóstrofo, que não aparece na célula.
    """
    limpo = str(texto).strip()
    if not limpo:
        return "", ""
    if formula := _formula(limpo):
        return formula, ""
    if m := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", limpo):
        try:
            return (dt.date(int(m[3]), int(m[2]), int(m[1])) - dt.date(1899, 12, 30)).days, "data"
        except ValueError:
            return f"'{limpo}", ""
    if m := re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", limpo):
        return (int(m[1]) * 60 + int(m[2])) / 1440, "hora"
    if m := re.fullmatch(rf"(-?)\s*R\$\s*(-?)({_NUMERO})", limpo):
        return float(numero(m[3])) * (-1 if m[1] or m[2] else 1), "dinheiro"
    if m := re.fullmatch(rf"(-?)({_NUMERO})\s*%", limpo):
        return float(numero(m[2])) / (-100 if m[1] else 100), "porcento"
    pronto = _celula(limpo, converter=True)
    if not isinstance(pronto, str):
        return pronto, "decimal" if re.search(r",\d\d$", limpo) else ""
    return f"'{limpo}" if _mudaria(limpo) else limpo, ""


def _mudaria(texto: str) -> bool:
    """O Excel trocaria este texto por número, data ou fórmula?"""
    return bool(
        texto[0] in "=+-@'"
        or re.fullmatch(r"[\d\s.,/:%()$€£e+-]*\d[\d\s.,/:%()$€£e+-]*", texto, re.IGNORECASE)
        or re.fullmatch(rf"(\d{{1,2}}[\s/-]*)?{_MES}[\s/-]*\d{{1,4}}|\d{{1,2}}[\s/-]*{_MES}", texto, re.IGNORECASE)
        or texto.upper() in ("TRUE", "FALSE", "VERDADEIRO", "FALSO")
    )


def _digitos(valor: float, tipo: str) -> str:
    """Os algarismos que devem aparecer na célula, para conferir se o Excel entendeu o formato."""
    if tipo == "data":
        return f"{dt.date(1899, 12, 30) + dt.timedelta(days=valor):%d%m%Y}"
    if tipo == "hora":
        minutos = round(valor * 1440)
        return f"{minutos // 60:02}{minutos % 60:02}"
    return re.sub(r"\D", "", f"{valor * (100 if tipo == 'porcento' else 1):.2f}")


# Só função que faz conta com o que está na planilha. As que abrem endereço, arquivo ou programa ficam de fora.
FUNCOES = set(
    "ABS AND AVERAGE AVERAGEIF AVERAGEIFS CEILING CHOOSE COLUMN COLUMNS CONCAT CONCATENATE COUNT COUNTA COUNTBLANK "
    "COUNTIF COUNTIFS DATE DAY DAYS EDATE EOMONTH EXACT FIND FLOOR HLOOKUP HOUR IF IFERROR IFNA IFS INDEX INT ISBLANK "
    "ISERROR ISNUMBER ISTEXT LARGE LEFT LEN LOWER MATCH MAX MAXIFS MEDIAN MID MIN MINIFS MINUTE MOD MONTH MROUND "
    "NETWORKDAYS NOT NOW OR PMT POWER PRODUCT PROPER RANK REPLACE RIGHT ROUND ROUNDDOWN ROUNDUP ROW ROWS SEARCH SMALL "
    "STDEV SUBSTITUTE SUBTOTAL SUM SUMIF SUMIFS SUMPRODUCT TEXT TIME TODAY TRIM TRUNC UPPER VALUE VAR VLOOKUP WEEKDAY "
    "WEEKNUM WORKDAY XLOOKUP YEAR".split()
)
EM_PORTUGUES = {
    "AGORA": "NOW", "ANO": "YEAR", "ARRED": "ROUND", "CONT.NÚM": "COUNT", "CONT.SE": "COUNTIF", "CONT.SES": "COUNTIFS",
    "CONT.VALORES": "COUNTA", "CORRESP": "MATCH", "DIA": "DAY", "E": "AND", "HOJE": "TODAY", "ÍNDICE": "INDEX",
    "MÁXIMO": "MAX", "MÉDIA": "AVERAGE", "MÉDIASE": "AVERAGEIF", "MÊS": "MONTH", "MÍNIMO": "MIN", "OU": "OR",
    "PROCV": "VLOOKUP", "PROCX": "XLOOKUP", "SE": "IF", "SEERRO": "IFERROR", "SOMA": "SUM", "SOMASE": "SUMIF",
    "SOMASES": "SUMIFS", "SUBTOTAL": "SUBTOTAL",
}  # fmt: skip


def _formula(texto: str) -> str:
    """A fórmula em inglês, se só tiver conta e função conhecida. Vazio quando não dá para confiar nela."""
    if not re.match(r"=\s*\S", texto):
        return ""
    recusada = False

    def funcao(m: re.Match) -> str:
        nonlocal recusada
        nome = EM_PORTUGUES.get(m[1].upper(), m[1].upper())
        recusada = recusada or nome not in FUNCOES
        return f"{nome}("

    partes = re.split(r'("(?:[^"]|"")*")', texto)  # os pedaços ímpares são os textos entre aspas
    for i in range(0, len(partes), 2):
        if re.search(r"[^\w\s.$:;,()+\-*/%<>=&!'^]", partes[i]):
            return ""
        partes[i] = re.sub(r"([^\W\d][\w.]*)\s*\(", funcao, partes[i]).replace(";", ",")
    return "" if recusada else "".join(partes)
