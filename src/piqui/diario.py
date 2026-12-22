"""O diário: lembra o que já foi lançado, para nunca gravar a mesma linha duas vezes.

Cada linha da planilha é anotada antes do clique em salvar e de novo depois.
Se a energia cair no meio, a linha fica como "iniciado" e o Piqui pergunta
em vez de repetir. O diário guarda uma impressão da linha, não os dados.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

DUVIDOSOS = ("iniciado", "incerto")


def impressoes(linhas: list[dict]) -> list[str]:
    """Uma impressão por linha. Linhas idênticas ganham número de ordem, para não se confundirem."""
    vezes: Counter[str] = Counter()
    saida = []
    for linha in linhas:
        texto = json.dumps({k: str(v) for k, v in linha.items()}, sort_keys=True, ensure_ascii=False)
        vezes[texto] += 1
        saida.append(hashlib.sha256(f"{texto}#{vezes[texto]}".encode()).hexdigest()[:24])
    return saida


class Diario:
    def __init__(self, arquivo: Path):
        self.arquivo = arquivo
        self.estados: dict[str, dict] = {}
        if arquivo.exists():
            for texto in arquivo.read_text(encoding="utf-8").splitlines():
                try:
                    anotacao = json.loads(texto)
                    self.estados[anotacao["chave"]] = anotacao
                except (json.JSONDecodeError, KeyError, TypeError):
                    continue  # última linha cortada por queda de energia

    def estado(self, chave: str) -> str:
        return self.estados.get(chave, {}).get("estado", "")

    def quando(self, chave: str) -> str:
        return self.estados.get(chave, {}).get("quando", "")[:16].replace("T", " ")

    def anotar(self, chave: str, linha: int, planilha: str, estado: str, detalhe: str = "") -> None:
        anotacao = {
            "chave": chave,
            "linha": linha,
            "planilha": planilha,
            "estado": estado,
            "detalhe": detalhe,
            "quando": dt.datetime.now().isoformat(timespec="seconds"),
        }
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        with open(self.arquivo, "a", encoding="utf-8") as f:
            f.write(json.dumps(anotacao, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())  # precisa estar no disco antes do clique
        self.estados[chave] = anotacao
