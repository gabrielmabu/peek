"""Comparação de textos do jeito que uma pessoa compara: sem ligar para acento e maiúscula."""

import re
import unicodedata


def normalizar(texto: str) -> str:
    """'  Valor Unitário (R$): ' vira 'valor unitario r$'."""
    texto = texto or ""
    if not texto.isascii():
        texto = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w$%/]+", " ", texto.casefold()).split())


def contem(trecho: str, texto: str) -> bool:
    """O trecho aparece no texto como palavras inteiras?"""
    a, b = normalizar(trecho), normalizar(texto)
    return bool(a) and f" {a} " in f" {b} "


_NA_JANELA = re.compile(
    r"\s*(?:n[oa]s?|em|dentro d[oae])\s+(?:(?:janela|tela|programa|sistema)\s+)?(?:d[oae]\s+)?([^,]{3,40}),\s*(.+)",
    re.I | re.S,
)


def na_janela(texto: str) -> tuple[str, str]:
    """'No Painel de Vendas, clica em Filtrar' vira ('Painel de Vendas', 'clica em Filtrar')."""
    m = _NA_JANELA.fullmatch(texto or "")
    return (m[1].strip(), m[2]) if m else ("", texto)


_UNIDADES = "zero um dois tres quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis dezessete"
_UNIDADES = {p: i for i, p in enumerate((_UNIDADES + " dezoito dezenove").split())} | {
    "uma": 1,
    "duas": 2,
    "catorze": 14,
}
_DEZENAS = "vinte trinta quarenta cinquenta sessenta setenta oitenta noventa".split()
_CENTENAS = "cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos novecentos".split()
_POR_EXTENSO = {
    **_UNIDADES,
    **{p: 10 * i for i, p in enumerate(_DEZENAS, 2)},
    **{p: 100 * i for i, p in enumerate(_CENTENAS, 1)},
    "cem": 100,
}


def numeros(texto: str) -> set[float]:
    """Os números de um texto, em algarismos do jeito brasileiro ou por extenso até milhares."""
    achados = set()
    for m in re.finditer(r"(?<!\w)\d[\d.,]*", texto or ""):
        n = m[0].rstrip(".,")
        milhar = re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", n)
        if "," in n or milhar:
            n = n.replace(".", "").replace(",", ".")
        if n.count(".") <= 1:
            achados.add(float(n))
    total = parte = 0
    contando = False
    for p in [*normalizar(texto).split(), "."]:
        if p in _POR_EXTENSO:
            parte, contando = parte + _POR_EXTENSO[p], True
        elif p == "mil":
            total, parte, contando = total + (parte or 1) * 1000, 0, True
        elif p in ("duzia", "duzias"):
            achados.add(float((total + parte or 1) * 12))
            total, parte, contando = 0, 0, False
        elif p != "e" and contando:
            achados.add(float(total + parte))
            total, parte, contando = 0, 0, False
    if "meia duzia" in normalizar(texto):
        achados.add(6.0)
    return achados
