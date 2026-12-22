"""As janelinhas de conversa inicial e de ajustes."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from .avatar import COR, ESCURO, Retrato

ESTILO = f"""
QDialog {{ background: {ESCURO}; }}
QLabel {{ color: white; font-size: 14px; }}
QLabel#grande {{ font-size: 22px; font-weight: 700; }}
QLabel#fraco {{ color: #C6C0E3; }}
QPushButton {{ background: #2E2750; color: white; border: 2px solid transparent; border-radius: 12px; padding: 8px 16px;
  font-size: 14px; font-weight: 600; }}
QPushButton:hover {{ background: #40366E; }}
QPushButton:focus {{ border-color: {COR}; }}
QPushButton#sim {{ background: {COR}; color: {ESCURO}; }}
QPushButton#opcao {{ text-align: left; padding: 10px 14px; font-weight: 400; }}
QPlainTextEdit, QListWidget, QLineEdit {{ background: #2E2750; color: white; border: 0; border-radius: 12px;
  padding: 8px; font-size: 14px; }}
"""

OPCOES = (
    ("claude", "Claude, com chave da API", "O mais capaz para usar programas. Pago por uso."),
    ("gemini", "Gemini, com chave da API", "Tem opção gratuita, mas o Google pode usar os seus dados."),
    ("app", "Aplicativo do Claude, no meu plano", "Você pede no app do Claude deste computador, e eu executo."),
    ("local", "Modelo neste computador (Ollama)", "Grátis e privado. Precisa de um computador potente."),
)


def _linha(texto: str, nome: str = "") -> QLabel:
    rotulo = QLabel(texto, wordWrap=True, textFormat=Qt.TextFormat.PlainText)
    rotulo.setObjectName(nome)
    return rotulo


class Janela(QDialog):
    """Fica por cima: o mascote não tem foco, e uma janela comum poderia abrir atrás das outras."""

    def __init__(self, titulo: str = "Piqui"):
        super().__init__()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle(titulo)
        self.setStyleSheet(ESTILO)

    def showEvent(self, evento) -> None:
        """Só aqui o tamanho da letra é conhecido. Sem este ajuste, texto comprido sai cortado."""
        super().showEvent(evento)
        precisa = self.layout().totalHeightForWidth(self.width())
        if precisa > self.height():
            self.resize(self.width(), precisa)

    def fila(self, sim: str, nao: str = "") -> QHBoxLayout:
        fila = QHBoxLayout()
        fila.addStretch()
        if nao:
            recusar = QPushButton(nao)
            recusar.setAutoDefault(False)
            recusar.clicked.connect(self.reject)
            fila.addWidget(recusar)
        aceitar = QPushButton(sim)
        aceitar.setObjectName("sim")
        aceitar.setDefault(True)
        aceitar.clicked.connect(self.accept)
        fila.addWidget(aceitar)
        return fila


class _Conversa(Janela):
    def __init__(self, texto: str, sim: str, nao: str = "", campo: QLineEdit | None = None):
        super().__init__()
        self.setFixedWidth(460)
        fora = QVBoxLayout(self)
        fora.setContentsMargins(26, 22, 26, 22)
        fora.setSpacing(16)
        fora.addWidget(_linha(texto))
        if campo:
            fora.addWidget(campo)
        fora.addLayout(self.fila(sim, nao))
        if campo:
            campo.setFocus()


def sim_ou_nao(texto: str, sim: str) -> bool:
    return bool(_Conversa(texto, sim, "Agora não").exec())


def aviso(texto: str) -> None:
    _Conversa(texto, "Entendi").exec()


def pedir_texto(texto: str, inicial: str = "", segredo: bool = False) -> str:
    campo = QLineEdit(inicial)
    if segredo:
        campo.setEchoMode(QLineEdit.EchoMode.Password)
    aceitou = _Conversa(texto, "Guardar" if segredo else "Continuar", "Cancelar", campo).exec()
    return campo.text().strip() if aceitou else ""


class BoasVindas(Janela):
    """Primeira abertura: escolher como o Piqui vai pensar."""

    def __init__(self):
        super().__init__()
        self.setFixedWidth(540)
        self.escolha = ""
        fora = QVBoxLayout(self)
        fora.setContentsMargins(28, 24, 28, 24)
        fora.setSpacing(10)
        topo = QHBoxLayout()
        topo.setSpacing(14)
        topo.addWidget(Retrato(84))
        textos = QVBoxLayout()
        textos.addStretch()
        textos.addWidget(_linha("Oi, eu sou o Piqui!", "grande"))
        textos.addWidget(_linha("Eu ouço, vejo a tela e uso os programas com você.", "fraco"))
        textos.addStretch()
        topo.addLayout(textos, 1)
        fora.addLayout(topo)
        fora.addSpacing(6)
        fora.addWidget(_linha("Como eu vou pensar? Dá para trocar depois, no botão direito."))
        for chave, titulo, detalhe in OPCOES:
            botao = QPushButton(f"{titulo}\n{detalhe}")
            botao.setObjectName("opcao")
            botao.clicked.connect(lambda _=False, c=chave: self._escolher(c))
            fora.addWidget(botao)

    def _escolher(self, chave: str) -> None:
        self.escolha = chave
        self.accept()


class Ajustes(Janela):
    """Instruções da pessoa e o que ele anotou."""

    def __init__(self, instrucoes: str, notas: list[str]):
        super().__init__("Piqui: o que eu sei de você")
        self.setMinimumSize(520, 480)
        fora = QVBoxLayout(self)
        fora.setContentsMargins(24, 20, 24, 20)
        fora.setSpacing(8)
        fora.addWidget(_linha("Instruções", "grande"))
        fora.addWidget(_linha("Regras e preferências que valem para todo pedido. Não escreva senhas aqui.", "fraco"))
        self.texto = QPlainTextEdit(instrucoes)
        self.texto.setPlaceholderText("Exemplo: meu e-mail é o Gmail. Assine as mensagens como Ana, do Comercial.")
        fora.addWidget(self.texto, 2)
        fora.addWidget(_linha("O que eu anotei", "grande"))
        self.lista = QListWidget()
        self.lista.addItems(notas)
        fora.addWidget(self.lista, 2)
        fila = self.fila("Guardar")
        apagar = QPushButton("Apagar a anotação escolhida")
        apagar.clicked.connect(self._apagar)
        fila.insertWidget(0, apagar)
        fora.addLayout(fila)

    def _apagar(self) -> None:
        for item in self.lista.selectedItems():
            self.lista.takeItem(self.lista.row(item))

    def resultado(self) -> tuple[str, list[str]]:
        notas = [self.lista.item(i).text() for i in range(self.lista.count())]
        return self.texto.toPlainText().strip()[:2000], notas
