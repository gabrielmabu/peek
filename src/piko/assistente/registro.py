"""Diário técnico para quando algo der errado. Guarda o erro, nunca o conteúdo da tela nem a fala."""

from __future__ import annotations

import datetime as dt
import json
import logging
import platform
import re
import threading
from logging.handlers import RotatingFileHandler

from .. import __version__
from ..perfil import pasta_de_dados

# US$ por milhão de tokens: entrada, lido do cache, escrito no cache, saída. Página de preços de 22/12/2026.
PRECOS = {
    "claude-sonnet-5-6": (2.0, 0.10, 2.50, 10.0),
    "claude-opus-5-6": (4.0, 0.20, 5.0, 20.0),
    "claude-haiku-5-5": (0.10, 0.01, 0.125, 0.50),
    "gemini-3.5-flash-lite": (0.30, 0.03, 0.0, 2.50),
    "gemini-3.6-flash": (0.75, 0.075, 0.0, 3.75),
    "gemini-3.8-flash": (0.75, 0.075, 0.0, 3.75),
    "gemini-helium": (1.50, 0.075, 0.0, 7.50),
    "gemini-decision-2": (0.10, 0.10, 0.0, 0.0),
    "gemini-transcribe-1": (1.25, 1.25, 0.0, 7.50),
    "gemini-3.5-transcribe": (2.0, 2.0, 0.0, 12.0),
}
# aistudio.google.com/docs/pricing, em 22/12/2026: o preço de lançamento destes dois acaba junto com o ano.
DOBRAM = {"gemini-3.6-flash": dt.date(2027, 1, 1), "gemini-3.8-flash": dt.date(2027, 1, 1)}


def _preco(modelo: str) -> tuple[float, ...] | None:
    """Preço cheio. No plano grátis do Gemini não se paga nada, e o Piko não tem como saber qual é o da chave."""
    preco = PRECOS.get(modelo)
    dobrou = modelo in DOBRAM and dt.date.today() >= DOBRAM[modelo]
    return tuple(p * 2 for p in preco) if preco and dobrou else preco


def dolar(valor: float, casas: int = 2) -> str:
    return f"US$ {valor:.{casas}f}".replace(".", ",")


def iniciar() -> logging.Logger:
    registro = logging.getLogger("piko")
    if not registro.handlers:
        saida = RotatingFileHandler(pasta_de_dados() / "piko.log", maxBytes=200_000, backupCount=1, encoding="utf-8")
        saida.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%d/%m %H:%M:%S"))
        registro.addHandler(saida)
        registro.setLevel(logging.INFO)
    return registro


CHAVE = re.compile(r"\b(?:AIza|AQ\.|sk-)[\w.-]{8,}|\b(?=\w*\d)(?=\w*[a-zA-Z])[\w-]{30,}")
HORA = re.compile(r"^\d\d/\d\d \d\d:\d\d:\d\d ")


def sem_chave(texto: str) -> str:
    """Tira o que parece chave ou senha comprida, antes de guardar ou copiar."""
    return CHAVE.sub("(chave)", texto)


def _juntar_repetidas(linhas: list[str]) -> list[str]:
    """O mesmo erro vinte vezes seguidas esconderia o resto: vira uma linha, com a conta."""
    saida: list[tuple[str, str, int]] = []
    for linha in linhas:
        texto = HORA.sub("", linha)
        vezes = saida.pop()[2] + 1 if saida and saida[-1][1] == texto else 1
        saida.append((linha, texto, vezes))
    return [linha if n == 1 else f"{linha} ({n} vezes seguidas)" for linha, _, n in saida]


def diagnostico(modelo: str, extra: dict) -> str:
    try:
        fim = (pasta_de_dados() / "piko.log").read_text(encoding="utf-8").splitlines()
    except OSError:
        fim = []
    fim = [sem_chave(linha) for linha in _juntar_repetidas(fim[-300:])[-30:]]
    agora = f"copiado em: {dt.datetime.now():%d/%m %H:%M:%S}"
    linhas = [f"Piko {__version__}", agora, platform.platform(), f"modelo: {modelo}"]
    linhas += [f"{k}: {v}" for k, v in extra.items()]
    return "\n".join([*linhas, "", *fim])


