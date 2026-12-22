"""Lançamento em lote: a IA liga as colunas uma vez, o código lança todas as linhas."""

from __future__ import annotations

import csv
import io
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .cerebro import Item, conferir_valor
from .diario import DUVIDOSOS, Diario, impressoes
from .executor import NaoDeu, abrir, ler_janela, preencher, pronta, salvar, seguir
from .formatos import ValorInvalido
from .mao import ErroMao, Mao
from .perfil import Perfil
from .tela import Campo, Tela
from .texto import normalizar


class PlanilhaInvalida(Exception):
    pass


@dataclass
class Planilha:
    colunas: list[str]
    linhas: list[dict]
    numeros: list[int]  # número da linha no arquivo, como o Excel mostra


def ler_planilha(caminho: str, aba: str = "") -> Planilha:
    arquivo = Path(caminho)
    if not arquivo.exists():
        raise PlanilhaInvalida(f"não achei o arquivo {caminho}")
    if arquivo.suffix.lower() in (".xlsx", ".xlsm"):
        tabela = _ler_excel(arquivo, aba)
    elif arquivo.suffix.lower() == ".csv":
        tabela = _ler_csv(arquivo)
    else:
        raise PlanilhaInvalida("uso arquivos .xlsx ou .csv")

    com_dados = [(n, linha) for n, linha in enumerate(tabela, 1) if any(_cheia(v) for v in linha)]
    if len(com_dados) < 2:
        raise PlanilhaInvalida("a planilha precisa de uma linha de títulos e ao menos uma de dados")
    titulos = [str(t).strip() if t is not None else "" for t in com_dados[0][1]]
    nomes = [t for t in titulos if t]
    repetidos = {t for t in nomes if [normalizar(n) for n in nomes].count(normalizar(t)) > 1}
    if repetidos:
        raise PlanilhaInvalida(f"há colunas com o mesmo título: {', '.join(sorted(repetidos))}")
    linhas, numeros = [], []
    for numero, valores in com_dados[1:]:
        soltos = [v for t, v in zip(titulos, valores, strict=False) if not t and _cheia(v)]
        if soltos or any(_cheia(v) for v in valores[len(titulos) :]):
            raise PlanilhaInvalida(f"a linha {numero} tem valor numa coluna sem título")
        linhas.append({t: v for t, v in zip(titulos, valores, strict=False) if t})
        numeros.append(numero)
    return Planilha(nomes, linhas, numeros)


def _cheia(valor) -> bool:
    return valor is not None and str(valor).strip() != ""


def _ler_csv(arquivo: Path) -> list[list]:
    bruto = arquivo.read_bytes()
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252")  # como o Excel em português salva CSV
    primeira = texto.lstrip().splitlines()[0] if texto.strip() else ""
    separador = max(";\t,", key=primeira.count)
    return [list(linha) for linha in csv.reader(io.StringIO(texto), delimiter=separador)]


def _ler_excel(arquivo: Path, aba: str) -> list[list]:
    try:
        import openpyxl
    except ImportError:
        raise PlanilhaInvalida('falta instalar: pip install "peek-assistente[planilha]"') from None
    valores = openpyxl.load_workbook(arquivo, data_only=True)
    if aba and aba not in valores.sheetnames:
        raise PlanilhaInvalida(f"não há aba “{aba}”. As abas são: {', '.join(valores.sheetnames)}")
    folha = valores[aba] if aba else valores.worksheets[0]
    formulas = openpyxl.load_workbook(arquivo)[folha.title]
    tabela = []
    for linha, original in zip(folha.iter_rows(), formulas.iter_rows(), strict=True):
        for celula, com_formula in zip(linha, original, strict=True):
            if celula.value is None and com_formula.data_type == "f":
                raise PlanilhaInvalida(
                    f"a célula {celula.coordinate} tem fórmula sem resultado. Abra e salve no Excel"
                )
            if celula.data_type == "e":
                raise PlanilhaInvalida(f"a célula {celula.coordinate} está com erro: {celula.value}")
        tabela.append([c.value for c in linha])
    return tabela


def itens_da_linha(linha: dict, ligacoes: dict[str, Campo], perfil: Perfil) -> tuple[list[Item], list[str]]:
    itens, problemas = [], []
    for coluna, campo in ligacoes.items():
        try:
            valor, tipo = conferir_valor(campo, linha.get(coluna), perfil)
        except ValorInvalido as erro:
            problemas.append(f"{coluna}: {erro}")
            continue
        if campo.tipo == "lista" and not valor:
            problemas.append(f"{coluna}: está vazia, e a lista “{campo.rotulo}” precisa de uma opção")
            continue
        # Célula vazia também conta: limpa o que sobrou da linha anterior.
        itens.append(Item(campo, valor, tipo))
    return itens, problemas


@dataclass
class Resumo:
    salvas: int = 0
    puladas: int = 0
    com_problema: int = 0
    linhas: list[tuple[int, str, str]] = field(default_factory=list)
    parou: str = ""

    def anotar(self, numero: int, estado: str, detalhe: str = "") -> None:
        self.linhas.append((numero, estado, detalhe))
        if estado == "salvo":
            self.salvas += 1
        elif estado == "pulada":
            self.puladas += 1
        else:
            self.com_problema += 1


