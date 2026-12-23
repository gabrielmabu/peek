"""As janelinhas de conversa inicial e de ajustes."""

from __future__ import annotations

import time
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap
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
    ("nvidia", "NVIDIA, com chave da API", "Grátis para testar. Só lê texto: não enxerga ícones nem fotos."),
    ("juntos", "NVIDIA e Gemini juntos", "A NVIDIA faz de graça o que consegue. O Gemini faz o resto."),
    ("app", "Aplicativo do Claude, no meu plano", "Você pede no app do Claude deste computador, e eu executo."),
    ("local", "Modelo neste computador (Ollama)", "Grátis e privado. Precisa de um computador potente."),
)

ESCUTAS = (
    (
        "local",
        "Neste computador",
        "Ouço o tempo todo e atendo pelo nome. O som não sai daqui. Baixa 620 MB na primeira vez.",
    ),
    (
        "gemini",
        "Pelo Gemini, com chave da API",
        "Começa em segundos. Só ouço depois que você toca em mim, e esse som vai para o Google.",
    ),
    (
        "celular",
        "Pelo celular",
        "Para computador sem microfone. Você fala numa página, que abre com um QR code no mesmo Wi-Fi.",
    ),
)


def _linha(texto: str, nome: str = "") -> QLabel:
    rotulo = QLabel(texto, wordWrap=True, textFormat=Qt.TextFormat.PlainText)
    rotulo.setObjectName(nome)
    return rotulo


class Janela(QDialog):
    """Fica por cima: o mascote não tem foco, e uma janela comum poderia abrir atrás das outras."""

    def __init__(self, titulo: str = "Piko"):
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
    # Com nome, a janela dura até a leitura. Usada e largada na mesma linha, ela some e leva o campo junto.
    janela = _Conversa(texto, "Guardar" if segredo else "Continuar", "Cancelar", campo)
    return campo.text().strip() if janela.exec() else ""


class _Escolha(Janela):
    """O mascote, um título e uma pergunta com botões grandes."""

    def __init__(self, titulo: str, detalhe: str, pergunta: str, opcoes: tuple):
        super().__init__()
        self.setFixedWidth(560)
        self.escolha = ""
        fora = QVBoxLayout(self)
        fora.setContentsMargins(28, 24, 28, 24)
        fora.setSpacing(10)
        topo = QHBoxLayout()
        topo.setSpacing(14)
        topo.addWidget(Retrato(84))
        textos = QVBoxLayout()
        textos.addStretch()
        textos.addWidget(_linha(titulo, "grande"))
        textos.addWidget(_linha(detalhe, "fraco"))
        textos.addStretch()
        topo.addLayout(textos, 1)
        fora.addLayout(topo)
        fora.addSpacing(6)
        fora.addWidget(_linha(pergunta))
        self.botoes = [self._opcao(*opcao) for opcao in opcoes]
        for botao in self.botoes:
            fora.addWidget(botao)

    def showEvent(self, evento) -> None:
        for botao in self.botoes:  # a letra certa só vale a partir daqui
            for rotulo in botao.findChildren(QLabel):
                rotulo.ensurePolished()
            botao.layout().invalidate()
            botao.setFixedHeight(botao.layout().totalHeightForWidth(self.width() - 56))
        self.layout().invalidate()
        self.setFixedHeight(self.layout().totalHeightForWidth(self.width()))
        super().showEvent(evento)

    def _opcao(self, chave: str, nome: str, explica: str) -> QPushButton:
        """Botão com título e explicação. O texto de um botão comum não quebra de linha e sairia cortado."""
        botao = QPushButton()
        botao.setObjectName("opcao")
        botao.setAccessibleName(f"{nome}. {explica}")
        dentro = QVBoxLayout(botao)
        dentro.setContentsMargins(14, 10, 14, 10)
        dentro.setSpacing(2)
        for texto, estilo in ((nome, ""), (explica, "fraco")):
            rotulo = _linha(texto, estilo)
            rotulo.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            dentro.addWidget(rotulo)
        botao.clicked.connect(lambda: self._escolher(chave))
        return botao

    def _escolher(self, chave: str) -> None:
        self.escolha = chave
        self.accept()


class BoasVindas(_Escolha):
    """Primeira abertura: escolher como o Piko vai pensar."""

    def __init__(self):
        super().__init__(
            "Oi, eu sou o Piko!",
            "Eu ouço, vejo a tela e uso os programas com você.",
            "Como eu vou pensar? Dá para trocar depois, no botão direito.",
            OPCOES,
        )


