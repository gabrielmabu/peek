"""Decide se a fala é com o Peek. Tudo aqui roda no computador, antes de qualquer envio."""

from __future__ import annotations

import re
import time

from ..texto import normalizar

# "Peek" é curto e inglês: a transcrição escreve de muitos jeitos (Piki, Pique, Pic, Hey Picky, Eipiki).
# O padrão vale só para o começo da fala, com ou sem cumprimento grudado.
NOME = re.compile(r"(?:oi|ei|ey|hey|hoy|ola|a)?p(?:i|ee|ea)(?:que|qui|ck|k|c)(?:i|y|ei)?")
CUMPRIMENTOS = {"oi", "hoy", "a", "ola", "ei", "ey", "hey", "o", "e"}
SIM = {"sim", "pode", "pode sim", "pode salvar", "sim pode", "sim pode salvar", "confirma", "confirmo"}
NAO = {"nao", "nao pode", "cancela", "cancelar", "espera", "para", "pare", "nao salva"}
PARAR = {"para", "pare", "chega", "silencio", "para peek", "peek para", "piki para"}


def tirar_nome(texto: str) -> str | None:
    """O pedido sem o nome, ou None se o nome não foi dito no começo."""
    palavras = texto.split()
    for i, palavra in enumerate(palavras[:3]):
        limpa = normalizar(palavra)
        if NOME.fullmatch(limpa):
            return re.sub(r"^[\s,.!?;:]+", "", " ".join(palavras[i + 1 :]))
        if limpa not in CUMPRIMENTOS:
            return None
    return None


def resposta(texto: str) -> bool | None:
    """Sim ou não curto e exato. Qualquer outra coisa não autoriza nada."""
    limpo = normalizar(texto)
    pedido = tirar_nome(texto)
    for candidato in (limpo, normalizar(pedido or "")):
        if candidato in SIM:
            return True
        if candidato in NAO:
            return False
    return None


class Atencao:
    """Depois de responder, fica alguns segundos atento sem exigir o nome de novo."""

    def __init__(self, exigir_nome: bool = True, segundos: float = 12, relogio=time.monotonic):
        self.exigir_nome = exigir_nome
        self.segundos = segundos
        self.relogio = relogio
        self.ate = 0.0

    def prolongar(self) -> None:
        self.ate = self.relogio() + self.segundos

    def filtrar(self, texto: str) -> str | None:
        """O pedido para o Claude, "" se só chamou pelo nome, ou None se não é com ele."""
        if not normalizar(texto):
            return None
        pedido = tirar_nome(texto)
        if pedido is not None:
            self.prolongar()
            return pedido
        return texto if not self.exigir_nome or self.relogio() < self.ate else None
