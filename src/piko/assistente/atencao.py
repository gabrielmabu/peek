"""Decide se a fala é com o Piko. Tudo aqui roda no computador, antes de qualquer envio."""

from __future__ import annotations

import re
import time

from ..texto import normalizar

# "Piko" soa como "pico", e é assim que a transcrição costuma escrever.
# O padrão vale só para o começo da fala, com ou sem cumprimento grudado.
NOME = re.compile(r"(?:oi|ei|ey|hey|hoy|ola|a)?p(?:i|ee|ea)(?:que|qu|c?ch|cc|ck|k|c)(?:o|u|oh|ou|on)")
PARTIDO = re.compile(r"p(?:i|e|ee) (?:co|ko|cu|ku)")  # "Pi Co, abre o Excel"
# “Pico de vendas foi em março” e “pico é às seis” não são com ele. Com uma pausa depois do nome, são.
CONTINUA = {"de", "da", "do", "das", "dos", "e", "foi", "na", "no", "em", "maximo", "maxima", "era", "sera", "esta"}
COLADO = re.compile(r"([A-Z][a-z]+)([A-Z][a-z].*)")  # "PicoAbra o WhatsApp"
CUMPRIMENTOS = {"oi", "hoy", "a", "ola", "ei", "ey", "hey", "o", "e", "ai", "bom", "boa", "dia", "tarde", "noite"}
SIM = {"sim", "pode", "pode sim", "pode salvar", "sim pode", "sim pode salvar", "confirma", "confirmo"}
# Para enviar por voz, um “sim” solto não basta: pode ser de outra conversa na sala.
SIM_ENVIAR = {
    "pode enviar",
    "sim pode enviar",
    "sim envia",
    "envia",
    "pode mandar",
    "sim pode mandar",
    "manda",
    "sim manda",
}
NAO = {"nao", "nao pode", "cancela", "cancelar", "espera", "para", "pare", "nao salva"}
HA_FALA = "…"  # parcial de quando a transcrição não é aqui: só dá para saber que alguém está falando
PARAR = {"para", "pare", "chega", "silencio", "para piko", "piko para", "para pico", "pico para"}


def tirar_nome(texto: str) -> str | None:
    """O pedido sem o nome, ou None se o nome não foi dito no começo. No fim, só vale depois de uma pausa."""
    palavras = texto.split()
    if len(palavras) > 1 and palavras[-2][-1] in ",.!?" and NOME.fullmatch(normalizar(palavras[-1])):
        if all(normalizar(palavra) in CUMPRIMENTOS for palavra in palavras[:-1]):
            return ""  # “ei, Piko!” só chama
        ponto = palavras[-1][-1] if palavras[-1][-1] in "!?" else ""
        return " ".join(palavras[:-1]).rstrip(",") + ponto  # “que horas são, Piko?”
    if palavras and (m := COLADO.fullmatch(palavras[0])):
        palavras[:1] = m.groups()
    for i, palavra in enumerate(palavras[:3]):
        limpa = normalizar(palavra)
        if NOME.fullmatch(limpa):
            pausa = palavra[-1] in ",.!?:;…"
            if not pausa and i + 1 < len(palavras) and normalizar(palavras[i + 1]) in CONTINUA:
                return None
            return re.sub(r"^[\s,.!?;:]+", "", " ".join(palavras[i + 1 :]))
        if PARTIDO.fullmatch(normalizar(" ".join(palavras[i : i + 2]))):
            return re.sub(r"^[\s,.!?;:]+", "", " ".join(palavras[i + 2 :]))
        if limpa not in CUMPRIMENTOS:
            return None
    return None


def resposta(texto: str, para_enviar: bool = False) -> bool | None:
    """Sim ou não curto e exato. Qualquer outra coisa não autoriza nada."""
    limpo = normalizar(texto)
    pedido = tirar_nome(texto)
    for candidato in (limpo, normalizar(pedido or "")):
        if candidato in (SIM_ENVIAR if para_enviar else SIM):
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

    def prolongar(self, segundos: float | None = None) -> None:
        self.ate = self.relogio() + (self.segundos if segundos is None else segundos)

    @property
    def aberta(self) -> bool:
        return self.relogio() < self.ate

    def filtrar(self, texto: str, chamou: bool = False) -> str | None:
        """O pedido para o Claude, "" se só chamou pelo nome, ou None se não é com ele."""
        if not normalizar(texto):
            return None
        pedido = texto if chamou else tirar_nome(texto)
        if pedido is not None:
            self.prolongar()
            return pedido
        return texto if not self.exigir_nome or self.aberta else None