class Escuta(_Escolha):
    """Antes de ligar o microfone pela primeira vez: quem transcreve a fala."""

    def __init__(self, ha_microfone: bool = True):
        if ha_microfone:
            detalhe = "Eu não gravo nada. Só o texto dos pedidos feitos a mim vai para a IA."
            pergunta = "Quem transforma a sua fala em texto? Dá para trocar depois, em Ajustes."
        else:
            detalhe = "Não achei microfone neste computador, mas o seu celular pode ser um."
            pergunta = "Se você ligar um microfone depois, toque em mim de novo."
        opcoes = tuple(o for o in ESCUTAS if ha_microfone or o[0] == "celular")
        super().__init__("Posso ouvir você?", detalhe, pergunta, opcoes)


def desenho_do_link(link: str, lado: int = 264) -> QPixmap:
    """O QR code, com a margem branca de que a câmera precisa para achar onde ele começa."""
    import segno

    linhas = segno.make(link, error="m", micro=False).matrix
    ponto = lado // (len(linhas) + 8)
    margem = (lado - ponto * len(linhas)) // 2
    mapa = QPixmap(lado, lado)
    mapa.fill(QColor("white"))
    p = QPainter(mapa)
    for y, linha in enumerate(linhas):
        for x, preto in enumerate(linha):
            if preto:
                p.fillRect(margem + x * ponto, margem + y * ponto, ponto, ponto, QColor("black"))
    p.end()
    return mapa


DEMORA_O_CELULAR = 40  # segundos
NAO_CHEGOU = "Ainda nada. O celular está no mesmo Wi-Fi? O Windows deixou o Piko usar a rede?"


class LigarCelular(Janela):
    """O QR code que abre a página do Piko no celular. Fecha sozinha quando ele chega."""

    def __init__(self, links: list[str], presente: Callable[[], bool]):
        super().__init__("Piko: falar pelo celular")
        self.setFixedWidth(620)
        self.links, self.qual, self.presente = links, 0, presente
        self.desligar = False
        self.ja_estava = presente()
        self.abriu_em = time.monotonic()
        fora = QVBoxLayout(self)
        fora.setContentsMargins(28, 24, 28, 24)
        fora.setSpacing(16)
        fora.addWidget(_linha("Fale pelo celular", "grande"))
        meio = QHBoxLayout()
        meio.setSpacing(24)
        lado = QVBoxLayout()
        lado.setSpacing(8)
        self.desenho = QLabel()
        self.desenho.setFixedSize(264, 264)
        lado.addWidget(self.desenho)
        self.endereco = _linha("", "fraco")
        self.endereco.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lado.addWidget(self.endereco)
        meio.addLayout(lado)
        textos = QVBoxLayout()
        textos.setSpacing(12)
        for passo in (
            "1. Deixe o celular no mesmo Wi-Fi deste computador.",
            "2. Aponte a câmera dele para este desenho e abra o endereço.",
            "3. Na página, toque no campo, depois no microfone do teclado, e fale.",
        ):
            textos.addWidget(_linha(passo))
        textos.addWidget(_linha("Se o Windows perguntar, deixe o Piko usar a rede.", "fraco"))
        textos.addWidget(_linha("Quem ler este desenho pode mandar no computador. Não mostre a ninguém.", "fraco"))
        textos.addStretch()
        self.estado = _linha("")
        textos.addWidget(self.estado)
        meio.addLayout(textos, 1)
        fora.addLayout(meio)
        fila = self.fila("Fechar")
        for n, (texto, acao) in enumerate((("Desligar o celular", self._desligar), ("Outro endereço", self._outro))):
            botao = QPushButton(texto)
            botao.setAutoDefault(False)
            botao.clicked.connect(acao)
            botao.setVisible(n == 0 or len(links) > 1)
            fila.insertWidget(n, botao)
        fora.addLayout(fila)
        self._mostrar()
        self.relogio = QTimer(self)
        self.relogio.timeout.connect(self._olhar)
        self.relogio.start(500)
        self._olhar()

    def showEvent(self, evento) -> None:
        """O Windows pergunta pela rede no meio da tela, e esta janela fica por cima de todas: ela vai para o canto."""
        super().showEvent(evento)
        tela = self.screen().availableGeometry()
        self.move(tela.right() - self.width() - 24, tela.top() + 40)

    def _mostrar(self) -> None:
        link = self.links[self.qual]
        self.desenho.setPixmap(desenho_do_link(link))
        self.endereco.setText(link.split("/#")[0].removeprefix("http://"))

    def _outro(self) -> None:
        """Com VPN ou duas redes, o primeiro endereço pode ser o que o celular não alcança."""
        self.qual = (self.qual + 1) % len(self.links)
        self._mostrar()

    def _desligar(self) -> None:
        self.desligar = True
        self.reject()

    def _olhar(self) -> None:
        chegou, demorou = self.presente(), time.monotonic() - self.abriu_em > DEMORA_O_CELULAR
        esperando = NAO_CHEGOU if demorou else "Esperando o celular…"
        self.estado.setText("Celular ligado. Pode falar por ele." if chegou else esperando)
        if chegou and not self.ja_estava:
            self.ja_estava = True
            QTimer.singleShot(2500, self, self.accept)


