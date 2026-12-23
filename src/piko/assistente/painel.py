"""A lista dos passos na tela.

Enquanto a pessoa ensina, cada coisa que ela faz aparece aqui com o nome que ele entendeu. Dá para ver na hora o que
ficou guardado, apagar o que saiu errado e dar nome a um passo. Enquanto ele repete, a mesma lista mostra em que ponto
está e onde parou. E numa atividade a que ela deu nome, mostra o que ela pediu e o que ele fez.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..licoes import Passo, etapas
from .avatar import COR, DETALHE, ESCURO, _flutuar, nao_roubar_foco, perto_do_mascote
from .ensino import muda, pode_mudar

LARGURA = 360
ALTURA = 0.56  # da tela, no máximo. O resto rola
ESTILO = f"""
#cartao {{ background: {ESCURO}; border-radius: 18px; }}
QLabel {{ color: white; font-size: 14px; }}
#fraco {{ color: #C6C0E3; font-size: 13px; }}
#nome {{ font-size: 16px; font-weight: 600; }}
#numero {{ background: #2E2750; color: #C6C0E3; border-radius: 11px; font-size: 12px; font-weight: 600; }}
#numero[estado="agora"] {{ background: {DETALHE}; color: white; }}
#numero[estado="pronto"] {{ background: {COR}; color: {ESCURO}; }}
#numero[estado="parou"] {{ background: #FF8A65; color: {ESCURO}; }}
QScrollArea, #lista {{ background: transparent; border: 0; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #51478A; border-radius: 4px; min-height: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QPushButton {{ border: 0; border-radius: 16px; min-height: 32px; padding: 0 14px; font-size: 14px; font-weight: 600;
  background: #2E2750; color: white; }}
QPushButton:hover {{ background: #40366E; }}
QPushButton#sim {{ background: {COR}; color: {ESCURO}; }}
QPushButton#sim:hover {{ background: #DDFB7E; }}
QPushButton#titulo {{ background: transparent; text-align: left; padding: 0; min-height: 22px; border-radius: 4px; }}
QPushButton#titulo:hover {{ color: {COR}; }}
QPushButton#tirar {{ background: transparent; color: #8E86B8; min-height: 20px; min-width: 20px; max-width: 20px;
  padding: 0; font-size: 15px; font-weight: 400; border-radius: 10px; }}
QPushButton#tirar:hover {{ background: #40366E; color: white; }}
QPushButton#troca {{ background: transparent; border: 1px solid #6A5FA8; color: #C6C0E3; border-radius: 10px;
  min-height: 20px; padding: 0 8px; font-size: 12px; font-weight: 400; }}
