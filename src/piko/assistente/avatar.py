"""A janela flutuante: o mascote e o balão de fala.

Desenho do mascote: canvas "Mascote do assistente virtual", do Burgo. As
formas, cores e poses abaixo são as de lá. O corpo é um balão de fala e as
orelhas dizem o estado.
"""

from __future__ import annotations

import ctypes
import math
import sys
import time

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import combinados

COR, DETALHE, ESCURO = "#C9F24D", "#6A4DFF", "#17132B"
ESTADOS = ("repouso", "ouvindo", "pensando", "falando", "dormindo")
LADO = 132


def _curvas(inicio, *pontos, fechar=True) -> QPainterPath:
    p = QPainterPath(QPointF(*inicio))
    for i in range(0, len(pontos), 3):
        p.cubicTo(*(QPointF(*c) for c in pontos[i : i + 3]))
    if fechar:
        p.closeSubpath()
    return p


ORELHA = _curvas((-18, 14), (-36, -20), (-27, -55), (0, -70), (27, -55), (36, -20), (18, 14))
MIOLO = _curvas((-8, 4), (-18, -18), (-14, -40), (0, -51), (14, -40), (18, -18), (8, 4))
CORPO = _curvas(
    (120, 62), (166, 62), (198, 92), (198, 132), (198, 172), (166, 200), (122, 200),
    (108, 200), (96, 197), (86, 192), (76, 202), (62, 208), (46, 208),
    (56, 198), (58, 186), (54, 172), (46, 160), (42, 147), (42, 132), (42, 92), (74, 62), (120, 62),
)  # fmt: skip


def _arco(a, c, b) -> QPainterPath:
    p = QPainterPath(QPointF(*a))
    p.quadTo(QPointF(*c), QPointF(*b))
    return p


