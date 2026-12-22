"""Escolha rápida entre opções prontas, pelo Gemini Decision: ele não escreve nada, só diz qual serve e com que certeza."""

from __future__ import annotations

from collections.abc import Callable

from .compativel import pedir

ENDERECO = "https://generativelanguage.googleapis.com/v1beta/decisions"
MODELO = "gemini-decision-2"
NENHUMA = "nenhuma"


def escolher(
    chave: str,
    pedido: str,
    pergunta: str,
    opcoes: list[str],
    gasto: Callable[[str, dict], None] = lambda modelo, uso: None,
    endereco: str = ENDERECO,
) -> tuple[int | None, float]:
    """(posição da opção, certeza de 0 a 1). A posição é None quando nenhuma serve."""
    criterios = {f"o{i}": texto[:200] for i, texto in enumerate(opcoes[:250])}
    criterios[NENHUMA] = "Nenhuma das outras faz o que a pessoa quer."
    corpo = {
        "model": MODELO,
        "input": pedido[:2000],
        "questions": {"alvo": {"type": "choice", "instructions": pergunta, "criteria": criterios}},
    }
    resposta = pedir(endereco, chave, corpo, prazo=4, google=True)
    try:
        achado = resposta["answers"]["alvo"]
        qual, certeza = str(achado["choice"]), float(achado["confidence"])
        entrada = int((resposta.get("usage") or {}).get("total_input_tokens") or 0)
    except (KeyError, TypeError, ValueError):
        raise RuntimeError("o modelo respondeu num formato que não conheço") from None
    gasto(MODELO, {"entrada": entrada, "saida": 0})
    return (int(qual[1:]) if qual in criterios and qual != NENHUMA else None), certeza
