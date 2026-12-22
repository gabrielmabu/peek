"""Cria planilhas do Excel sem abrir o Excel. As contas são feitas aqui, nunca pela IA."""

from __future__ import annotations

import datetime as dt
import os
import re
import sys
from decimal import Decimal
from pathlib import Path

from .arquivos import tem_programa
from .formatos import ValorInvalido, numero
from .planilha import Planilha, PlanilhaInvalida, _cheia
from .texto import normalizar

OPERACOES = ("soma", "media", "contagem", "minimo", "maximo")
MAX_LINHAS = 100_000


def coluna(planilha: Planilha, nome: str) -> str:
    achadas = [c for c in planilha.colunas if normalizar(c) == normalizar(nome)]
    if len(achadas) != 1:
        raise PlanilhaInvalida(f"não há a coluna “{nome}”. Existem: {', '.join(planilha.colunas)}")
    return achadas[0]


def resumir(
    planilha: Planilha, agrupar_por: list[str], calculos: list[dict], maiores_primeiro: bool = True
) -> tuple[list[str], list[list], list[str]]:
    """Agrupa e calcula. Devolve (títulos, linhas, avisos sobre o que ficou de fora da conta)."""
    grupos = [coluna(planilha, g) for g in agrupar_por]
    contas = []
    for c in calculos:
        if c["operacao"] not in OPERACOES:
            raise PlanilhaInvalida(f"não sei calcular “{c['operacao']}”. Use: {', '.join(OPERACOES)}")
        contas.append((coluna(planilha, c["coluna"]), c["operacao"]))
    if not contas:
        raise PlanilhaInvalida("diga ao menos um cálculo")

    juntos: dict[tuple, list[list]] = {}
    ruins: dict[str, list[int]] = {}
    for posicao, linha in zip(planilha.numeros, planilha.linhas, strict=True):
        chave = tuple(linha.get(g) if _cheia(linha.get(g)) else "(vazio)" for g in grupos)
        listas = juntos.setdefault(chave, [[] for _ in contas])
        for lista, (nome, operacao) in zip(listas, contas, strict=True):
            valor = linha.get(nome)
            if not _cheia(valor):
                continue
            if operacao == "contagem":
                lista.append(1)
                continue
            try:
                lista.append(numero(valor))
            except ValorInvalido:
                ruins.setdefault(nome, []).append(posicao)

    def calcular(lista: list, operacao: str):
        if operacao == "contagem":
            return len(lista)
        if operacao == "soma":
            return sum(lista, Decimal(0))
        if not lista:
            return None
        return {
            "media": lambda: sum(lista) / len(lista),
            "minimo": lambda: min(lista),
            "maximo": lambda: max(lista),
        }[operacao]()

    linhas = [
        [*chave, *(calcular(lista, op) for lista, (_, op) in zip(listas, contas, strict=True))]
        for chave, listas in juntos.items()
    ]
    n = len(grupos)
    linhas.sort(key=lambda x: (x[n] is not None, x[n] or 0), reverse=maiores_primeiro)
    nomes = {
        "soma": "Total de",
        "media": "Média de",
        "contagem": "Quantidade de",
        "minimo": "Menor",
        "maximo": "Maior",
    }
    titulos = [*grupos, *(f"{nomes[op]} {c}" for c, op in contas)]
    avisos = [
        f"{len(p)} linha(s) com {c} que não é número ficaram fora da conta: {', '.join(map(str, p[:8]))}"
        for c, p in ruins.items()
    ]
    return titulos, linhas, avisos


def pasta_de_relatorios() -> Path:
    if escolhida := os.environ.get("PIQUI_RELATORIOS"):
        pasta = Path(escolhida)
    else:
        casa = Path.home()
        nuvem = os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive")
        candidatas = [Path(nuvem) / n for n in ("Documentos", "Documents")] if nuvem else []
        candidatas += [casa / "Documents", casa / "Documentos"]
        pasta = next((c for c in candidatas if c.is_dir()), casa) / "Piqui"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _celula(valor, converter: bool):
    if isinstance(valor, Decimal):
        return float(valor)
    if valor is None or isinstance(valor, bool | int | float | dt.date):
        return valor
    texto = str(valor)[:32000]
    # 007 é código, e dez algarismos ou mais sem vírgula costumam ser telefone, CPF ou CNPJ.
    if converter and re.fullmatch(r"-?\d{1,9}|-?\d{1,15}[.,]\d+|-?\d{1,3}(\.\d{3})+(,\d+)?", texto):
        if not re.match(r"-?0\d", texto):
            return float(numero(texto))
    return texto


