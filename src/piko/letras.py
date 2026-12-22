"""Lê o texto desenhado numa janela com o leitor que já vem no Windows. Nada sai do computador.

Programa antigo, como os feitos em Delphi, desenha o nome dos campos em vez de contar à acessibilidade, e eles chegam
mudos. A foto da janela, lida aqui mesmo, devolve os nomes. Serve também para o botão que é só desenho.
"""

from __future__ import annotations

import contextlib
import logging
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from .mao import ErroMao
from .tela import Caixa, Tela
from .texto import normalizar

VEZES = 2  # letra miúda é lida bem melhor ampliada
DE_PERTO = 3  # demora o dobro, e às vezes acha a palavra que escapou
PRAZO = 6  # segundos. Na primeira vez, o Windows ainda carrega o leitor

Escrito = tuple[str, Caixa]
Palavras = list[tuple[str, Caixa]]

# O leitor não trabalha na thread em que o Excel é usado. Uma só, para as leituras não se atropelarem.
_fila = ThreadPoolExecutor(1, thread_name_prefix="letras")
_estado = {"pronto": False, "falta": sys.platform != "win32", "lingua": ""}  # falta: o computador não tem o leitor


def _pelo_windows(imagem, vezes: float = VEZES) -> list[Palavras] | None:
    from PIL import Image
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter

    linguas = sorted(
        (x.language_tag for x in OcrEngine.available_recognizer_languages), key=lambda x: not x.lower().startswith("pt")
    )
    leitor = OcrEngine.try_create_from_language(Language(linguas[0])) if linguas else None
    if not leitor:
        _estado["falta"] = True
        return None
    _estado["lingua"] = linguas[0]
    vezes = min(vezes, OcrEngine.max_image_dimension / max(imagem.size))
    medida = (round(imagem.width * vezes), round(imagem.height * vezes))
    cinza = imagem.convert("L").resize(medida, Image.LANCZOS)
    dados = DataWriter()
    dados.write_bytes(cinza.tobytes())
    foto = SoftwareBitmap.create_copy_from_buffer(dados.detach_buffer(), BitmapPixelFormat.GRAY8, *medida)
    linhas = []
    for linha in leitor.recognize_async(foto).get().lines:
        caixas = [(p.text, p.bounding_rect) for p in linha.words]
        linhas.append([(t, Caixa(r.x / vezes, r.y / vezes, r.width / vezes, r.height / vezes)) for t, r in caixas])
    return linhas


def reconhecer(imagem, vezes: float = VEZES) -> list[Palavras] | None:
    """As linhas da imagem, palavra por palavra, em pixels dela. None se não deu para ler."""
    if _estado["falta"]:
        return None
    try:
        return _fila.submit(_pelo_windows, imagem, vezes).result(PRAZO)
    except Exception as erro:  # sem o leitor, o Piko segue pela posição dos campos e pela imagem
        _estado["falta"] = _estado["falta"] or isinstance(erro, ImportError)
        logging.getLogger("piko").warning("não li o texto da imagem: %s: %s", type(erro).__name__, erro)
        return None


def aquecer() -> None:
    """Na primeira vez, o Windows leva uns segundos para carregar o leitor: melhor antes de a pessoa pedir algo."""
    if not _estado["falta"] and not _estado["pronto"]:
        from PIL import Image

        _estado["pronto"] = True
        _fila.submit(_pelo_windows, Image.new("L", (200, 60), 255))


def situacao() -> str:
    return "não tem" if _estado["falta"] else _estado["lingua"] or "ainda não usado"


def conferir() -> str:
    """Para o diagnóstico: lê uma palavra desenhada aqui mesmo e diz em que língua o leitor trabalha."""
    if sys.platform != "win32":
        return "só no Windows"
    from PIL import Image, ImageDraw, ImageFont

    imagem = Image.new("L", (300, 70), 255)
    ImageDraw.Draw(imagem).text((14, 14), "Cliente 4512", font=ImageFont.load_default(28), fill=0)
    linhas = _fila.submit(_pelo_windows, imagem).result(30)
    if linhas is None:
        return "este Windows não tem o leitor"
    return f"{_estado['lingua']}, leu {' '.join(texto for linha in linhas for texto, _ in linha)}"


