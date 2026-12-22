"""Gera instalador/piqui.ico a partir do desenho do mascote."""

import io
import os
import sys
from pathlib import Path

AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI.parent / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PIL import Image  # noqa: E402
from PySide6.QtCore import QBuffer, QIODevice, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402

app = QGuiApplication([])
from piqui.assistente.avatar import desenhar  # noqa: E402


def figura(lado: int) -> Image.Image:
    imagem = QImage(lado, lado, QImage.Format.Format_ARGB32)
    imagem.fill(Qt.GlobalColor.transparent)
    p = QPainter(imagem)
    # O desenho ocupa de 40 a 200 na largura e de 12 a 208 na altura; o corte aproveita o ícone todo.
    p.scale(lado / 200, lado / 200)
    p.translate(-20, -10)
    desenhar(p, "ouvindo", 0, 0.2)
    p.end()
    saida = QBuffer()
    saida.open(QIODevice.OpenModeFlag.WriteOnly)
    imagem.save(saida, "PNG")
    return Image.open(io.BytesIO(bytes(saida.data()))).convert("RGBA")


tamanhos = [16, 20, 24, 32, 40, 48, 64, 128, 256]
figuras = [figura(t) for t in tamanhos]
figuras[-1].save(AQUI / "piqui.ico", sizes=[(t, t) for t in tamanhos], append_images=figuras[:-1])
figura(512).save(AQUI.parent / "docs" / "imagens" / "icone.png")
print("ok")