QPushButton#troca:hover {{ background: #40366E; color: white; }}
"""
SO_MOSTRAM = ("repetindo", "fazendo")  # nestes, a lista não se edita
VAZIO = "Faça a tarefa do seu jeito. Cada coisa que você fizer aparece aqui."
SEM_ETAPAS = "Peça a primeira coisa. Cada pedido vira uma etapa aqui."
SE_FALAR = "Pode falar enquanto faz: “próximo passo, abrir o relatório”."


class Painel(QWidget):
    respondeu = Signal(str)  # sim ou nao
    pediu_passo = Signal()  # o que ela fizer agora é outra etapa
    apagou = Signal(list)  # as posições dos passos
    nomeou = Signal(int)  # a etapa a que ela quer dar outro nome, a partir de zero. -1: a tarefa
    trocou = Signal(int)  # o passo que era “sempre isto” e passa a “muda a cada vez”, ou o contrário

    def __init__(self):
        super().__init__()
        _flutuar(self)
        self.setWindowTitle("Piko: passos")
        self.setFixedWidth(LARGURA)
        self.setStyleSheet(ESTILO)
        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 0, 0, 0)
        cartao = QFrame(objectName="cartao")
        fora.addWidget(cartao)
        self.dentro = QVBoxLayout(cartao)
        self.dentro.setContentsMargins(18, 14, 14, 14)
        self.dentro.setSpacing(6)
        self.modo = ""  # ensinando, conferindo, repetindo, fazendo ou vazio
        self.qual = ""  # cada vez que ele abre tem um nome: um toque atrasado no celular não vale para a seguinte
        self.cabeca = QLabel(objectName="fraco")
        self.nome = QPushButton(objectName="titulo")
        self.nome.setStyleSheet("font-size: 16px;")
        self.nome.clicked.connect(lambda: self.nomeou.emit(-1))
        self.dentro.addWidget(self.cabeca)
        self.dentro.addWidget(self.nome)
        self.rolagem = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rolagem.viewport().setAutoFillBackground(False)
        self.dentro.addWidget(self.rolagem)
        self.recado = QLabel(objectName="fraco", wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        self.dentro.addWidget(self.recado)
        fila = QHBoxLayout()
        fila.setContentsMargins(0, 6, 0, 0)
        fila.setSpacing(8)
        self.novo, self.nao, self.sim = QPushButton("Novo passo"), QPushButton(), QPushButton(objectName="sim")
        self.novo.clicked.connect(self.pediu_passo)
        self.nao.clicked.connect(lambda: self.respondeu.emit("nao"))
        self.sim.clicked.connect(lambda: self.respondeu.emit("sim"))
        fila.addWidget(self.novo)
        fila.addStretch()
        fila.addWidget(self.nao)
        fila.addWidget(self.sim)
        self.dentro.addLayout(fila)
        for botao in (self.nome, self.novo, self.nao, self.sim):
            botao.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.passos: list[Passo] = []
        self.numeros: list[tuple[QLabel, list[int]]] = []  # o número de cada etapa e os passos dela
        self.vai_ser: str | None = None  # o nome da etapa que ainda não começou
        self.folga = 0  # espaço para a caixa de escrever, entre ele e o mascote
        self.pego: QPoint | None = None  # a pessoa está arrastando a lista
        self.arrastou = False  # e a lista fica onde ela largar, até fechar

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        nao_roubar_foco(self)

    # --- os quatro usos ---

    def ensinar(self, nome: str, ouvindo: bool) -> None:
        self._abrir_em("ensinando", "Ensinando", nome, SE_FALAR if ouvindo else "")
        self._botoes("Novo passo", "Cancelar", "Pronto")
        self.atualizar([], None)

    def conferir(self, nome: str, passos: Sequence[Passo], avisos: Sequence[str]) -> None:
        recado = "\n".join(("Toque num nome para trocar.", *(f"Atenção: {a}" for a in avisos)))
        self._abrir_em("conferindo", "Aprendi assim. Guardo?", nome, recado)
        self._botoes("", "Não guardar", "Guardar")
        self.atualizar(passos, None)

    def repetir(self, nome: str, passos: Sequence[Passo]) -> None:
        self._abrir_em("repetindo", "Fazendo como você ensinou", nome, "")
        self._botoes("", "Parar", "")
        self.atualizar(passos, None)

    def fazer(self, nome: str, passos: Sequence[Passo], estados: Sequence[str]) -> None:
        """A atividade que ela vai pedindo aos poucos. `estados`: um por etapa, como em `andar`."""
        if self.modo != "fazendo":
            self._abrir_em("fazendo", "Atividade", nome, "")
            self._botoes("", "Fechar", "")
        self.chamar(nome)
        self.atualizar(passos, None)
        self._marcar(estados)

    def parar(self, recado: str) -> None:
        """Ele parou no meio. A lista mostra onde, e dali dá para seguir."""
        self.dizer(recado)
        self._botoes("", "Fechar", "Continuar")

    def _abrir_em(self, modo: str, cabeca: str, nome: str, recado: str) -> None:
        self.modo, self.qual = modo, f"passos-{int(self.qual[7:] or 0) + 1}"
        self.rolagem.verticalScrollBar().setValue(0)
        self.cabeca.setText(cabeca)
        self.chamar(nome)
        self.nome.setEnabled(modo != "repetindo")
        self.dizer(recado)

    def _botoes(self, novo: str, nao: str, sim: str) -> None:
        for botao, texto in ((self.novo, novo), (self.nao, nao), (self.sim, sim)):
            botao.setText(texto)
            botao.setVisible(bool(texto))

    def chamar(self, nome: str) -> None:
        letra = self.nome.fontMetrics()
        self.nome.setText(letra.elidedText(nome, Qt.TextElideMode.ElideRight, LARGURA - 50))
        self.nome.setToolTip(nome)

    def dizer(self, recado: str) -> None:
        self.recado.setText(recado)
        self.recado.setVisible(bool(recado))
        if self.isVisible():
            self._ajustar()

    def fechar(self) -> None:
        self.modo, self.arrastou = "", False
        self.hide()

    def mousePressEvent(self, e) -> None:
        self.pego = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e) -> None:
        if self.pego is not None:
            self.arrastou = True
            self.move(e.globalPosition().toPoint() - self.pego)

    def mouseReleaseEvent(self, e) -> None:
        self.pego = None

    # --- a lista ---

    def atualizar(self, passos: Sequence[Passo], vai_ser: str | None) -> None:
        """Troca a lista toda. `vai_ser`: a etapa que ela já anunciou e ainda não fez."""
        chegou = len(passos) > len(self.passos) or bool(vai_ser) and vai_ser != self.vai_ser
        self.passos, self.vai_ser, self.numeros = list(passos), vai_ser, []
        altura = self.rolagem.verticalScrollBar().value()
        lista = QWidget(objectName="lista")
        linhas = QVBoxLayout(lista)
        linhas.setContentsMargins(0, 6, 6, 4)
        linhas.setSpacing(10)
        juntos = etapas(self.passos)
        for n, (titulo, quais) in enumerate(juntos):
            linhas.addWidget(self._etapa(n, titulo, quais))
        if vai_ser:
            linhas.addWidget(self._etapa(len(juntos), vai_ser, [], "Faça agora, que eu anoto."))
        elif not juntos:
            linhas.addWidget(self._fraco(SEM_ETAPAS if self.modo == "fazendo" else VAZIO))
        linhas.addStretch()
        self.rolagem.setWidget(lista)
        self._ajustar()
        self.show()
        fim = self.modo in ("ensinando", "fazendo") and chegou
        # A barra só sabe o tamanho novo na próxima volta do Qt.
        QTimer.singleShot(0, self, lambda: self._rolar(None if fim else altura))

    def _rolar(self, ate: int | None) -> None:
        barra = self.rolagem.verticalScrollBar()
        barra.setValue(barra.maximum() if ate is None else ate)

    def _etapa(self, n: int, titulo: str, quais: list[int], recado: str = "") -> QWidget:
        caixa = QWidget()
        grade = QGridLayout(caixa)
        grade.setContentsMargins(0, 0, 0, 0)
        grade.setHorizontalSpacing(10)
        grade.setVerticalSpacing(3)
        grade.setColumnStretch(1, 1)
        numero = QLabel(str(n + 1), objectName="numero", alignment=Qt.AlignmentFlag.AlignCenter)
        numero.setFixedSize(22, 22)
        self.numeros.append((numero, quais))
        grade.addWidget(numero, 0, 0, Qt.AlignmentFlag.AlignTop)
        if self.modo in SO_MOSTRAM or not quais:
            grade.addWidget(QLabel(titulo, wordWrap=True), 0, 1, 1, 2)
        else:
            nome = QPushButton(objectName="titulo", toolTip=f"{titulo}\nToque para trocar o nome")
            nome.setText(nome.fontMetrics().elidedText(titulo, Qt.TextElideMode.ElideRight, LARGURA - 104))
            nome.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            nome.clicked.connect(lambda: self.nomeou.emit(n))
            grade.addWidget(nome, 0, 1)
            grade.addWidget(self._tirar(quais, "Apagar este passo inteiro"), 0, 2)
        linha = 1
        no_login = [i for i in quais if self.passos[i].entrar]
        if no_login:  # quem entra é ela: não interessa em que campo escreve
            grade.addWidget(self._fraco("o login é com você"), linha, 1)
            linha += 1
        for i in quais:
            p = self.passos[i]
            if i in no_login or self._dispensa(titulo, p) or not p.descrever():
                continue
            grade.addLayout(self._linha(i, p), linha, 1)
            if self.modo not in SO_MOSTRAM and len(quais) > 1:
                grade.addWidget(self._tirar([i], "Apagar isto"), linha, 2, Qt.AlignmentFlag.AlignTop)
            linha += 1
        if recado:
            grade.addWidget(self._fraco(recado), linha, 1, 1, 2)
        return caixa

    def _linha(self, i: int, p: Passo) -> QHBoxLayout:
        dito = p.descrever_agora() if self.modo == "ensinando" else p.descrever()
        if p.acao == "abrir" and "*" in p.arquivo:
            dito = "o arquivo que acabou de chegar, mesmo com outro número no nome"
        fila = QHBoxLayout()
        fila.setSpacing(8)
        texto = self._fraco(dito if len(dito) <= 160 else f"{dito[:159]}…")
        texto.setToolTip(dito)
        fila.addWidget(texto, 1)
        if self.modo == "conferindo" and pode_mudar(p):
            fila.addWidget(self._troca(i, p), 0, Qt.AlignmentFlag.AlignTop)
        return fila

    @staticmethod
    def _fraco(texto: str) -> QLabel:
        rotulo = QLabel(texto, objectName="fraco", wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        rotulo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        return rotulo

    @staticmethod
    def _dispensa(titulo: str, p: Passo) -> bool:
        """“Abrir o Chrome” já diz tudo no nome da etapa."""
        return p.acao == "abrir" and p.alvo in titulo and "*" not in p.arquivo

    def _tirar(self, quais: list[int], dica: str) -> QPushButton:
        botao = QPushButton("×", objectName="tirar", toolTip=dica)
        botao.setAccessibleName(dica)
        botao.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        botao.clicked.connect(lambda: self.apagou.emit(quais))
        return botao

    def _troca(self, i: int, p: Passo) -> QPushButton:
        texto, dica = (
            ("Fixar", "Usar sempre o valor da aula") if muda(p) else ("Perguntar", "O valor é outro a cada vez")
        )
        botao = QPushButton(texto, objectName="troca", toolTip=dica)
        botao.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        botao.clicked.connect(lambda: self.trocou.emit(i))
        return botao

    # --- em que ponto está ---

    def andar(self, i: int, estado: str) -> None:
        """`estado` do passo i: agora ou parou. As etapas de antes estão prontas. Pronto: todas."""
        self._marcar(
            "pronto" if estado == "pronto" or quais and quais[-1] < i else estado if i in quais else ""
            for _, quais in self.numeros
        )

    def _marcar(self, estados: Iterable[str]) -> None:
        for (numero, _), qual in zip(self.numeros, estados, strict=False):
            if numero.property("estado") != qual:
                numero.setProperty("estado", qual)
                numero.style().unpolish(numero)
                numero.style().polish(numero)
            if qual in ("agora", "parou"):
                self.rolagem.ensureWidgetVisible(numero, 0, 60)

    # --- tamanho e lugar ---

    def _ajustar(self) -> None:
        lista = self.rolagem.widget()
        if not lista:
            return
        largura = LARGURA - 18 - 14
        lista.ensurePolished()
        lista.layout().invalidate()
        precisa = lista.layout().totalHeightForWidth(largura)
        tela = (
            QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
        ).availableGeometry()
        self.rolagem.setFixedHeight(max(30, min(precisa, round(tela.height() * ALTURA))))
        for layout in (self.dentro, self.layout()):
            layout.invalidate()
            layout.activate()
        altura = self.layout().totalHeightForWidth(self.width())  # -1 quando nada ali quebra de linha
        self.setFixedHeight(altura if altura > 0 else self.sizeHint().height())
        self.acompanhar()

    def acompanhar(self, avatar: QWidget | None = None) -> None:
        """Ensinando, fica no lugar do balão. Repetindo ou fazendo, ao lado dele, que ainda pode abrir um cartão."""
        self.avatar = avatar or getattr(self, "avatar", None)
        if not self.avatar or self.arrastou:
            return
        perto_do_mascote(self, self.avatar, self.folga)
        if self.modo in SO_MOSTRAM:
            a = self.avatar.frameGeometry()
            tela = (QGuiApplication.screenAt(a.center()) or QGuiApplication.primaryScreen()).availableGeometry()
            esquerda = min(self.x(), tela.right() - 348) - self.width() - 10
            x = esquerda if esquerda >= tela.left() + 8 else min(self.x() + 350, tela.right() - self.width() - 8)
            self.move(x, max(tela.top() + 8, min(self.y(), tela.bottom() - self.height() - 8)))
