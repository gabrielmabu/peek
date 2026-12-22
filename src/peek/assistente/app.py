"""Junta tudo: mascote, microfone, Claude, ferramentas e voz."""

from __future__ import annotations

import queue
import sys
import threading

from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
)

from ..mao import ErroMao, Mao
from ..perfil import PERIGOSOS
from ..texto import normalizar
from . import modelos
from .agente import Agente
from .atencao import Atencao, resposta
from .avatar import Avatar, Balao, Escrever, desenhar
from .compativel import AgenteCompativel
from .config import Config, guardar_chave, ler_chave, ligar_ao_claude
from .ferramentas import Ferramentas

MODELOS = {
    "Claude Sonnet 5.6": ("claude-sonnet-5-6", ""),
    "Claude Haiku 5.5, econômico": ("claude-haiku-5-5", ""),
    "Claude Opus 5.6, mais caro": ("claude-opus-5-6", ""),
}

GEMINI = ("gemini-3.8-flash", "https://generativelanguage.googleapis.com/v1beta/openai")

PASSOS = {
    "listar_janelas": "Vendo o que está aberto…",
    "abrir_programa": "Abrindo o programa…",
    "ler_tela": "Lendo a tela…",
    "preencher": "Preenchendo…",
    "clicar": "Procurando o botão…",
    "apertar_teclas": "Usando o teclado…",
    "lancar_planilha": "Preparando a planilha…",
    "ver_planilha": "Escolha a planilha…",
    "resumir_planilha": "Fazendo as contas…",
    "criar_planilha": "Criando a planilha…",
}


