"""Baixa os modelos de voz na primeira vez e confere o arquivo pela impressão SHA-256."""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tarfile
import urllib.request
from collections.abc import Callable
from pathlib import Path

from ..perfil import pasta_de_dados

BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
OUVIR = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
FALAR = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
VAD = "silero_vad.onnx"
ARQUIVOS = {
    VAD: ("asr-models/silero_vad.onnx", "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"),
    OUVIR: (
        f"asr-models/{OUVIR}.tar.bz2",
        "a2bc508667e1016024d4a335627c1f3d866a0b9e70a2279fed299b18e756e3d1",
    ),
    FALAR: (
        f"tts-models/{FALAR}.tar.bz2",
        "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427",
    ),
}


def pasta() -> Path:
    base = pasta_de_dados()
    if sys.platform == "win32" and not os.environ.get("PEEK_PASTA") and (local := os.environ.get("LOCALAPPDATA")):
        base = Path(local) / "peek"  # em rede de empresa, o que fica em APPDATA viaja a cada login
    destino = base / "modelos"
    destino.mkdir(parents=True, exist_ok=True)
    return destino


def faltam() -> list[str]:
    return [nome for nome in ARQUIVOS if not (pasta() / nome).exists()]


def baixar(avisar: Callable[[str], None] = lambda _: None) -> None:
    for ordem, nome in enumerate(pendentes := faltam(), 1):
        caminho, impressao = ARQUIVOS[nome]
        parcial = pasta() / f"{nome}.parcial"
        conta = hashlib.sha256()
        with urllib.request.urlopen(BASE + caminho, timeout=60) as origem, open(parcial, "wb") as f:
            total, feito = int(origem.headers.get("content-length") or 0), 0
            while bloco := origem.read(1 << 20):
                f.write(bloco)
                conta.update(bloco)
                feito += len(bloco)
                if total:
                    avisar(f"Baixando a voz, parte {ordem} de {len(pendentes)}: {100 * feito // total}%")
        if conta.hexdigest() != impressao:
            parcial.unlink()
            raise OSError(f"o arquivo {nome} chegou diferente do esperado e foi descartado")
        if caminho.endswith(".tar.bz2"):
            avisar("Preparando a voz…")
            aberta = pasta() / f"{nome}.aberto"
            shutil.rmtree(aberta, ignore_errors=True)
            with tarfile.open(parcial) as pacote:
                pacote.extractall(aberta, filter="data")
            (aberta / nome).rename(pasta() / nome)
            shutil.rmtree(aberta, ignore_errors=True)
            parcial.unlink()
        else:
            parcial.rename(pasta() / nome)
