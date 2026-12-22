"""Dá nome aos campos que o programa não identifica.

Alguns ERPs desenham o rótulo direto na tela, e a acessibilidade não o vê.
A saída é olhar a tela uma vez: o Piqui tira uma foto, desenha um número em
cada campo e pergunta o nome. Depois disso não precisa mais de imagem.
"""

from __future__ import annotations

import base64
import io

from .tela import Tela


class SemImagem(Exception):
    pass


def numerar(foto: str, janela: dict, tela: Tela, escala: float = 1.0) -> bytes:
    """PNG da janela com o número de cada campo, na ordem de leitura."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise SemImagem('falta instalar: pip install "piqui-assistente[mapa]"') from None
    imagem = Image.open(foto).convert("RGB")
    desenho = ImageDraw.Draw(imagem)
    origem = janela["bounds"]
    fonte = ImageFont.load_default(size=max(12, round(14 * escala)))
    for numero, campo in enumerate(tela.campos, 1):
        if not campo.caixa:
            continue
        x = (campo.caixa.x - origem["x"]) * escala
        y = (campo.caixa.y - origem["y"]) * escala
        largura, altura = campo.caixa.largura * escala, campo.caixa.altura * escala
        desenho.rectangle([x, y, x + largura, y + altura], outline=(200, 0, 0), width=2)
        texto = str(numero)
        caixa = desenho.textbbox((0, 0), texto, font=fonte)
        lado, topo = caixa[2] - caixa[0] + 10, altura - 6
        # Número no canto direito: o esquerdo é onde fica o texto do campo.
        desenho.rectangle([x + largura - lado - 3, y + 3, x + largura - 3, y + 3 + topo], fill=(200, 0, 0))
        meio = (x + largura - lado / 2 - 3, y + altura / 2)
        desenho.text(meio, texto, fill="white", font=fonte, anchor="mm")
    saida = io.BytesIO()
    imagem.save(saida, "PNG")
    return saida.getvalue()


def em_base64(png: bytes) -> str:
    return base64.b64encode(png).decode()
