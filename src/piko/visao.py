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
from dataclasses import dataclass, field
from pathlib import Path

from .mao import Mao

LADO_MAIOR = 1366
EM_VOLTA = (48, 24)  # quanto olhar para cada lado do ponto, em pixels da imagem: cabe um botão com o nome
DO_BOTAO = (110, 36)  # até onde vai o botão clicado. Ele se destaca na hora, e isso ainda não é a tela respondendo
TOM = 32  # diferença de tom que conta. Um botão que clareia quando o mouse passa muda menos do que isso
PONTOS = 60  # pixels diferentes que já são mudança. O cursor de texto piscando tem uns 40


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
    imagem: object = field(default=None, compare=False, repr=False)  # a mesma do jpeg, para comparar com a seguinte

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
        imagem,
    )


def ja_mudava(antes: Foto | None, agora: Foto | None, area=None):
    """O que mudou sozinho de uma foto para a outra, com uma folga em volta: o relógio do sistema, um vídeo.

    Com `area`, uma Caixa da tela, também o que está fora dela. Devolve uma máscara para o `menos` de `mudou`."""
    from PIL import Image, ImageChops, ImageFilter

    if not antes or not agora or antes.imagem is None or agora.imagem is None or antes.imagem.size != agora.imagem.size:
        return None
    diferenca = ImageChops.difference(antes.imagem.convert("L"), agora.imagem.convert("L"))
    quadros = diferenca.point(lambda tom: 255 * (tom >= TOM)).reduce(8).point(lambda tom: 255 * (tom > 0))
    folga = quadros.filter(ImageFilter.MaxFilter(7))  # três quadros de 8 pixels: cabe o algarismo do lado
    mascara = folga.resize(diferenca.size, Image.Resampling.NEAREST)
    if not area:
        return mascara
    cantos = (area.x - agora.x, area.y - agora.y, area.direita - agora.x, area.base - agora.y)
    dentro = tuple(round(c * agora.escala) for c in cantos)
    tudo = Image.new("L", mascara.size, 255)
    tudo.paste(mascara.crop(dentro), dentro[:2])
    return tudo


def mudou(
    antes: Foto | None, agora: Foto, ponto: tuple[float, float] | None = None, fora: bool = False, menos=None
) -> bool:
    """A tela ficou diferente de uma foto para a outra?

    Com `ponto`, em pixels da imagem, só o que há em volta dele. Com `fora`, só o resto da tela. `menos`: o que já
    mudava sozinho, e não conta.
    """
    from PIL import ImageChops

    if antes is None or antes.imagem is None or agora.imagem is None:
        return False  # sem as duas imagens não dá para saber
    if antes.imagem.size != agora.imagem.size:
        return True
    diferenca = ImageChops.difference(antes.imagem.convert("L"), agora.imagem.convert("L"))
    if menos and menos.size == diferenca.size:
        diferenca.paste(0, None, menos)
    if ponto:
        (largura, altura), (lado, cima) = agora.imagem.size, DO_BOTAO if fora else EM_VOLTA
        x, y = round(ponto[0]), round(ponto[1])
        area = (max(0, x - lado), max(0, y - cima), min(largura, x + lado), min(altura, y + cima))
        if fora:
            diferenca.paste(0, area)
        else:
            diferenca = diferenca.crop(area)
    return sum(diferenca.histogram()[TOM:]) > PONTOS