def _sim(resposta: str) -> bool:
    return normalizar(resposta) in ("s", "sim")


def lancar(
    mao: Mao,
    perfil: Perfil,
    planilha: Planilha,
    ligacoes: dict[str, Campo],
    tela: Tela,
    diario: Diario,
    nome_do_arquivo: str,
    perguntar: Callable[[str], str],
    mostrar: Callable[[str], None],
    continuar: bool = False,
    de_novo: bool = False,
) -> Resumo:
    """Lança linha por linha. Na dúvida, para: linha a menos se resolve, pedido em dobro não."""
    if not perfil.botao_salvar or not perfil.sucesso:
        raise NaoDeu("para lançar planilha, o perfil precisa de [salvar] botao e sucesso")
    resumo = Resumo()
    chaves = impressoes([{**linha, "__perfil": perfil.nome} for linha in planilha.linhas])
    sozinho = False
    pendentes = len(planilha.linhas)

    for numero, linha, chave in zip(planilha.numeros, planilha.linhas, chaves, strict=True):
        pendentes -= 1
        estado = diario.estado(chave)
        if estado == "salvo" and not de_novo:
            resumo.anotar(numero, "pulada", f"já lançada em {diario.quando(chave)}")
            continue
        if estado in DUVIDOSOS:
            mostrar(f"Linha {numero}: comecei a salvar em {diario.quando(chave)} e não tive confirmação.")
            resposta = normalizar(perguntar("Confira no sistema. Ela já está lá? [s/n, Enter pula] "))
            if resposta in ("s", "sim"):
                diario.anotar(chave, numero, nome_do_arquivo, "salvo", "confirmado por quem usa")
                resumo.anotar(numero, "pulada", "já estava no sistema")
                continue
            if resposta not in ("n", "nao"):
                resumo.anotar(numero, "pulada", "em dúvida, confira no sistema")
                continue

        itens, problemas = itens_da_linha(linha, ligacoes, perfil)
        if problemas:
            resumo.anotar(numero, "invalida", "; ".join(problemas))
            mostrar(f"Linha {numero}: não lancei. {'; '.join(problemas)}")
            continue

        try:
            seguir(mao, perfil.antes_de_cada, perfil, perguntar)
            janela = abrir(mao, perfil, perguntar)
            atual = pronta(ler_janela(mao, janela, perfil))
            if atual.assinatura != tela.assinatura:
                raise NaoDeu("a tela não é mais a mesma do começo")
            por_id = {c.id: c for c in atual.campos}
            itens = [Item(por_id[i.campo.id], i.valor, i.tipo) for i in itens]
            depois, resultados = preencher(mao, atual, itens, perfil)
        except (NaoDeu, ErroMao) as erro:
            resumo.anotar(numero, "erro", str(erro))
            resumo.parou = f"linha {numero}: {erro}"
            break
        ruins = [f"{r.rotulo}: {r.motivo}" for r in resultados if not r.ok]
        if ruins:
            resumo.anotar(numero, "nao_conferiu", "; ".join(ruins))
            mostrar(f"Linha {numero}: preenchi mas não salvei. {'; '.join(ruins)}")
            if continuar:
                continue
            resumo.parou = f"linha {numero}: um campo não ficou como na planilha"
            break

        if not sozinho or perfil.salvar_perigoso:
            mostrar(f"Linha {numero}, na tela: " + "; ".join(f"{r.rotulo} = {r.lido}" for r in resultados))
            if not _sim(perguntar(f"Clicar em “{perfil.botao_salvar}”? [s/N] ")):
                resumo.anotar(numero, "pulada", "você não autorizou")
                resumo.parou = f"linha {numero}: você não autorizou salvar"
                break

        diario.anotar(chave, numero, nome_do_arquivo, "iniciado")
        try:
            estado, detalhe = salvar(mao, depois, itens, perfil)
        except NaoDeu as erro:  # nada foi clicado
            estado, detalhe = "recusado", str(erro)
        diario.anotar(chave, numero, nome_do_arquivo, estado, detalhe)
        resumo.anotar(numero, estado, detalhe)
        if estado == "salvo":
            mostrar(f"Linha {numero}: salva. {detalhe}")
            if not sozinho and pendentes and not perfil.salvar_perigoso:
                sozinho = _sim(perguntar(f"Lançar as outras {pendentes} sem perguntar? [s/N] "))
            continue
        mostrar(f"Linha {numero}: {estado}. {detalhe}")
        if estado == "recusado" and continuar:
            continue
        resumo.parou = f"linha {numero}: {estado}. {detalhe}"
        break
    return resumo


def gravar_relatorio(resumo: Resumo, caminho: Path) -> Path:
    with open(caminho, "w", encoding="utf-8-sig", newline="") as f:
        saida = csv.writer(f, delimiter=";")
        saida.writerow(["Linha", "Situação", "Detalhe"])
        saida.writerows(resumo.linhas)
    return caminho
