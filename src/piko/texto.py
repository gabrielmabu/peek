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
