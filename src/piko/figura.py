"""Reconhece um pedacinho da janela pela aparência, para o botão que o programa não dá nome.

A posição que a pessoa mostrou é só o palpite. Antes de clicar, a figura guardada precisa estar ali por perto: se a
tela mudou, é melhor perguntar de novo do que clicar no lugar errado.
"""

from __future__ import annotations

import base64
import io

import numpy as np

LARGURA, ALTURA = 72, 36  # do pedacinho, em pixels da tela
FOLGA = 48  # até onde procurar em volta do lugar mostrado
MINIMO = 0.7  # de 0 a 1: quanto precisa parecer


def da_janela(mao, janela: dict) -> np.ndarray:
    """A janela em tons de cinza, com um valor por pixel da tela. A foto não fica no disco."""
    from PIL import Image

    from .visao import da_janela as fotografar

    imagem, onde = fotografar(mao, janela)
    borda = janela["bounds"]
    medida = (round(borda["width"]), round(borda["height"]))
    if (onde["width"], onde["height"]) == imagem.size and imagem.size != medida:  # a foto vem sem a borda invisível
        inteira = Image.new("RGB", medida, imagem.getpixel((imagem.width // 2, imagem.height - 1)))
        inteira.paste(imagem, (round(onde["x"] - borda["x"]), round(onde["y"] - borda["y"])))
        imagem = inteira
    cinza = imagem.convert("L")
    return np.asarray(cinza if cinza.size == medida else cinza.resize(medida), dtype=np.float32)


def _em_volta(cinza: np.ndarray, x: float, y: float, meio_alto: int, meio_largo: int) -> np.ndarray:
    """O retângulo com (x, y) bem no meio. O que passa da beirada repete a última linha ou coluna."""
    linhas = np.clip(np.arange(round(y) - meio_alto, round(y) + meio_alto), 0, cinza.shape[0] - 1)
    colunas = np.clip(np.arange(round(x) - meio_largo, round(x) + meio_largo), 0, cinza.shape[1] - 1)
    return cinza[np.ix_(linhas, colunas)]


def recortar(cinza: np.ndarray, x: float, y: float) -> str:
    """O pedacinho em volta do ponto, em PNG e base64. Vazio se for liso: não daria para reconhecer depois."""
    from PIL import Image

    pedaco = _em_volta(cinza, x, y, ALTURA // 2, LARGURA // 2)
    if pedaco.std() < 3:
        return ""
    saida = io.BytesIO()
    Image.fromarray(pedaco.astype(np.uint8)).save(saida, "PNG")
    return base64.b64encode(saida.getvalue()).decode()


def _soma_das_janelas(m: np.ndarray, alto: int, largo: int) -> np.ndarray:
    """A soma de cada retângulo alto x largo dentro de `m`."""
    soma = np.pad(m, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    return soma[alto:, largo:] - soma[:-alto, largo:] - soma[alto:, :-largo] + soma[:-alto, :-largo]


def procurar(figura: str, cinza: np.ndarray, x: float, y: float) -> tuple[float, float] | None:
    """O meio da figura perto de (x, y), ou None se ela não estiver mais ali."""
    from PIL import Image

    with Image.open(io.BytesIO(base64.b64decode(figura))) as aberta:
        f = np.asarray(aberta.convert("L"), dtype=np.float64)
    alto, largo = f.shape
    area = _em_volta(cinza, x, y, alto // 2 + FOLGA, largo // 2 + FOLGA).astype(np.float64)
    normal = f - f.mean()
    janelas = np.lib.stride_tricks.sliding_window_view(area, f.shape)
    junto = np.einsum("ijkl,kl->ij", janelas, normal, optimize=True)
    n = alto * largo
    variacao = _soma_das_janelas(area**2, alto, largo) - _soma_das_janelas(area, alto, largo) ** 2 / n
    parecido = junto / np.sqrt(np.maximum(variacao, 1e-6) * max((normal**2).sum(), 1e-6))
    melhor = np.unravel_index(int(parecido.argmax()), parecido.shape)
    if parecido[melhor] < MINIMO:
        return None
    return round(x) + float(melhor[1]) - FOLGA, round(y) + float(melhor[0]) - FOLGA
