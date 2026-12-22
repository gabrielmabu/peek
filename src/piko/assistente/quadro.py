"""Desenhos por cima da tela: círculos, setas e textos que não atrapalham o clique."""

from __future__ import annotations

import contextlib
import math
import os
import sys
import time

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

CORES = {
    "verde": "#C9F24D",
    "roxo": "#8E78FF",
    "vermelho": "#FF5A5F",
    "azul": "#3DA5FF",
    "amarelo": "#FFD166",
    "branco": "#FFFFFF",
}
SURGE = 0.35  # segundos até o desenho ficar completo


def da_tela(x: float, y: float) -> tuple[object, QPointF]:
    """Pixel físico -> (monitor, ponto lógico do Qt). Os dois só são iguais em escala de 100%."""
    telas = QGuiApplication.screens()
    for tela in telas:
        g, dpr = tela.geometry(), tela.devicePixelRatio()
        if g.x() <= x < g.x() + g.width() * dpr and g.y() <= y < g.y() + g.height() * dpr:
            return tela, QPointF(g.x() + (x - g.x()) / dpr, g.y() + (y - g.y()) / dpr)
    g = telas[0].geometry()
    return telas[0], QPointF(g.center())


class Lousa(QWidget):
    """Uma janela transparente por monitor. O mouse atravessa."""

    def __init__(self, tela):
        super().__init__()
        f = Qt.WindowType
        self.setWindowFlags(
            f.Tool
            | f.FramelessWindowHint
            | f.WindowStaysOnTopHint
            | f.WindowTransparentForInput
            | f.WindowDoesNotAcceptFocus
            | f.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Piko: desenho")
        self.tela = tela
        self.formas: list[dict] = []
        self.relogio = QTimer(self)
        self.relogio.timeout.connect(self._passar)

    def por(self, formas: list[dict], segundos: float) -> None:
        agora = time.monotonic()
        self.formas = [f for f in self.formas if f["ate"] > agora]
        self.formas += [{**f, "desde": agora, "ate": agora + segundos} for f in formas]
        self.setGeometry(self.tela.geometry())
        self.show()
        self.relogio.start(33)

    def limpar(self) -> None:
        self.formas = []
        self.hide()
        self.relogio.stop()

    def _passar(self) -> None:
        agora = time.monotonic()
        self.formas = [f for f in self.formas if f["ate"] > agora]
        if not self.formas:
            self.limpar()
            return
        animando = any(agora - f["desde"] < SURGE + 0.1 or f["tipo"] == "pulso" for f in self.formas)
        self.relogio.setInterval(33 if animando else 200)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(-self.geometry().topLeft())
        agora = time.monotonic()
        for f in self.formas:
            quanto = min(1.0, (agora - f["desde"]) / SURGE)
            _pintar(p, f, 1 - (1 - quanto) ** 3, QRectF(self.geometry()))


def _pintar(p: QPainter, f: dict, quanto: float, limite: QRectF) -> None:
    cor, pontos, tipo = QColor(CORES.get(f.get("cor", ""), CORES["verde"])), f["pontos"], f["tipo"]
    if tipo == "texto":
        fonte = QFont("Segoe UI", 12)
        fonte.setWeight(QFont.Weight.DemiBold)
        p.setFont(fonte)
        medida = QFontMetricsF(fonte)
        caixa = medida.boundingRect(QRectF(0, 0, 320, 900), int(Qt.TextFlag.TextWordWrap), f["texto"])
        fundo = QRectF(pontos[0], pontos[1], caixa.width() + 26, caixa.height() + 16)
        fundo.moveLeft(max(limite.left() + 8, min(fundo.left(), limite.right() - fundo.width() - 8)))
        fundo.moveTop(max(limite.top() + 8, min(fundo.top(), limite.bottom() - fundo.height() - 8)))
        p.setOpacity(quanto)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#17132B"))
        p.drawRoundedRect(fundo, 12, 12)
        p.setPen(cor)
        p.drawText(fundo.adjusted(13, 8, -12, -7), int(Qt.TextFlag.TextWordWrap), f["texto"])
        p.setOpacity(1)
        return
    if tipo == "pulso":
        raio = 8 + 26 * quanto
        cor.setAlphaF(1 - quanto * 0.85)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(cor, 5))
        p.drawEllipse(QPointF(*pontos), raio, raio)
        return
    caminho = QPainterPath()
    if tipo == "circulo":
        x, y, raio = pontos
        caixa = QRectF(x - raio, y - raio, raio * 2, raio * 2)
        caminho.arcMoveTo(caixa, 100)
        caminho.arcTo(caixa, 100, 360 * quanto)
    elif tipo == "caixa":
        x, y, largura, altura = pontos
        caminho.addRoundedRect(QRectF(x, y, largura, altura), 8, 8)
        cor.setAlphaF(quanto)
    else:
        x1, y1, x2, y2 = pontos
        fx, fy = x1 + (x2 - x1) * quanto, y1 + (y2 - y1) * quanto
        caminho.moveTo(x1, y1)
        caminho.lineTo(fx, fy)
        if tipo == "seta":
            angulo = math.atan2(y2 - y1, x2 - x1)
            for lado in (2.6, -2.6):
                caminho.moveTo(fx, fy)
                caminho.lineTo(fx + 18 * math.cos(angulo + lado), fy + 18 * math.sin(angulo + lado))
    p.setBrush(Qt.BrushStyle.NoBrush)
    ponta, uniao = Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
    p.setPen(QPen(QColor(23, 19, 43, 170), 9, Qt.PenStyle.SolidLine, ponta, uniao))
    p.drawPath(caminho)
    p.setPen(QPen(cor, 5, Qt.PenStyle.SolidLine, ponta, uniao))
    p.drawPath(caminho)