class Gastos:
    """Soma o uso de cada dia. É estimativa: quem vale é a página de cobrança."""

    def __init__(self):
        self.arquivo = pasta_de_dados() / "gastos.json"
        self.trava = threading.Lock()  # o Gemini guarda as instruções em outra linha de execução, e isso também custa
        try:
            self.dias = json.loads(self.arquivo.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self.dias = {}

    def _de_hoje(self) -> dict:
        return self.dias.setdefault(dt.date.today().isoformat(), {"dolares": 0.0, "tokens": 0})

    def _guardar(self) -> None:
        self.dias = dict(sorted(self.dias.items())[-60:])
        self.arquivo.write_text(json.dumps(self.dias), encoding="utf-8")

    def somar(self, modelo: str, uso: dict) -> None:
        with self.trava:
            hoje = self._de_hoje()
            if preco := _preco(modelo):
                quantos = [uso.get(k, 0) for k in ("entrada", "lido", "escrito", "saida")]
                hoje["dolares"] += sum(q * p for q, p in zip(quantos, preco, strict=True)) / 1_000_000
            else:
                hoje["tokens"] += sum(uso.values())
            if "saida" in uso:  # uma resposta da IA. Guardar as instruções no Google também custa, mas não é uma
                lido = uso.get("lido", 0)
                for nome, valor in (("chamadas", 1), ("entrada", uso.get("entrada", 0) + lido), ("lido", lido)):
                    hoje[nome] = hoje.get(nome, 0) + valor
            self._guardar()

    def gasto(self) -> float:
        """Em dólares, hoje."""
        return self.dias.get(dt.date.today().isoformat(), {}).get("dolares", 0.0)

    def cabe(self, limite: float) -> bool:
        """Ainda dá para gastar hoje? Limite zero é sem limite."""
        liberado = self.dias.get(dt.date.today().isoformat(), {}).get("liberado", 0.0)
        return not limite or self.gasto() < limite + liberado

    def liberar(self) -> None:
        """A pessoa deixou continuar: a conta do limite recomeça de onde está."""
        with self.trava:
            hoje = self._de_hoje()
            hoje["liberado"] = hoje["dolares"]
            self._guardar()

    def chamadas(self) -> int:
        return self.dias.get(dt.date.today().isoformat(), {}).get("chamadas", 0)

    def tamanho(self) -> str:
        """Quanto vai em cada chamada: é o que mais pesa na conta."""
        hoje = self.dias.get(dt.date.today().isoformat(), {})
        if not (vezes := hoje.get("chamadas")):
            return "nenhuma"
        com_desconto = round(100 * hoje["lido"] / (hoje["entrada"] or 1))
        return f"{vezes}, com {hoje['entrada'] // vezes} tokens cada, {com_desconto}% com desconto"

    def pedido(self) -> None:
        """Conta um pedido que usou a IA, para dar o custo médio de cada um."""
        with self.trava:
            hoje = self._de_hoje()
            hoje["pedidos"] = hoje.get("pedidos", 0) + 1
            self._guardar()

    def de_graca(self) -> None:
        """Um pedido que nem chegou ao modelo pago."""
        with self.trava:
            hoje = self._de_hoje()
            hoje["de_graca"] = hoje.get("de_graca", 0) + 1
            self._guardar()

    def mes(self) -> str:
        mes = dt.date.today().isoformat()[:7]
        dias = [d for data, d in self.dias.items() if data.startswith(mes)]
        dolares, pedidos = sum(d["dolares"] for d in dias), sum(d.get("pedidos", 0) for d in dias)
        if not dolares:
            return ""
        media = f", {dolar(dolares / pedidos, 3)} por pedido" if pedidos else ""
        return f"Este mês: cerca de {dolar(dolares)}{media}"

    def por_dia(self, quantos: int = 14) -> str:
        """Para levar no diagnóstico: só números, nada do que foi pedido."""
        ultimos = list(self.dias.items())[-quantos:]
        return "; ".join(
            f"{data[8:]}/{data[5:7]} {dolar(d['dolares'])} em {d.get('pedidos', 0)}" for data, d in ultimos
        )

    def hoje(self) -> str:
        dia = self.dias.get(dt.date.today().isoformat())
        if not dia:
            return "Hoje: nada gasto"
        partes = [f"cerca de {dolar(dia['dolares'])}"] if dia["dolares"] else []
        if partes and dia.get("pedidos"):
            partes[0] += f" em {dia['pedidos']} pedido" + "s" * (dia["pedidos"] > 1)
            partes[0] += f", {dia['de_graca']} de graça" if dia.get("de_graca") else ""
        if dia["tokens"]:
            partes.append(f"{max(1, dia['tokens'] // 1000)} mil tokens de outro modelo")
        return "Hoje: " + " e ".join(partes or ["nada gasto"])
