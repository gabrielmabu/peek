"""O olhar por imagem, para quando o programa não diz o que tem na tela.

A foto é reduzida antes de ir para a IA, e as coordenadas que ela devolve
são convertidas de volta para a tela.
"""

from __future__ import annotations

import base64
import io
import os
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .mao import Mao

LADO_MAIOR = 1366


@dataclass(frozen=True)
class Foto:
    janela: str  # id da janela, ou "" quando é o monitor inteiro
    x: float  # canto da imagem na tela, em pixels
    y: float
    largura: float  # tamanho na tela
    altura: float
    escala: float  # pixels da imagem por pixel da tela
    jpeg: str  # base64
    moldura: tuple[float, ...] = ()  # a janela na hora da foto: x, y, largura e altura

    def na_tela(self, x: float, y: float) -> tuple[float, float]:
        return self.x + x / self.escala, self.y + y / self.escala

    def contem(self, x: float, y: float) -> bool:
        return 0 <= x <= self.largura * self.escala and 0 <= y <= self.altura * self.escala


def _tirar(fazer: Callable[[str], object]):
    """Tira a foto num arquivo e devolve a imagem. Nenhuma foto fica no disco."""
    from PIL import Image

    punho, caminho = tempfile.mkstemp(suffix=".png", prefix="piko-")
    os.close(punho)
    arquivo = Path(caminho)
    arquivo.unlink()  # o agent-desktop só grava em arquivo novo
    try:
        fazer(caminho)
        with Image.open(caminho) as aberta:
            return aberta.convert("RGB")
    finally:
        arquivo.unlink(missing_ok=True)


def onde_ficou(janela: dict, tamanho: tuple[int, int]) -> dict:
    """O lugar da foto na tela. O Windows soma à janela uma borda invisível, que a foto não tem: sem descontar, o
    clique perto da beirada cairia até 11 pixels para o lado."""
    b = janela["bounds"]
    sobra, embaixo = b["width"] - tamanho[0], b["height"] - tamanho[1]
    if not (0 < sobra <= 40 and 0 <= embaixo <= 40):
        return dict(b)
    lado = sobra / 2
    topo = lado if embaixo > lado * 1.5 else 0  # maximizada, a borda passa também por cima
    return {"x": b["x"] + lado, "y": b["y"] + topo, "width": tamanho[0], "height": tamanho[1]}


def da_janela(mao: Mao, janela: dict):
    """(a imagem, o lugar dela na tela)."""
    imagem = _tirar(lambda caminho: mao.foto(janela["id"], caminho))
    return imagem, onde_ficou(janela, imagem.size)


def fotografar(mao: Mao, janela: dict | None) -> Foto:
    from PIL import Image

    if janela:
        imagem, origem = da_janela(mao, janela)
    else:
        imagem, origem = _tirar(lambda caminho: mao.foto_do_monitor(0, caminho)), mao.monitores()[0]["bounds"]
    reduz = min(1.0, LADO_MAIOR / max(imagem.size))
    if reduz < 1:
        imagem = imagem.resize((round(imagem.width * reduz), round(imagem.height * reduz)), Image.LANCZOS)
    saida = io.BytesIO()
    imagem.save(saida, "JPEG", quality=82)
    return Foto(
        janela["id"] if janela else "",
        origem["x"],
        origem["y"],
        origem["width"],
        origem["height"],
        imagem.width / origem["width"],
        base64.b64encode(saida.getvalue()).decode(),
        tuple(janela["bounds"][k] for k in ("x", "y", "width", "height")) if janela else (),
    )
