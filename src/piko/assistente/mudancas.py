"""O que a pessoa mudou na planilha, dito em palavras: “apagou a coluna Custo; criou a coluna Total, com =B2*C2”.

Numa planilha não adianta guardar cliques. O arquivo do mês que vem tem outras linhas, e o que se repete é o que ela
quis fazer. Quem faz de novo é a IA, com as ferramentas do Excel, a partir desta frase.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from ..texto import normalizar

CELULAS = 8  # quantas dizer uma a uma
LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


@dataclass(frozen=True)
class Folha:
    """As células em uso de uma planilha aberta."""

    arquivo: str
    nome: str
    linha: int  # a primeira linha em uso
    coluna: int
    textos: tuple[tuple[str, ...], ...]  # o que se vê
    formulas: tuple[tuple[str, ...], ...] = ()  # na forma que não muda ao copiar para baixo: =RC[-2]*RC[-1]
    como_escritas: tuple[tuple[str, ...], ...] = ()  # =B2*C2
    ao_todo: int = 0  # linhas em uso. Da planilha enorme, só o começo é lido

    def mesma(self, outra: Folha) -> bool:
        return (self.nome, normalizar(self.arquivo.rsplit(".", 1)[0])) == (
            outra.nome,
            normalizar(outra.arquivo.rsplit(".", 1)[0]),
        )


def letra(coluna: int) -> str:
    """3 -> C, 28 -> AB."""
    nome = ""
    while coluna > 0:
        coluna, resto = divmod(coluna - 1, 26)
        nome = LETRAS[resto] + nome
    return nome


def _titulos(f: Folha) -> dict[int, str]:
    """Coluna da planilha -> o que está escrito no topo dela."""
    return {f.coluna + i: t.strip() for i, t in enumerate(f.textos[0]) if t.strip()} if f.textos else {}


def _formula(f: Folha, linha: int, coluna: int, de: tuple[tuple[str, ...], ...]) -> str:
    try:
        achada = de[linha - f.linha][coluna - f.coluna] if linha >= f.linha and coluna >= f.coluna else ""
    except IndexError:
        return ""
    return achada if achada.startswith("=") else ""


def _celulas(f: Folha) -> dict[tuple[int, int], str]:
    return {
        (f.linha + i, f.coluna + k): (_formula(f, f.linha + i, f.coluna + k, f.formulas) or texto).strip()
        for i, linha in enumerate(f.textos)
        for k, texto in enumerate(linha)
        if texto.strip() or _formula(f, f.linha + i, f.coluna + k, f.formulas)
    }


def o_que_mudou(antes: Folha, agora: Folha) -> str:
    """Vazio se nada mudou. Colunas primeiro, depois linhas, e só então as células soltas."""
    if antes.textos == agora.textos and antes.formulas == agora.formulas:
        return ""
    frases = _colunas(antes, agora)
    if not frases:
        frases = _linhas(antes, agora) or _soltas(antes, agora)
    return "; ".join(frases)


def _colunas(antes: Folha, agora: Folha) -> list[str]:
    """Pelos títulos. Só quando eles são o que identifica a coluna: todos diferentes, antes e depois."""
    a, b = _titulos(antes), _titulos(agora)
    if len(set(a.values())) != len(a) or len(set(b.values())) != len(b) or not (a and b) or a == b:
        return []
    sairam = [t for t in a.values() if t not in b.values()]
    entraram = [(c, t) for c, t in b.items() if t not in a.values()]
    if len(sairam) == len(entraram) == 1 and len(a) == len(b):
        de, (coluna, para) = sairam[0], entraram[0]
        if a.get(coluna) == de:
            return [f"trocou o título da coluna “{de}” para “{para}”"]
    frases = [f"apagou a{'s' * (len(sairam) > 1)} coluna{'s' * (len(sairam) > 1)} {_lista(sairam)}"] if sairam else []
    for coluna, titulo in entraram:
        conteudo = _na_coluna(agora, coluna)
        frases.append(f"criou a coluna “{titulo}” em {letra(coluna)}{f', com {conteudo}' if conteudo else ''}")
    ficaram = [t for t in a.values() if t in b.values()]
    if not frases and ficaram != [t for t in b.values() if t in a.values()]:
        frases.append(f"mudou a ordem das colunas para {_lista(list(b.values()))}")
    return frases


def _na_coluna(f: Folha, coluna: int) -> str:
    """O que há abaixo do título: a fórmula que se repete, ou alguns valores."""
    linhas = range(f.linha + 1, f.linha + len(f.textos))
    formulas = Counter(x for n in linhas if (x := _formula(f, n, coluna, f.formulas)))
    if formulas:
        mais = formulas.most_common(1)[0][0]
        n = next(n for n in linhas if _formula(f, n, coluna, f.formulas) == mais)
        ate = max(n for n in linhas if _formula(f, n, coluna, f.formulas) == mais)
        escrita = _formula(f, n, coluna, f.como_escritas) or mais
        return f"{escrita} na linha {n}" + (f", repetida até a linha {ate}" if ate > n else "")
    valores = [t for linha in f.textos[1:] if (t := linha[coluna - f.coluna].strip())]
    return f"valores como {_lista(list(dict.fromkeys(valores))[:3])}" if valores else ""


def _linhas(antes: Folha, agora: Folha) -> list[str]:
    if agora.ao_todo > len(agora.textos) and (diferenca := antes.ao_todo - agora.ao_todo):  # não foi lida inteira
        plural = "s" * (abs(diferenca) > 1)
        return [f"{'apagou' if diferenca > 0 else 'acrescentou'} {abs(diferenca)} linha{plural}"]
    a = Counter(linha for linha in antes.textos if any(t.strip() for t in linha))
    b = Counter(linha for linha in agora.textos if any(t.strip() for t in linha))
    if a == b and antes.textos != agora.textos:
        return [f"mudou a ordem das linhas{_em_que_ordem(agora)}"]
    if a and b and not b - a and (sairam := sum((a - b).values())):
        exemplo = "  ".join(next(iter(a - b)))[:80]
        return [f"apagou {sairam} linha{'s' * (sairam > 1)}, como “{exemplo}”"]
    return []


def _em_que_ordem(f: Folha) -> str:
    """“, pela coluna Valor, do maior para o menor”, se alguma coluna ficou em ordem."""
    for i, titulo in enumerate(f.textos[0]):
        valores = [_para_ordenar(linha[i]) for linha in f.textos[1:] if linha[i].strip()]
        if len(set(map(str, valores))) < 3 or len({type(v) for v in valores}) > 1:
            continue
        for ordem, dito in ((sorted(valores), "crescente"), (sorted(valores, reverse=True), "decrescente")):
            if valores == ordem:
                return f", pela coluna “{titulo.strip()}”, em ordem {dito}"
    return ""


def _para_ordenar(texto: str) -> float | str:
    limpo = texto.replace("R$", "").replace(".", "").replace(",", ".").replace("%", "").strip()
    try:
        return float(limpo)
    except ValueError:
        return normalizar(texto)


def _soltas(antes: Folha, agora: Folha) -> list[str]:
    a, b = _celulas(antes), _celulas(agora)
    mudaram = sorted(k for k in {*a, *b} if a.get(k, "") != b.get(k, ""))
    por_coluna = Counter(c for _, c in mudaram)
    titulos, frases = _titulos(agora), []
    for coluna, quantas in por_coluna.items():
        if quantas <= CELULAS:
            continue
        nome = f"{letra(coluna)}{f' (“{titulos[coluna]}”)' if coluna in titulos else ''}"
        cheias = [k for k in mudaram if k[1] == coluna and k in b]
        frases.append(
            f"preencheu a coluna {nome} com {_na_coluna(agora, coluna)}" if cheias else f"limpou a coluna {nome}"
        )
    soltas = [k for k in mudaram if por_coluna[k[1]] <= CELULAS]
    for linha, coluna in soltas[:CELULAS]:
        lugar, texto = f"{letra(coluna)}{linha}", b.get((linha, coluna), "")
        era = a.get((linha, coluna), "")
        if texto:
            texto = _formula(agora, linha, coluna, agora.como_escritas) or texto
            frases.append(f"{lugar} = {texto}{f' (era {era})' if era and not era.startswith('=') else ''}")
        else:
            frases.append(f"apagou {lugar}")
    if len(soltas) > CELULAS:
        frases.append(f"e mais {len(soltas) - CELULAS} células")
    return frases


def _lista(nomes: list[str]) -> str:
    ditos = [f"“{n}”" for n in nomes]
    return " e ".join((", ".join(ditos[:-1]), ditos[-1])) if len(ditos) > 1 else "".join(ditos)
