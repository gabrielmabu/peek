"""O olhar por imagem, para quando o programa não diz o que tem na tela.

A foto é reduzida antes de ir para a IA, e as coordenadas que ela devolve
são convertidas de volta para a tela.
"""

from __future__ import annotations

import base64
import io
import os
import tempfile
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

    def na_tela(self, x: float, y: float) -> tuple[float, float]:
        return self.x + x / self.escala, self.y + y / self.escala

    def contem(self, x: float, y: float) -> bool:
        return 0 <= x <= self.largura * self.escala and 0 <= y <= self.altura * self.escala


def fotografar(mao: Mao, janela: dict | None) -> Foto:
    from PIL import Image

    punho, caminho = tempfile.mkstemp(suffix=".png", prefix="piqui-")
    os.close(punho)
    arquivo = Path(caminho)
    arquivo.unlink()  # o agent-desktop só grava em arquivo novo
    try:
        if janela:
            mao.foto(janela["id"], caminho)
            origem = janela["bounds"]
        else:
            mao.foto_do_monitor(0, caminho)
            origem = mao.monitores()[0]["bounds"]
        with Image.open(caminho) as aberta:
            imagem = aberta.convert("RGB")
    finally:
        arquivo.unlink(missing_ok=True)  # nenhuma foto fica no disco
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
    )
