"""Diário técnico para quando algo der errado. Guarda o erro, nunca o conteúdo da tela nem a fala."""

from __future__ import annotations

import datetime as dt
import json
import logging
import platform
from logging.handlers import RotatingFileHandler

from .. import __version__
from ..perfil import pasta_de_dados

# US$ por milhão de tokens: entrada, lido do cache, escrito no cache, saída. Página de preços de 21/12/2026.
PRECOS = {
    "claude-sonnet-5-6": (2.0, 0.10, 2.50, 10.0),
    "claude-opus-5-6": (4.0, 0.20, 5.0, 20.0),
    "claude-haiku-5-5": (0.10, 0.01, 0.125, 0.50),
}


def iniciar() -> logging.Logger:
    registro = logging.getLogger("piqui")
    if not registro.handlers:
        saida = RotatingFileHandler(pasta_de_dados() / "piqui.log", maxBytes=200_000, backupCount=1, encoding="utf-8")
        saida.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%d/%m %H:%M:%S"))
        registro.addHandler(saida)
        registro.setLevel(logging.INFO)
    return registro


def diagnostico(modelo: str, extra: dict) -> str:
    try:
        fim = (pasta_de_dados() / "piqui.log").read_text(encoding="utf-8").splitlines()[-25:]
    except OSError:
        fim = []
    linhas = [f"Piqui {__version__}", platform.platform(), f"modelo: {modelo}"]
    linhas += [f"{k}: {v}" for k, v in extra.items()]
    return "\n".join([*linhas, "", *fim])


class Gastos:
    """Soma o uso de cada dia. É estimativa: quem vale é a página de cobrança."""

    def __init__(self):
        self.arquivo = pasta_de_dados() / "gastos.json"
        try:
            self.dias = json.loads(self.arquivo.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self.dias = {}

    def somar(self, modelo: str, uso: dict) -> None:
        hoje = self.dias.setdefault(dt.date.today().isoformat(), {"dolares": 0.0, "tokens": 0})
        if modelo not in PRECOS:  # do Gemini não dá para saber se a chave é do plano grátis
            hoje["tokens"] += sum(uso.values())
        if preco := PRECOS.get(modelo):
            quantos = [uso.get(k, 0) for k in ("entrada", "lido", "escrito", "saida")]
            hoje["dolares"] += sum(q * p for q, p in zip(quantos, preco, strict=True)) / 1_000_000
        self.dias = dict(sorted(self.dias.items())[-60:])
        self.arquivo.write_text(json.dumps(self.dias), encoding="utf-8")

    def hoje(self) -> str:
        dia = self.dias.get(dt.date.today().isoformat())
        if not dia:
            return "Hoje: nada gasto"
        partes = [f"cerca de US$ {dia['dolares']:.2f}".replace(".", ",")] if dia["dolares"] else []
        if dia["tokens"]:
            partes.append(f"{max(1, dia['tokens'] // 1000)} mil tokens de outro modelo")
        return "Hoje: " + " e ".join(partes or ["nada gasto"])