class Ajustes(Janela):
    """Tudo o que ele sabe da pessoa, num lugar só: dá para ler, corrigir e apagar."""

    def __init__(
        self,
        instrucoes: str,
        notas: list[str],
        rotina: list[str] | None = None,
        licoes: list | None = None,
        projeto=None,
    ):
        super().__init__("Piko: o que eu sei de você")
        self.setMinimumWidth(620)
        self.licoes = list(licoes or [])
        self.apagadas: list = []
        self.esquecidas: list[str] = []  # linhas do que ela contou
        fora = QVBoxLayout(self)
        fora.setContentsMargins(24, 20, 24, 20)
        fora.setSpacing(8)
        fora.addWidget(_linha("Instruções", "grande"))
        fora.addWidget(_linha("Regras e preferências que valem para todo pedido. Não escreva senhas aqui.", "fraco"))
        self.texto = QPlainTextEdit(instrucoes)
        self.texto.setPlaceholderText("Exemplo: meu e-mail é o Gmail. Assine as mensagens como Ana, do Comercial.")
        fora.addWidget(self.texto, 2)
        self.contado = QListWidget()
        self.contado.setWordWrap(True)
        self.contado.addItems(rotina or [])
        if rotina:
            fora.addWidget(_linha("O que você me contou", "grande"))
            fora.addWidget(self.contado, 2)
        fora.addWidget(_linha("O que eu anotei", "grande"))
        self.lista = QListWidget()
        self.lista.addItems(notas)
        fora.addWidget(self.lista, 2)
        fora.addWidget(_linha("O que você me ensinou", "grande"))
        self.ensinadas = QListWidget()
        self.ensinadas.setWordWrap(True)
        self.ensinadas.addItems([x.descrever() for x in self.licoes])
        fora.addWidget(self.ensinadas, 3)
        for caixa in (self.texto, self.contado, self.lista, self.ensinadas):
            caixa.setMinimumHeight(80)
        fila = self.fila("Guardar")
        apagar = QPushButton("Apagar o que escolhi")
        apagar.setAutoDefault(False)
        apagar.clicked.connect(self._apagar)
        fila.insertWidget(0, apagar)
        if projeto and self.licoes:
            copiar = QPushButton("Copiar para o projeto")
            copiar.setToolTip("Copia as lições sem os valores de exemplo, para fazerem parte do programa")
            copiar.setAutoDefault(False)
            copiar.clicked.connect(lambda: (projeto(), copiar.setText("Copiei")))
            fila.insertWidget(1, copiar)
        fora.addLayout(fila)
        self.resize(620, 660 if rotina else 560)  # cabe num notebook

    def showEvent(self, evento) -> None:
        QDialog.showEvent(self, evento)  # as listas rolam: não precisa crescer até caber tudo

    def _apagar(self) -> None:
        for item in self.contado.selectedItems():
            self.esquecidas.append(self.contado.takeItem(self.contado.row(item)).text())
        for item in self.lista.selectedItems():
            self.lista.takeItem(self.lista.row(item))
        for item in self.ensinadas.selectedItems():
            linha = self.ensinadas.row(item)
            self.ensinadas.takeItem(linha)
            self.apagadas.append(self.licoes.pop(linha))

    def resultado(self) -> tuple[str, list[str]]:
        notas = [self.lista.item(i).text() for i in range(self.lista.count())]
        return self.texto.toPlainText().strip()[:2000], notas