class Assistente(QObject):
    """As threads só conversam com a janela por estes sinais."""

    parcial = Signal(str)
    final = Signal(str)
    nivel_mic = Signal(float)
    nivel_voz = Signal(float)
    pedaco = Signal(str)
    passo = Signal(str)
    respondeu = Signal(str)
    falhou = Signal(str)
    voz_acabou = Signal()
    voz_pronta = Signal(object)
    andamento = Signal(str)
    pergunta = Signal(str, list)
    pede_arquivo = Signal()
    encerrar = Signal()

    def __init__(self, cliente=None, mao=None, conector: bool = False):
        super().__init__()
        self.config = Config.ler()
        self.cliente, self.mao, self.conector = cliente, mao, conector
        self.ferramentas: Ferramentas | None = None
        self.agente: Agente | None = None
        self.ouvido = self.voz = None
        self.atencao = Atencao(self.config.chamar_pelo_nome)
        self.fila: queue.Queue = queue.Queue()
        self.ocupado = False
        self.resposta = ""
        self.preparando = False
        self._sim = False
        self._decidiu = threading.Event()
        self._so_clique = False
        self._arquivo = ""

        self.avatar, self.balao, self.escrever = Avatar(), Balao(), Escrever()
        self.balao.acompanhar(self.avatar)
        self.avatar.tocado.connect(self.alternar_microfone)
        self.avatar.menu.connect(self.abrir_menu)
        self.avatar.mudou_de_lugar.connect(self.balao.acompanhar)
        self.escrever.enviado.connect(self.pedir)
        self.balao.respondido.connect(self.decidir)

        self.parcial.connect(self._parcial)
        self.final.connect(self._final)
        self.nivel_mic.connect(lambda n: self._nivel(n, "ouvindo"))
        self.nivel_voz.connect(lambda n: self._nivel(n, "falando"))
        self.pedaco.connect(self._pedaco)
        self.passo.connect(lambda n: self.balao.mostrar(texto=PASSOS.get(n, "Trabalhando…")))
        self.andamento.connect(lambda t: self.balao.mostrar(ouvido="", texto=t))
        self.respondeu.connect(self._respondeu)
        self.falhou.connect(self._falhou)
        self.voz_acabou.connect(self._descansar)
        self.voz_pronta.connect(self._voz_pronta)
        self.pergunta.connect(self._perguntar)
        self.pede_arquivo.connect(self._escolher)
        self.encerrar.connect(self.sair)
        threading.Thread(target=self._trabalhar, daemon=True, name="agente").start()

    # --- começo ---

    def mostrar(self) -> None:
        tela = QGuiApplication.primaryScreen().availableGeometry()
        x, y = self.config.x, self.config.y
        if x is None or y is None or QGuiApplication.screenAt(QPoint(x + 60, y + 60)) is None:
            x, y = tela.right() - self.avatar.width() - 24, tela.bottom() - self.avatar.height() - 24
        self.avatar.move(x, y)
        self.avatar.show()
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.bandeja = QSystemTrayIcon(icone(), self)
            self.bandeja.setToolTip("Peek, Powered by Claude")
            self.bandeja.setContextMenu(self._menu())
            self.bandeja.show()
        if self.conector:
            self.avatar.mudar("repouso")
            self.balao.mostrar("", "Ligado ao aplicativo do Claude. Peça por lá.", 8)
        elif not self.cliente and not self.config.url and not ler_chave():
            QTimer.singleShot(400, self.pedir_chave)
        elif self.config.microfone_ligado:
            self.ligar_microfone()
        else:
            self.balao.mostrar("", "Oi! Toque em mim para eu começar a ouvir.", 8)

    def pedir_chave(self) -> None:
        chave, ok = QInputDialog.getText(
            None,
            "Peek",
            "Cole sua chave da API do Claude (platform.claude.com).\nEla fica no cofre do sistema.",
            QLineEdit.EchoMode.Password,
        )
        if not ok or not chave.strip():
            return
        try:
            guardar_chave(chave)
        except Exception as erro:
            self._falhou(f"Não consegui guardar a chave: {erro}")
            return
        self.agente = self.cliente = None
        self.balao.mostrar("", "Chave guardada. Toque em mim para eu começar a ouvir.", 8)

    def _ferramentas(self) -> Ferramentas:
        if not self.ferramentas:
            self.mao = self.mao or Mao()
            self.ferramentas = Ferramentas(
                self.mao, self.autorizar, self.escolher_arquivo, self.andamento.emit
            )
        return self.ferramentas

    def usar_ferramenta(self, nome: str, dados: dict) -> tuple[str, bool]:
        """Caminho do aplicativo do Claude. As autorizações são as mesmas."""
        try:
            return self._ferramentas().usar(nome, dados)
        except ErroMao as erro:
            return explicar(erro), True

    def _agente(self) -> Agente:
        if self.agente:
            return self.agente
        falas = (self._falar, self.pedaco.emit, self.passo.emit)
        if self.config.url:
            chave = ler_chave("outro")
            self.agente = AgenteCompativel(
                self.config.url, chave, self._ferramentas(), *falas, self.config.modelo
            )
            return self.agente
        if not self.cliente:
            chave = ler_chave()
            if not chave:
                raise RuntimeError("Falta a chave do Claude. Botão direito em mim, “Chave do Claude”.")
            import anthropic

            self.cliente = anthropic.Anthropic(api_key=chave, timeout=60, max_retries=2)
        self.agente = Agente(
            self.cliente, self._ferramentas(), *falas, self.config.modelo, self.config.esforco
        )
        return self.agente

    # --- microfone ---

    def alternar_microfone(self) -> None:
        if self.voz and self.voz.falando:
            self.interromper()
        elif self.ouvido and self.ouvido.vivo:
            self.ouvido.desligar()
            self.config.microfone_ligado = False
            self.config.salvar()
            self.avatar.mudar("dormindo")
            self.balao.mostrar("", "Microfone desligado.", 3)
        else:
            self.ligar_microfone()

    def ligar_microfone(self) -> None:
        if self.preparando:
            return
        if not self.config.microfone_ligado:
            texto = (
                "Ligar o microfone?\n\nO som é transcrito neste computador e não é gravado. "
                "Só o texto dos pedidos feitos a mim vai para o Claude."
            )
            if modelos.faltam():
                texto += "\n\nNa primeira vez, vou baixar cerca de 620 MB."
            if QMessageBox.question(None, "Peek", texto) != QMessageBox.StandardButton.Yes:
                return
            self.config.microfone_ligado = True
            self.config.salvar()
        if self.ouvido:
            self._voz_pronta(None)
            return
        self.preparando = True
        self.avatar.mudar("pensando")
        self.balao.mostrar("", "Preparando a escuta…")
        threading.Thread(target=self._preparar, daemon=True, name="preparo").start()

    def _preparar(self) -> None:
        try:
            from .som import Eco, Ouvido, Transcritor, Voz

            modelos.baixar(self.andamento.emit)
            eco = Eco()
            self.voz = Voz(self.config.voz, self.nivel_voz.emit, self.voz_acabou.emit, eco)
            self.ouvido = Ouvido(
                Transcritor(),
                self.parcial.emit,
                self.final.emit,
                self.nivel_mic.emit,
                lambda: self.voz.falando,
                self.interromper,
                eco,
            )
            self.voz_pronta.emit(None)
        except Exception as erro:
            self.voz_pronta.emit(erro)

    def _voz_pronta(self, erro) -> None:
        self.preparando = False
        if not erro:
            try:
                self.ouvido.ligar()
            except Exception as falha:
                erro = falha
        if erro:
            self.avatar.mudar("dormindo")
            self.balao.mostrar("", f"Não consegui ligar a escuta: {erro}", 12)
            return
        self._descansar()
        dica = "Diga “Peek” e o pedido." if self.config.chamar_pelo_nome else "Pode falar."
        self.balao.mostrar("", f"Estou ouvindo. {dica}", 5)

    def _nivel(self, nivel: float, estado: str) -> None:
        if self.avatar.estado == estado:
            self.avatar.ouvir_nivel(nivel)

    def _parcial(self, texto: str) -> None:
        if self.balao.perguntando or self.ocupado:
            return
        # Conversa alheia não aparece: só mostra o que é com ele.
        antes = self.atencao.ate
        if self.atencao.filtrar(texto) is not None:
            self.avatar.mudar("ouvindo")
            self.balao.mostrar(texto, "")
        else:
            self.atencao.ate = antes

    def _final(self, texto: str) -> None:
        if self.balao.perguntando:
            decisao = resposta(texto)
            # Ação perigosa só com clique: voz pode ser de outra pessoa.
            if decisao is False or (decisao and not self._so_clique):
                self.decidir(decisao)
            return
        pedido = self.atencao.filtrar(texto)
        if pedido is None:
            return
        if self.ocupado:
            if resposta(texto) is False:
                self.interromper()
            return
        if not pedido:
            self.avatar.mudar("ouvindo")
            self.balao.mostrar("", "Oi! Pode falar.", 5)
            return
        self.pedir(pedido)

    # --- pedido e resposta ---

    def pedir(self, pedido: str) -> None:
        if self.ocupado:
            self.balao.mostrar(texto="Só um instante, estou terminando o anterior.")
            return
        if self.voz:
            self.voz.parar()
        self.ocupado, self.resposta = True, ""
        self.avatar.mudar("pensando")
        self.balao.mostrar(pedido, "")
        self.fila.put(pedido)

    def _trabalhar(self) -> None:
        while True:
            pedido = self.fila.get()
            try:
                self.respondeu.emit(self._agente().conversar(pedido))
            except Exception as erro:
                self.falhou.emit(explicar(erro))

    def _falar(self, frase: str) -> None:
        if self.voz and self.config.falar:
            self.voz.falar(frase)

    def _pedaco(self, texto: str) -> None:
        self.resposta += texto
        self.balao.mostrar(texto=self.resposta.strip())
        if self.voz and self.config.falar:
            self.avatar.mudar("falando")

    def _respondeu(self, _: str) -> None:
        self.ocupado = False
        self.atencao.prolongar()
        if not (self.voz and self.voz.falando):
            self._descansar()

    def _falhou(self, texto: str) -> None:
        self.ocupado = False
        self._descansar()
        self.balao.mostrar(texto=texto, segundos=15)

    def _descansar(self) -> None:
        if self.ocupado:
            self.avatar.mudar("pensando")
            return
        acordado = self.conector or (self.ouvido and self.ouvido.vivo)
        self.avatar.mudar("repouso" if acordado else "dormindo")
        self.atencao.prolongar()
        self.balao.some.start(9000)

    def interromper(self) -> None:
        """Para de falar e abandona o que ainda não fez."""
        if self.agente:
            self.agente.cancelar()
        if self.voz:
            self.voz.parar()

    # --- autorização: a thread do agente espera a pessoa decidir ---

    def autorizar(self, titulo: str, detalhes: list[tuple[str, str]]) -> bool:
        self._decidiu.clear()
        self._sim = False
        self.pergunta.emit(titulo, list(detalhes))
        while not self._decidiu.wait(0.2):
            if self.agente and self.agente.cancelado.is_set():
                self._sim = False
                QTimer.singleShot(0, self.balao, self.balao.fechar_pergunta)
                break
        return self._sim

    def _perguntar(self, titulo: str, detalhes: list) -> None:
        self._so_clique = bool(set(normalizar(titulo).split()) & set(PERIGOSOS))
        self.avatar.mudar("ouvindo")
        self.balao.perguntar(titulo, detalhes)

    def decidir(self, sim: bool) -> None:
        self._sim = sim
        self.balao.fechar_pergunta()
        self.avatar.mudar("pensando")
        self._decidiu.set()

    def escolher_arquivo(self) -> str:
        self._decidiu.clear()
        self.pede_arquivo.emit()
        self._decidiu.wait()
        return self._arquivo

    def _escolher(self) -> None:
        self._arquivo, _ = QFileDialog.getOpenFileName(
            None, "Escolha a planilha", "", "Planilhas (*.xlsx *.xlsm *.csv)"
        )
        self._decidiu.set()

    # --- menu ---

    def _menu(self) -> QMenu:
        menu = QMenu()
        ligado = bool(self.ouvido and self.ouvido.vivo)
        for nome, acao, marcado in (
            ("Escrever um pedido", lambda: self.escrever.abrir(self.avatar), None),
            ("Microfone", self.alternar_microfone, ligado),
            ("Só atender pelo nome", lambda: self._trocar("chamar_pelo_nome"), self.config.chamar_pelo_nome),
            ("Responder em voz alta", lambda: self._trocar("falar"), self.config.falar),
            ("Chave do Claude", self.pedir_chave, None),
            ("Usar no aplicativo do Claude", self.ligar_ao_claude, None),
            ("Sair", self.sair, None),
        ):
            item = QAction(nome, menu)
            if marcado is not None:
                item.setCheckable(True)
                item.setChecked(marcado)
            item.triggered.connect(lambda _=False, a=acao: a())
            menu.addAction(item)
        modelos_ = menu.addMenu("Modelo")
        for nome, (modelo, url) in MODELOS.items():
            item = modelos_.addAction(nome)
            item.setCheckable(True)
            item.setChecked(self.config.modelo == modelo and not self.config.url)
            item.triggered.connect(lambda _=False, m=modelo, u=url: self.trocar_modelo(m, u))
        gemini = modelos_.addAction("Gemini, com a sua chave")
        gemini.setCheckable(True)
        gemini.setChecked(self.config.url == GEMINI[1])
        gemini.triggered.connect(lambda _=False: self.usar_gemini())
        outro = modelos_.addAction("Outro: Ollama…")
        outro.setCheckable(True)
        outro.setChecked(bool(self.config.url) and self.config.url != GEMINI[1])
        outro.triggered.connect(lambda _=False: self.pedir_outro_modelo())
        rodape = menu.addAction("Peek, Powered by Claude")
        rodape.setEnabled(False)
        self._menu_aberto = menu  # sem guardar, o Qt apaga o menu
        return menu

    def abrir_menu(self, ponto: QPoint) -> None:
        self._menu().popup(ponto)

    def trocar_modelo(self, modelo: str, url: str = "") -> None:
        if self.ocupado:
            return
        self.config.modelo, self.config.url = modelo, url
        self.config.salvar()
        self.agente = None
        self.balao.mostrar("", f"Agora uso {modelo}.", 5)

    def usar_gemini(self) -> None:
        chave, ok = QInputDialog.getText(
            None,
            "Peek",
            "Cole sua chave da API do Gemini (aistudio.google.com).\n\n"
            "No plano gratuito, o Google pode usar e ler o que for enviado.\n"
            "Com dados da empresa, use uma chave com cobrança ativada.",
            QLineEdit.EchoMode.Password,
        )
        if ok and chave.strip():
            guardar_chave(chave, "outro")
            self.trocar_modelo(*GEMINI)

    def pedir_outro_modelo(self) -> None:
        url, ok = QInputDialog.getText(
            None,
            "Peek",
            "Endereço da API. Para o Ollama neste computador, deixe como está.",
            text=self.config.url or "http://localhost:11434/v1",
        )
        modelo, ok2 = QInputDialog.getText(None, "Peek", "Nome do modelo:") if ok else ("", False)
        if not ok2 or not modelo.strip():
            return
        if url.startswith("https"):
            chave, ok = QInputDialog.getText(None, "Peek", "Chave dessa API:", QLineEdit.EchoMode.Password)
            if not ok:
                return
            guardar_chave(chave, "outro")
        self.trocar_modelo(modelo.strip(), url.strip())

    def ligar_ao_claude(self) -> None:
        texto = "Acrescentar o Peek ao aplicativo do Claude?\n\nDepois, feche o Claude por completo e abra."
        if QMessageBox.question(None, "Peek", texto) != QMessageBox.StandardButton.Yes:
            return
        try:
            ligar_ao_claude()
            self.balao.mostrar("", "Pronto. Reinicie o Claude e peça por lá.", 10)
        except (OSError, ValueError) as erro:
            self._falhou(f"Não consegui: {erro}")

    def _trocar(self, nome: str) -> None:
        setattr(self.config, nome, not getattr(self.config, nome))
        self.atencao.exigir_nome = self.config.chamar_pelo_nome
        self.config.salvar()

    def sair(self) -> None:
        self.config.x, self.config.y = self.avatar.x(), self.avatar.y()
        self.config.salvar()
        if self.ouvido:
            self.ouvido.desligar()
        QApplication.quit()


def explicar(erro: Exception) -> str:
    if isinstance(erro, ErroMao):
        return f"{erro.mensagem}. {erro.sugestao}".strip()
    nome = type(erro).__name__
    return {
        "AuthenticationError": "A chave do Claude não foi aceita. Confira em “Chave do Claude”.",
        "PermissionDeniedError": "Essa chave não tem acesso a esse modelo do Claude.",
        "RateLimitError": "O limite de uso do Claude foi atingido. Tente daqui a pouco.",
        "APIConnectionError": "Sem conexão com o Claude. Confira a internet.",
        "APITimeoutError": "O Claude demorou demais para responder. Tente de novo.",
    }.get(nome, f"Deu errado: {erro}")


def icone() -> QIcon:
    mapa = QPixmap(240, 240)
    mapa.fill(Qt.GlobalColor.transparent)
    p = QPainter(mapa)
    desenhar(p, "repouso", 0, 0)
    p.end()
    return QIcon(mapa)


def rodar() -> int:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Peek")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(icone())
    assistente = Assistente()
    assistente.mostrar()
    return app.exec()