def _para_a_tela(ponto: QPointF, tela) -> tuple[float, float]:
    """O contrário de `da_tela`: ponto lógico do Qt -> pixel físico."""
    g, dpr = tela.geometry(), tela.devicePixelRatio()
    return g.x() + (ponto.x() - g.x()) * dpr, g.y() + (ponto.y() - g.y()) * dpr


class Mira(QWidget):
    """Cobre um monitor enquanto a pessoa mostra um lugar. O clique fica aqui: o programa embaixo não recebe nada."""

    escolheu = Signal(float, float)  # em pixels físicos
    desistiu = Signal()

    def __init__(self, tela, alvos: list[tuple[QRectF, str]]):
        super().__init__()
        f = Qt.WindowType
        self.setWindowFlags(f.Tool | f.FramelessWindowHint | f.WindowStaysOnTopHint | f.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Piko: mira")
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.tela, self.alvos = tela, alvos
        self.sob: tuple[QRectF, str] | None = None
        self.setGeometry(tela.geometry())

    def _alvo(self, ponto: QPointF) -> tuple[QRectF, str] | None:
        dentro = [(r.width() * r.height(), i) for i, (r, _) in enumerate(self.alvos) if r.contains(ponto)]
        return self.alvos[min(dentro)[1]] if dentro else None

    def mouseMoveEvent(self, e):
        novo = self._alvo(e.globalPosition())
        if novo is not self.sob:
            self.sob = novo
            self.update()

    def mousePressEvent(self, e):
        e.accept()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.escolheu.emit(*_para_a_tela(e.globalPosition(), self.tela))
        else:
            self.desistiu.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Um véu leve avisa que a tela está em outro modo. Totalmente transparente, o Windows deixaria o clique passar.
        p.fillRect(self.rect(), QColor(23, 19, 43, 46))
        if not self.sob:
            return
        caixa, nome = self.sob
        p.translate(-self.geometry().topLeft())
        p.setBrush(QColor(201, 242, 77, 50))
        p.setPen(QPen(QColor(CORES["verde"]), 3))
        p.drawRoundedRect(caixa.adjusted(-3, -3, 3, 3), 7, 7)
        if nome:
            ponto = [caixa.right() + 10, caixa.top() - 6]
            forma = {"tipo": "texto", "cor": "branco", "texto": nome[:60], "pontos": ponto}
            _pintar(p, forma, 1, QRectF(self.geometry()))


class Quadro(QObject):
    """Pode ser chamado de qualquer thread. Os pontos chegam em pixels físicos."""

    _mostrar = Signal(list, float)
    _limpar = Signal()
    vidro = Signal(bool)  # o mascote e o balão deixam o mouse passar
    voar = Signal(QPointF, float)  # onde o mascote deve pousar, e por quantos segundos

    def __init__(self):
        super().__init__()
        # Sem composição (alguns Linux), a janela transparente vira um tapume preto.
        self.disponivel = sys.platform != "linux" or bool(os.environ.get("PIKO_COMPOSITOR"))
        self.lousas: dict[str, Lousa] = {}
        self.miras: list[Mira] = []
        self._mostrar.connect(self._por)
        self._limpar.connect(lambda: [x.limpar() for x in self.lousas.values()])

    def mostrar(self, formas: list[dict], segundos: float = 20) -> None:
        self._mostrar.emit(formas, segundos)

    def pulso(self, x: float, y: float) -> None:
        self._mostrar.emit([{"tipo": "pulso", "pontos": [x, y], "cor": "verde", "texto": ""}], SURGE)

    def limpar(self) -> None:
        self._limpar.emit()

    def abrir_mira(self, alvos: list, escolheu, desistiu) -> None:
        """Só na thread da janela. `alvos` são (caixa em pixels físicos, nome)."""
        self.fechar_mira()
        logicos: dict[str, list[tuple[QRectF, str]]] = {}
        for caixa, nome in alvos:
            tela, canto = da_tela(caixa.x, caixa.y)
            dpr = tela.devicePixelRatio()
            logicos.setdefault(tela.name(), []).append(
                (QRectF(canto.x(), canto.y(), caixa.largura / dpr, caixa.altura / dpr), nome)
            )
        for tela in QGuiApplication.screens():
            mira = Mira(tela, logicos.get(tela.name(), []))
            mira.escolheu.connect(escolheu)
            mira.desistiu.connect(desistiu)
            mira.show()
            mira.raise_()
            self.miras.append(mira)

    def fechar_mira(self) -> None:
        for mira in self.miras:
            mira.hide()
            mira.deleteLater()
        self.miras = []

    @contextlib.contextmanager
    def caminho_livre(self):
        self.vidro.emit(True)
        try:
            yield
        finally:
            self.vidro.emit(False)

    def _por(self, formas: list, segundos: float) -> None:
        por_tela: dict[str, list[dict]] = {}
        for f in formas:
            tela, inicio = da_tela(f["pontos"][0], f["pontos"][1])
            dpr = tela.devicePixelRatio()
            resto = f["pontos"][2:]
            if f["tipo"] in ("seta", "linha"):
                fim = da_tela(*resto)[1]
                resto = [fim.x(), fim.y()]
            else:
                resto = [v / dpr for v in resto]
            if f.get("mascote"):
                self.voar.emit(inicio, segundos)
            por_tela.setdefault(tela.name(), []).append({**f, "pontos": [inicio.x(), inicio.y(), *resto]})
            if tela.name() not in self.lousas:
                self.lousas[tela.name()] = Lousa(tela)
        if self.disponivel:
            for nome, lista in por_tela.items():
                self.lousas[nome].por(lista, segundos)
