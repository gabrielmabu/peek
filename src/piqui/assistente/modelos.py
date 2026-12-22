"""Baixa os modelos de voz na primeira vez e confere o arquivo pela impressão SHA-256."""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from pathlib import Path

from ..perfil import pasta_de_dados

BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
OUVIR = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
FALAR = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
VAD = "silero_vad.onnx"
UM_POR_VEZ = threading.Lock()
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
    if sys.platform == "win32" and not os.environ.get("PIQUI_PASTA") and (local := os.environ.get("LOCALAPPDATA")):
        base = Path(local) / "piqui"  # em rede de empresa, o que fica em APPDATA viaja a cada login
    destino = base / "modelos"
    destino.mkdir(parents=True, exist_ok=True)
    return destino


def faltam(quais: Iterable[str] = tuple(ARQUIVOS)) -> list[str]:
    return [nome for nome in quais if not (pasta() / nome).exists()]


def baixar(
    avisar: Callable[[str], None] = lambda _: None, quais: Iterable[str] = tuple(ARQUIVOS), base: str = BASE
) -> None:
    with UM_POR_VEZ:  # a voz pode estar vindo por baixo quando a pessoa pede a escuta
        _baixar(avisar, quais, base)


def _baixar(avisar: Callable[[str], None], quais: Iterable[str], base: str) -> None:
    for ordem, nome in enumerate(pendentes := faltam(quais), 1):
        caminho, impressao = ARQUIVOS[nome]
        parcial = pasta() / f"{nome}.parcial"
        _trazer(
            base + caminho, parcial, lambda p, n=ordem: avisar(f"Baixando a voz, parte {n} de {len(pendentes)}: {p}%")
        )
        with open(parcial, "rb") as f:
            confere = hashlib.file_digest(f, "sha256").hexdigest() == impressao
        if not confere:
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


def _trazer(endereco: str, destino: Path, andamento: Callable[[int], None], tentativas: int = 6) -> None:
    """Baixa continuando de onde parou. Internet de empresa cai, e são 600 MB."""
    for tentativa in range(1, tentativas + 1):
        feito = destino.stat().st_size if destino.exists() else 0
        pedido = urllib.request.Request(endereco, headers={"Range": f"bytes={feito}-"} if feito else {})
        try:
            with urllib.request.urlopen(pedido, timeout=60) as origem:
                if origem.status != 206:
                    feito = 0  # o servidor mandou do começo
                total = feito + int(origem.headers.get("content-length") or 0)
                with open(destino, "ab" if feito else "wb") as f:
                    while bloco := origem.read(1 << 20):
                        f.write(bloco)
                        feito += len(bloco)
                        andamento(100 * feito // total if total else 0)
            if feito >= total:
                return
        except urllib.error.HTTPError as erro:
            if erro.code == 416:  # já estava inteiro
                return
            raise
        except OSError:
            if tentativa == tentativas:
                raise OSError("a internet caiu durante o download. Toque em mim para continuar de onde parou") from None
        time.sleep(min(20, 2**tentativa))
    raise OSError("o download não terminou. Toque em mim para continuar de onde parou")