def desenhar(p: QPainter, estado: str, t: float, nivel: float, olhar=(0.0, 0.0)) -> None:
    """Desenha o mascote num quadro de 240 x 240."""
    balanco = math.sin(t * 1.8) * 3
    esquerda, direita, tamanho = {
        "repouso": (-36 + balanco, 36 - balanco, 1),
        "ouvindo": (-15 - nivel * 5, 15 + nivel * 5, 1 + nivel * 0.18),
        "pensando": (-14 + balanco, 66 + balanco * 2, 1),
        "falando": (-30 - nivel * 12, 30 + nivel * 12, 1),
        "dormindo": (-84, 84, 0.92),
    }[estado]
    piscando = t > 0 and (t % 3.7) < 0.13
    if estado == "pensando":
        olhar = (9, -11)
    respiro = {"dormindo": math.sin(t * 1.3) * 0.025, "falando": nivel * 0.03}.get(estado, math.sin(t * 2) * 0.012)
    inclina = {"pensando": 5, "ouvindo": math.sin(t * 1.5) * 3}.get(estado, 0)

    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.save()
    p.translate(120, 190)
    p.rotate(inclina)
    p.translate(-120, -190)
    p.translate(120, 200)
    p.scale(1 - respiro * 0.6, 1 + respiro)
    p.translate(-120, -200)
    p.setPen(Qt.PenStyle.NoPen)
    for x, giro in ((82, esquerda), (158, direita)):
        p.save()
        p.translate(x, 84)
        p.rotate(giro)
        p.scale(tamanho, tamanho)
        p.fillPath(ORELHA, QColor(COR))
        p.fillPath(MIOLO, QColor(DETALHE))
        p.restore()
    p.fillPath(CORPO, QColor(COR))

    traco = QPen(QColor(ESCURO), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    if estado == "dormindo":
        p.setPen(traco)
        p.drawPath(_arco((81, 129), (93, 139), (105, 129)))
        p.drawPath(_arco((135, 129), (147, 139), (159, 129)))
        p.drawPath(_arco((114, 160), (120, 164), (126, 160)))
    else:
        p.save()
        p.translate(*olhar)
        altura = 2 if piscando else 17 if estado == "ouvindo" else 14
        for x in (93, 147):
            p.setBrush(QColor(ESCURO))
            p.drawEllipse(QPointF(x, 128), 11, altura)
            if not piscando:
                p.setBrush(QColor("white"))
                p.drawEllipse(QPointF(x + 4, 122), 3.6, 3.6)
        p.restore()
        if estado == "falando":
            p.setBrush(QColor(ESCURO))
            p.drawEllipse(QPointF(120, 162), 13, 3 + nivel * 13)
        else:
            p.setPen(traco)
            pensa = estado == "pensando"
            p.drawPath(
                _arco((112, 161), (121, 159.5), (130, 158)) if pensa else _arco((107, 156), (120, 169), (133, 156))
            )
    p.restore()


def nao_roubar_foco(janela: QWidget) -> None:
    """No Windows, garante que clicar no Piko não tire o cursor do programa em uso."""
    if sys.platform != "win32":
        return
    u = ctypes.windll.user32
    u.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    alca = int(janela.winId())
    # WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
    u.SetWindowLongPtrW(alca, -20, u.GetWindowLongPtrW(alca, -20) | 0x08000000 | 0x80 | 0x8)


def atravessar(janela: QWidget, sim: bool) -> None:
    """Liga ou desliga a passagem do mouse pela janela, para o Piko não clicar nele mesmo."""
    if not janela.isVisible() and (sim or sys.platform != "win32" or not janela.internalWinId()):
        return  # a que se escondeu no meio tem de voltar a segurar o mouse, para quando aparecer
    if sys.platform == "win32":
        u, alca = ctypes.windll.user32, int(janela.winId())
        estilo = u.GetWindowLongPtrW(alca, -20)
        u.SetWindowLongPtrW(alca, -20, estilo | 0x20 if sim else estilo & ~0x20)  # WS_EX_TRANSPARENT
        # O Windows pode guardar o estilo antigo até este aviso.
        u.SetWindowPos(ctypes.c_void_p(alca), None, 0, 0, 0, 0, 0x37)  # só SWP_FRAMECHANGED: não move nem ativa
    else:
        janela.setWindowFlag(Qt.WindowType.WindowTransparentForInput, sim)
        janela.show()


def _flutuar(janela: QWidget, com_foco: bool = False) -> None:
    f = Qt.WindowType
    marcas = f.Tool | f.FramelessWindowHint | f.WindowStaysOnTopHint | f.NoDropShadowWindowHint
    if not com_foco:
        marcas |= f.WindowDoesNotAcceptFocus
    janela.setWindowFlags(marcas)
    janela.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    janela.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


class Retrato(QWidget):
    """O mascote parado, para usar dentro de outra janela."""

    def __init__(self, lado: int, estado: str = "ouvindo"):
        super().__init__()
        self.estado = estado
        self.setFixedSize(lado, lado)

    def paintEvent(self, _):
        p = QPainter(self)
        p.scale(self.width() / 240, self.height() / 240)
        desenhar(p, self.estado, 0, 0.3)


class Avatar(QWidget):
    tocado = Signal()
    menu = Signal(QPoint)
    mudou_de_lugar = Signal()

    def __init__(self):
        super().__init__()
        _flutuar(self)
        self.setWindowTitle("Piko")
        self.setFixedSize(LADO, LADO + 16)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("Toque para ligar ou desligar o microfone. Botão direito abre o menu.")
        self.estado, self.nivel, self.alvo = "dormindo", 0.0, 0.0
        self.inicio = time.monotonic()
        self.pego: QPoint | None = None
        self.arrastou = False
        self.casa: QPoint | None = None
        self.voo = QPropertyAnimation(self, b"pos", self)
        self.voo.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.voo.setDuration(520)
        self.voo.valueChanged.connect(lambda _: self.mudou_de_lugar.emit())
        self.volta = QTimer(self, singleShot=True)
        self.volta.timeout.connect(self.voltar)
        self.relogio = QTimer(self)
        self.relogio.timeout.connect(self._animar)
        self.relogio.start(33)

    def showEvent(self, evento):
        super().showEvent(evento)
        nao_roubar_foco(self)

    def mudar(self, estado: str) -> None:
        self.estado = estado
        self.relogio.setInterval(66 if estado in ("dormindo", "repouso") else 33)

    def voar(self, alvo: QPointF, segundos: float) -> None:
        """Pousa perto do ponto, sem cobrir, e volta para casa sozinho."""
        tela = (QGuiApplication.screenAt(alvo.toPoint()) or QGuiApplication.primaryScreen()).availableGeometry()
        if self.casa is None:
            self.casa = self.pos()
        x = alvo.x() - self.width() - 14
        if x < tela.left():
            x = alvo.x() + 24
        y = max(tela.top(), min(alvo.y() + 4, tela.bottom() - self.height()))
        self._ir(QPoint(round(x), round(y)))
        self.volta.start(int(segundos * 1000))

    def voltar(self) -> None:
        if self.casa is not None and self.pego is None:
            self._ir(self.casa)
            self.casa = None

    def _ir(self, destino: QPoint) -> None:
        self.voo.stop()
        self.voo.setStartValue(self.pos())
        self.voo.setEndValue(destino)
        self.voo.start()

    def ouvir_nivel(self, nivel: float) -> None:
        self.alvo = nivel

    def _animar(self) -> None:
        self.nivel += (self.alvo - self.nivel) * 0.4
        self.update()

    def paintEvent(self, _):
        t = time.monotonic() - self.inicio
        bob = 0 if self.estado == "dormindo" else math.sin(t * 2) * 4
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(13, 10, 27, 70))
        largura = 62 * (1 + bob / 30)
        p.drawEllipse(QRectF((LADO - largura) / 2, LADO + 2, largura, 8))
        p.translate(0, 4 + bob)
        p.scale(LADO / 240, LADO / 240)
        cursor = QCursor.pos() - self.mapToGlobal(QPoint(LADO // 2, LADO // 2))
        olhar = (max(-9, min(9, cursor.x() / 40)), max(-8, min(8, cursor.y() / 40)))
        desenhar(p, self.estado, t, self.nivel, olhar)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.pego = e.globalPosition().toPoint() - self.pos()
            self.arrastou = False
        elif e.button() == Qt.MouseButton.RightButton:
            self.menu.emit(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self.pego is None:
            return
        destino = e.globalPosition().toPoint() - self.pego
        if (destino - self.pos()).manhattanLength() > 6:
            self.arrastou = True
        if self.arrastou:
            self.voo.stop()
            self.volta.stop()
            self.casa = None  # onde a pessoa largar é a nova casa
            self.move(destino)
            self.mudou_de_lugar.emit()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.pego is not None:
            self.pego = None
            if not self.arrastou:
                self.tocado.emit()


ESTILO = f"""
#cartao {{ background: {ESCURO}; border-radius: 18px; }}
QLabel {{ color: white; font-size: 14px; }}
#fraco {{ color: #C6C0E3; font-size: 13px; }}
#titulo {{ font-size: 15px; font-weight: 600; }}
QPushButton {{ border: 0; border-radius: 16px; min-height: 32px; padding: 0 18px; font-size: 14px;
  font-weight: 600; background: #2E2750; color: white; }}
QPushButton#sim {{ background: {COR}; color: {ESCURO}; }}
QPushButton:hover {{ background: #40366E; }}
QPushButton#sim:hover {{ background: #DDFB7E; }}
QPushButton#sempre {{ background: transparent; border: 1px solid #6A5FA8; min-height: 30px; }}
QPushButton#sempre:hover {{ background: #40366E; }}
QLineEdit {{ background: #2E2750; color: white; border: 0; border-radius: 12px; padding: 8px 12px;
  font-size: 14px; }}
"""


class Balao(QWidget):
    """Mostra o que ele ouviu, a resposta e o cartão de autorização."""

    respondido = Signal(str)  # sim, nao ou sempre

    def __init__(self):
        super().__init__()
        _flutuar(self)
        self.setWindowTitle("Piko: balão")
        self.setFixedWidth(340)
        self.setStyleSheet(ESTILO)
        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 0, 0, 0)
        cartao = QFrame(objectName="cartao")
        fora.addWidget(cartao)
        self.dentro = QVBoxLayout(cartao)
        self.dentro.setContentsMargins(18, 14, 18, 14)
        self.dentro.setSpacing(8)
        self.recado = QLabel(objectName="fraco", wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        self.dentro.addWidget(self.recado)
        self.ouvido = QLabel(objectName="fraco", wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        self.texto = QLabel(wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        self.dentro.addWidget(self.ouvido)
        self.dentro.addWidget(self.texto)
        self.grade = QWidget()
        self.linhas = QGridLayout(self.grade)
        self.linhas.setContentsMargins(0, 0, 0, 0)
        self.linhas.setColumnStretch(1, 1)
        self.dentro.addWidget(self.grade)
        self.botoes = QWidget()
        fila = QGridLayout(self.botoes)
        fila.setContentsMargins(0, 4, 0, 0)
        nao, sim = QPushButton("Não"), QPushButton("Sim, pode", objectName="sim")
        self.nao, self.sim = nao, sim
        self.sempre = QPushButton(objectName="sempre")
        for i, (botao, valor) in enumerate(((nao, "nao"), (sim, "sim"), (self.sempre, "sempre"))):
            botao.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            botao.clicked.connect(lambda _=False, v=valor: self.respondido.emit(v))
            fila.addWidget(botao, i // 2, i % 2, 1, 2 if i == 2 else 1)
        self.dentro.addWidget(self.botoes)
        self.dica = QLabel(objectName="fraco", alignment=Qt.AlignmentFlag.AlignCenter)
        self.dentro.addWidget(self.dica)
        self.perguntando = False
        self.qual = ""  # o nome do cartão aberto. Cada um tem o seu
        self.detalhes: list[tuple[str, str]] = []
        self.folga = 0  # espaço para a caixa de resposta, entre ele e o mascote
        self.some = QTimer(self, singleShot=True)
        self.some.timeout.connect(self.hide)
        self._cartao(False)

    def showEvent(self, evento):
        super().showEvent(evento)
        nao_roubar_foco(self)

    def _cartao(self, mostrar: bool) -> None:
        self.perguntando = mostrar
        self.grade.setVisible(mostrar)
        self.botoes.setVisible(mostrar)
        self.dica.hide()
        self.recado.hide()

    def mostrar(self, ouvido: str | None = None, texto: str | None = None, segundos: float = 0) -> None:
        if self.perguntando:
            return  # o cartão não some por baixo de outra mensagem
        if ouvido is not None:
            self.ouvido.setText(ouvido)
        if texto is not None:
            self.texto.setText(texto)
        self.ouvido.setVisible(bool(self.ouvido.text()))
        self.texto.setVisible(bool(self.texto.text()))
        self._abrir()
        self.some.stop()
        if segundos:
            self.some.start(int(segundos * 1000))

    def perguntar(
        self,
        titulo: str,
        detalhes: list[tuple[str, str]],
        sempre: str = "",
        dica: str = "",
        botoes: tuple[str, str] = ("Não", "Sim, pode"),
    ) -> None:
        self.some.stop()
        self.qual = f"cartao-{int(self.qual[7:] or 0) + 1}"
        self.nao.setText(botoes[0])
        self.sim.setText(botoes[1])
        proprios = {
            "abrir": "Sempre abrir", "site": "Sempre abrir este site", "ler": "Sempre nesta pasta",
            "corrigir": "Corrigir e me ensinar", "perguntar": "Perguntar todos os valores", **combinados.BOTOES,
        }  # fmt: skip
        self.sempre.setText(proprios.get(sempre.split(" ")[0]) or f"Sempre no {sempre}")
        self.sempre.setVisible(bool(sempre))
        self.ouvido.hide()
        self.texto.setText(titulo)
        self.texto.show()
        self._cartao(True)
        self.dica.setText(dica)
        self.dica.setVisible(bool(dica))
        self.detalhar(detalhes)

    def lembrar(self, texto: str) -> None:
        """Um recado em cima do cartão, que continua aberto. Embaixo, os botões subiriam, e quem ia tocar em “Não”
        acertaria o “Sempre”."""
        self.recado.setText(texto)
        self.recado.show()
        self._abrir()

    def detalhar(self, detalhes: list[tuple[str, str]]) -> None:
        """Troca as linhas do cartão. Enquanto a pessoa ensina, elas vão chegando uma a uma."""
        self.grade.hide()  # com ela à vista, o Qt só contaria as linhas novas depois, e o cartão sairia cortado
        while self.linhas.count():
            item = self.linhas.takeAt(0).widget()
            item.hide()
            item.deleteLater()
        for i, (nome, valor) in enumerate(detalhes):
            a = QLabel(nome, objectName="fraco", textFormat=Qt.TextFormat.PlainText)
            valor = str(valor) if len(str(valor)) <= 160 else f"{str(valor)[:159]}…"
            b = QLabel(valor, wordWrap=True, textFormat=Qt.TextFormat.PlainText)
            self.linhas.addWidget(a, i, 0, Qt.AlignmentFlag.AlignTop)
            self.linhas.addWidget(b, i, 1)
        self.detalhes = [(nome, str(valor)) for nome, valor in detalhes]
        self.grade.setVisible(bool(detalhes))
        self._abrir()

    def cartao(self) -> dict | None:
        """O cartão aberto, para mostrar em outro lugar."""
        if not self.perguntando:
            return None
        botoes = [["nao", self.nao.text()], ["sim", self.sim.text()]]
        if self.sempre.isVisibleTo(self):
            botoes.append(["sempre", self.sempre.text()])
        detalhes = [[nome, valor] for nome, valor in self.detalhes]
        return {"qual": self.qual, "titulo": self.texto.text(), "detalhes": detalhes, "botoes": botoes}

    def fechar_pergunta(self) -> None:
        self._cartao(False)
        self.hide()

    def _abrir(self) -> None:
        # O Qt guarda a altura antiga até a próxima volta: sem isto, o texto de duas linhas aparecia cortado.
        for layout in (self.dentro, self.layout()):
            layout.invalidate()
            layout.activate()
        altura = self.layout().totalHeightForWidth(self.width())
        self.setFixedHeight(max(44, altura if altura > 0 else self.sizeHint().height()))
        self.show()
        self.acompanhar()

    def acompanhar(self, avatar: QWidget | None = None) -> None:
        """Fica acima do mascote, sem sair da tela."""
        self.avatar = avatar or getattr(self, "avatar", None)
        if self.avatar:
            perto_do_mascote(self, self.avatar, self.folga)


def perto_do_mascote(janela: QWidget, avatar: QWidget, folga: int = 0) -> None:
    a = avatar.frameGeometry()
    tela = (QGuiApplication.screenAt(a.center()) or QGuiApplication.primaryScreen()).availableGeometry()
    x = max(tela.left() + 8, min(a.center().x() - janela.width() // 2, tela.right() - janela.width() - 8))
    y = a.top() - janela.height() - 6 - folga
    # Quando o mascote está apontando algo, o balão desce para não cobrir o que ele mostra.
    if y < tela.top() + 8 or getattr(avatar, "casa", None) is not None:
        y = a.bottom() + 6
        if y + janela.height() > tela.bottom():
            # Nem embaixo cabe: vai para o lado, sem tapar o mascote.
            y = max(tela.top() + 8, tela.bottom() - janela.height() - 8)
            esquerda = a.left() - janela.width() - 10
            x = esquerda if esquerda >= tela.left() + 8 else min(a.right() + 10, tela.right() - janela.width() - 8)
    janela.move(x, y)


class Escrever(QWidget):
    """Caixinha para digitar o pedido em vez de falar. Esta aceita foco."""

    enviado = Signal(str)
    digitou = Signal()
    fechou = Signal()

    def __init__(self):
        super().__init__()
        _flutuar(self, com_foco=True)
        self.setWindowTitle("Piko: escrever")
        self.setStyleSheet(ESTILO)
        self.setFixedSize(340, 60)
        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 0, 0, 0)
        cartao = QFrame(objectName="cartao")
        fora.addWidget(cartao)
        dentro = QVBoxLayout(cartao)
        dentro.setContentsMargins(10, 10, 10, 10)
        self.linha = QLineEdit()
        self.linha.returnPressed.connect(self._enviar)
        self.linha.textEdited.connect(lambda _: self.digitou.emit())
        dentro.addWidget(self.linha)

    def abrir(self, avatar: QWidget, ouvindo: bool = False, exemplo: str = "", focar: bool = True) -> None:
        """Sem `focar`, só aparece: o cursor continua no programa da pessoa até ela clicar aqui."""
        padrao = "Fale, ou escreva e aperte Enter" if ouvindo else "Escreva o pedido e aperte Enter"
        self.linha.setPlaceholderText(exemplo or padrao)
        a = avatar.frameGeometry()
        tela = (QGuiApplication.screenAt(a.center()) or QGuiApplication.primaryScreen()).availableGeometry()
        x = max(tela.left() + 8, min(a.center().x() - 170, tela.right() - 348))
        self.move(x, max(tela.top() + 8, a.top() - 66))
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, not focar)
        self.show()
        if focar:
            self.activateWindow()
            self.linha.setFocus()

    def _enviar(self) -> None:
        texto = self.linha.text().strip()
        self.linha.clear()
        self.hide()
        if texto:
            self.enviado.emit(texto)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.hide()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.fechou.emit()