def criar(
    titulo: str,
    colunas: list[str],
    linhas: list[list],
    total: bool = False,
    converter: bool = False,
    grafico: str = "nenhum",
) -> Path:
    """Escreve um .xlsx novo, formatado. Nunca grava por cima de outro."""
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        raise PlanilhaInvalida('falta instalar: pip install "piqui-assistente[planilha]"') from None
    if not colunas or not linhas:
        raise PlanilhaInvalida("a planilha precisa de títulos e de ao menos uma linha")
    if len(linhas) > MAX_LINHAS or any(len(x) != len(colunas) for x in linhas):
        raise PlanilhaInvalida("cada linha precisa ter um valor para cada coluna")

    livro = openpyxl.Workbook()
    folha = livro.active
    folha.title = re.sub(r"[\[\]:*?/\\]", " ", titulo).strip()[:31] or "Relatório"
    prontas = [[_celula(v, converter) for v in linha] for linha in linhas]
    for y, linha in enumerate([colunas, *prontas], 1):
        for x, valor in enumerate(linha, 1):
            c = folha.cell(y, x)
            c.value = valor
            if isinstance(valor, str):
                c.data_type = "s"  # texto que começa com = não vira fórmula
            elif isinstance(valor, dt.date):
                c.number_format = "dd/mm/yyyy"
            elif isinstance(valor, float):
                c.number_format = "#,##0.00"
            elif isinstance(valor, int):
                c.number_format = "#,##0"
    for c in folha[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="17132B")
    ultima = len(prontas) + 1
    folha.freeze_panes = "A2"
    folha.auto_filter.ref = f"A1:{get_column_letter(len(colunas))}{ultima}"
    for x, nome in enumerate(colunas, 1):
        letra = get_column_letter(x)
        valores = [linha[x - 1] for linha in prontas]
        tamanho = max(len(str(nome)) + 3, *(len(str(v)) + 3 for v in valores[:300] if v is not None), 8)
        folha.column_dimensions[letra].width = min(tamanho, 50)
        somavel = normalizar(nome).startswith(("total", "quantidade", "valor", "qtd"))
        if total and x > 1 and somavel and all(isinstance(v, int | float) for v in valores):
            c = folha.cell(ultima + 1, x, f"=SUM({letra}2:{letra}{ultima})")
            c.font, c.number_format = Font(bold=True), folha.cell(2, x).number_format
            folha.cell(ultima + 1, 1, "Total").font = Font(bold=True)

    if grafico != "nenhum":
        _desenhar_grafico(folha, titulo, colunas, prontas, grafico)

    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", titulo).strip(" .")[:80] or "Relatório"
    destino, vez = pasta_de_relatorios() / f"{base}.xlsx", 2
    while destino.exists():
        destino = destino.with_name(f"{base} ({vez}).xlsx")
        vez += 1
    livro.save(destino)
    return destino


def _desenhar_grafico(folha, titulo: str, colunas: list[str], linhas: list[list], tipo: str) -> None:
    from openpyxl.chart import BarChart, LineChart, PieChart, Reference
    from openpyxl.utils import get_column_letter

    def so_numeros(x: int) -> bool:
        valores = [v[x] for v in linhas if v[x] is not None]
        return bool(valores) and all(isinstance(v, int | float) and not isinstance(v, bool) for v in valores)

    numericas = [x for x in range(1, len(colunas)) if so_numeros(x)]
    if not numericas:
        raise PlanilhaInvalida("para o gráfico, a primeira coluna é o nome e precisa haver uma coluna só de números")
    desenho = {"colunas": BarChart, "barras": BarChart, "linhas": LineChart, "pizza": PieChart}[tipo]()
    if tipo in ("colunas", "barras"):
        desenho.type = "col" if tipo == "colunas" else "bar"
    ultima = min(len(linhas), 8 if tipo == "pizza" else 40) + 1
    # Quantidade e valor em reais no mesmo eixo esconderiam um dos dois: fica a primeira.
    escolhida = numericas[0] + 1
    desenho.add_data(Reference(folha, min_col=escolhida, min_row=1, max_row=ultima), titles_from_data=True)
    desenho.set_categories(Reference(folha, min_col=1, min_row=2, max_row=ultima))
    desenho.title, desenho.width, desenho.height = titulo, 20, 11
    if tipo != "pizza":
        desenho.legend = None
        desenho.x_axis.delete = desenho.y_axis.delete = False
    folha.add_chart(desenho, f"{get_column_letter(len(colunas) + 2)}2")


def abrir_arquivo(caminho: Path) -> bool:
    if sys.platform != "win32" or not tem_programa(caminho.suffix):
        return False
    try:
        os.startfile(caminho)
        return True
    except OSError:
        return False