def juntar(palavras: Palavras) -> list[Escrito]:
    """As palavras de uma linha, separadas onde há um vão: “Código” e “Cliente” podem estar na mesma altura."""
    trechos: list[Escrito] = []
    for texto, c in palavras:
        antes, a = trechos[-1] if trechos else ("", None)
        if a and c.x - a.direita <= max(a.altura, c.altura) * 0.9:
            y, base = min(a.y, c.y), max(a.base, c.base)
            trechos[-1] = (f"{antes} {texto}", Caixa(a.x, y, c.direita - a.x, base - y))
        else:
            trechos.append((texto, c))
    return trechos


def ler_imagem(imagem, ler: Callable = reconhecer) -> list[Escrito]:
    return [trecho for linha in ler(imagem) or [] for trecho in juntar(linha)]


def em(escritos: list[Escrito], x: float, y: float, folga: float = 6) -> str:
    """O que está escrito nesse ponto. O clique num botão desenhado costuma cair no texto ou bem perto dele."""
    perto = [
        (max(c.x - x, x - c.direita, 0) + max(c.y - y, y - c.base, 0), t)
        for t, c in escritos
        if c.x - folga * 3 <= x <= c.direita + folga * 3 and c.y - folga <= y <= c.base + folga
    ]
    return min(perto)[1] if perto else ""


def _cruzam(a: Caixa, b: Caixa) -> bool:
    return a.x < b.direita and b.x < a.direita and a.y < b.base and b.y < a.base


class Letras:
    """O que está desenhado em cada janela. Só lê de novo quando os campos mudam de lugar, ou quando pedem."""

    def __init__(self, mao, ler: Callable = reconhecer):
        self.mao, self.ler = mao, ler
        self.lidas: dict[str, tuple[tuple, list[Escrito]]] = {}
        self.de_perto: set[str] = set()  # janelas em que essa leitura já foi feita dos dois jeitos

    def da_janela(self, janela: dict, tela: Tela, de_novo: bool = False, de_perto: bool = False) -> list[Escrito]:
        """`de_perto` soma o que só aparece com a foto mais ampliada."""
        from .visao import da_janela as fotografar

        if not (b := janela.get("bounds")) or self.ler is reconhecer and _estado["falta"]:
            return []
        lugares = ((c.tipo, c.caixa.x - b["x"], c.caixa.y - b["y"], c.caixa.largura) for c in tela.campos if c.caixa)
        marca = (tela.titulo, tela.dentro, b["width"], b["height"], *lugares)
        antes = self.lidas.get(janela["id"])
        valem = antes and antes[0] == marca
        if de_novo or not valem or de_perto and janela["id"] not in self.de_perto:
            linhas = None
            with contextlib.suppress(ErroMao, OSError):
                imagem, onde = fotografar(self.mao, janela)
                linhas = self.ler(imagem, DE_PERTO) if de_perto else self.ler(imagem)
            if linhas is not None:
                dx, dy = onde["x"] - b["x"], onde["y"] - b["y"]
                trechos = [trecho for linha in linhas for trecho in juntar(linha)]
                escritos = [(t, Caixa(c.x + dx, c.y + dy, c.largura, c.altura)) for t, c in trechos]
                if de_perto and valem:
                    escritos = antes[1] + [(t, c) for t, c in escritos if not any(_cruzam(c, d) for _, d in antes[1])]
                antes = self.lidas[janela["id"]] = (marca, escritos)
                (self.de_perto.add if de_perto else self.de_perto.discard)(janela["id"])
            elif de_novo or not antes or antes[0][:4] != marca[:4]:
                return []  # sem guardar: da próxima vez pode dar. Na mesma tela, os nomes de antes continuam valendo
        return [(t, Caixa(c.x + b["x"], c.y + b["y"], c.largura, c.altura)) for t, c in antes[1]]

    def onde(self, janela: dict, tela: Tela, nome: str) -> Caixa | None:
        """Onde está escrito exatamente isso, se for num lugar só."""
        escritos = self.da_janela(janela, tela, de_novo=True)
        achados = [c for t, c in escritos if normalizar(t) and normalizar(t) == normalizar(nome)]
        return achados[0] if len(achados) == 1 else None
