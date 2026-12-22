"""Junta tudo: mascote, microfone, IA, ferramentas, voz e desenho na tela."""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import queue
import random
import ssl
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, QPoint, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMenu,
    QSystemTrayIcon,
)

from ..mao import ErroMao, Mao
from ..perfil import PERIGOSOS, pasta_de_dados
from ..teclado import volume
from ..texto import normalizar
from . import modelos, registro
from .agente import Agente
from .atalho import DoisEsc, escutar_atalho
from .atencao import PARAR, Atencao, resposta
from .avatar import Avatar, Balao, Escrever, atravessar, desenhar
from .compativel import AgenteCompativel, pedir
from .config import Config, abrir_com_o_windows, guardar_chave, ler_chave, ligar_ao_claude
from .ferramentas import Ferramentas
from .janelas import Ajustes, BoasVindas, aviso, pedir_texto, sim_ou_nao
from .quadro import Quadro
from .rapido import interpretar

MODELOS = {
    "Claude Sonnet 5.6": "claude-sonnet-5-6",
    "Claude Haiku 5.5, econômico": "claude-haiku-5-5",
    "Claude Opus 5.6, mais caro": "claude-opus-5-6",
}
GEMINI = ("gemini-3.8-flash", "https://generativelanguage.googleapis.com/v1beta/openai")
OLLAMA = "http://localhost:11434/v1"

PASSOS = {
    "listar_janelas": "Vendo o que está aberto…",
    "abrir_programa": "Abrindo…",
    "ler_tela": "Lendo a tela…",
    "preencher": "Preenchendo…",
    "clicar": "Clicando…",
    "apertar_teclas": "Usando o teclado…",
    "olhar": "Olhando a tela…",
    "clicar_em": "Clicando…",
    "arrastar": "Arrastando…",
    "rolar": "Rolando…",
    "digitar": "Digitando…",
    "digitar_tabela": "Digitando a tabela…",
    "colar_tabela": "Colando a tabela…",
    "abrir_site": "Abrindo o site…",
    "abrir_whatsapp": "Abrindo o WhatsApp…",
    "escrever_email": "Escrevendo o e-mail…",
    "criar_compromisso": "Abrindo a agenda…",
    "apontar": "Mostrando na tela…",
    "desenhar": "Desenhando…",
    "esperar": "Esperando carregar…",
    "excel_ler": "Lendo a planilha…",
    "excel_escrever": "Escrevendo na planilha…",
    "excel_grafico": "Montando o gráfico…",
    "lancar_planilha": "Preparando a planilha…",
    "ver_planilha": "Escolha a planilha…",
    "resumir_planilha": "Fazendo as contas…",
    "criar_planilha": "Criando a planilha…",
    "procurar_arquivos": "Procurando…",
    "abrir_arquivo": "Abrindo…",
    "ler_arquivo": "Lendo o arquivo…",
    "anexar_arquivo": "Anexando…",
    "organizar_arquivos": "Montando o plano…",
    "planilha_de_notas": "Lendo as notas…",
}
SEM_SOM = (
    "Não chega som do microfone. No Windows, confira em Configurações > Privacidade e segurança > Microfone "
    "se os aplicativos da área de trabalho podem usar."
)
NOMES = {
    "chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "excel": "Excel", "winword": "Word",
    "powerpnt": "PowerPoint", "outlook": "Outlook", "olk": "Outlook", "explorer": "Explorador de arquivos",
}  # fmt: skip
ENQUANTO_ISSO = ("Deixa comigo.", "Um instante.", "Já estou vendo.", "Tá, vou fazer.")
MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()


class Assistente(QObject):
    """As threads só conversam com a janela por estes sinais."""

    parcial = Signal(str)
    final = Signal(str, bool)
    nivel_mic = Signal(float)
    nivel_voz = Signal(float)
    pedaco = Signal(str)
    passo = Signal(str)
    respondeu = Signal(str)
    falhou = Signal(str)
    voz_acabou = Signal()
    voz_pronta = Signal(object)
    andamento = Signal(str)
    pergunta = Signal(str, list, str)
    fecha_pergunta = Signal()
    pede_arquivo = Signal()
    faz_na_janela = Signal(str)
    chamado = Signal()
    chave_testada = Signal(str)
    encerrar = Signal()

    def __init__(self, cliente=None, mao=None, conector: bool = False):
        super().__init__()
        self.registro = registro.iniciar()
        self.gastos = registro.Gastos()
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
        self.atalho = ""
        self.ultimo_uso = 0.0
        self.interrompido_em = -60.0
        self._sim: bool | str = False
        self._decidiu = threading.Event()
        self._voz_vale = "sim"  # sim, enviar ou nada: o que a voz pode autorizar no cartão aberto
        self._arquivo = ""
        self._parar = threading.Event()

        self.avatar, self.balao, self.escrever, self.quadro = Avatar(), Balao(), Escrever(), Quadro()
        self.balao.acompanhar(self.avatar)
        self.avatar.tocado.connect(self.tocar)
        self.avatar.menu.connect(self.abrir_menu)
        self.avatar.mudou_de_lugar.connect(self.balao.acompanhar)
        self.quadro.voar.connect(self.avatar.voar)
        # Quem pede é a thread das ferramentas, e ela só clica depois que a janela mudou.
        self.quadro.vidro.connect(self._vidro, Qt.ConnectionType.BlockingQueuedConnection)
        self.escrever.enviado.connect(self.pedir)
        self.balao.respondido.connect(self.decidir)

        self.parcial.connect(self._parcial)
        self.final.connect(self._final)
        self.nivel_mic.connect(lambda n: self._nivel(n, "ouvindo"))
        self.nivel_voz.connect(lambda n: self._nivel(n, "falando"))
        self.pedaco.connect(self._pedaco)
        self.passo.connect(self._passo)
        self.andamento.connect(lambda t: self.balao.mostrar(ouvido="", texto=t))
        self.respondeu.connect(self._respondeu)
        self.falhou.connect(self._falhou)
        self.voz_acabou.connect(self._descansar)
        self.voz_pronta.connect(self._voz_pronta)
        self.pergunta.connect(self._perguntar)
        self.fecha_pergunta.connect(self.balao.fechar_pergunta)
        self.pede_arquivo.connect(self._escolher)
        self.faz_na_janela.connect(self._na_janela)
        self.chamado.connect(self._atalho)
        self.chave_testada.connect(self._chave_testada)
        self.encerrar.connect(self.sair)

        self.dois_esc = DoisEsc()
        self.vigia = QTimer(self)
        self.vigia.timeout.connect(self._vigiar)
        self.demora = QTimer(self, singleShot=True)
        self.demora.timeout.connect(self._avisar_demora)
        threading.Thread(target=self._trabalhar, daemon=True, name="agente").start()

    # --- começo ---

    def mostrar(self) -> None:
        tela = QGuiApplication.primaryScreen().availableGeometry()
        x, y = self.config.x, self.config.y
        if x is None or y is None or QGuiApplication.screenAt(QPoint(x + 60, y + 60)) is None:
            x, y = tela.right() - self.avatar.width() - 24, tela.bottom() - self.avatar.height() - 24
        self.avatar.move(x, y)
        self.avatar.show()
        self.registro.info("abriu %s", "pelo aplicativo do Claude" if self.conector else self.config.modelo)
        if self.conector:
            self.avatar.mudar("repouso")
            self.balao.mostrar("", "Ligado ao aplicativo do Claude. Peça por lá.", 8)
            return
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.bandeja = QSystemTrayIcon(icone(), self)
            self.bandeja.setToolTip("Peek")
            self.bandeja.activated.connect(lambda _: self.abrir_menu(self.avatar.pos()))
            self.bandeja.show()
        self.atalho = escutar_atalho(self.chamado.emit)
        if not self.config.apresentado and not self.cliente:
            QTimer.singleShot(500, self.boas_vindas)
        elif self.config.microfone_ligado:
            self.ligar_microfone()
        else:
            self.balao.mostrar("", "Oi! Toque em mim para eu começar a ouvir.", 8)

    def boas_vindas(self) -> None:
        janela = BoasVindas()
        if not janela.exec():
            self.balao.mostrar("", "Quando quiser escolher, use o botão direito em mim > Modelo.", 10)
            return
        escolhido = {
            "claude": self.pedir_chave,
            "gemini": self.usar_gemini,
            "app": self.ligar_ao_claude,
            "local": self.pedir_outro_modelo,
        }[janela.escolha]()
        if escolhido and janela.escolha == "app":
            self._apresentado()

    def _apresentado(self) -> None:
        self.config.apresentado = True
        self.config.salvar()

    # --- chaves e modelos ---

    def _pedir_chave(self, texto: str, conta: str) -> bool:
        chave = pedir_texto(texto, segredo=True)
        if not chave:
            return False
        try:
            guardar_chave(chave, conta)
        except Exception as erro:
            self._falhou(f"Não consegui guardar a chave: {erro}")
            return False
        self.agente = self.cliente = None
        return True

    def pedir_chave(self) -> bool:
        texto = "Cole sua chave da API do Claude (platform.claude.com).\nEla fica no cofre do sistema."
        if not self._pedir_chave(texto, "anthropic"):
            return False
        if self.config.url:
            self.config.modelo, self.config.url = "claude-sonnet-5-6", ""
            self.config.salvar()
        self._testar_chave()
        return True

    def usar_gemini(self) -> bool:
        texto = (
            "Cole sua chave da API do Gemini (aistudio.google.com).\n"
            "Se ela começa com AIza, crie outra lá: o Google está encerrando esse tipo.\n\n"
            "No plano gratuito, o Google pode usar e ler o que for enviado.\n"
            "Com dados da empresa, use uma chave com cobrança ativada."
        )
        if not self._pedir_chave(texto, "outro"):
            return False
        self.trocar_modelo(*GEMINI)
        self._testar_chave()
        return True

    def pedir_outro_modelo(self) -> bool:
        atual = self.config.url if self.config.url and self.config.url != GEMINI[1] else OLLAMA
        url = pedir_texto("Endereço da API. Para o Ollama neste computador, deixe como está.", atual)
        modelo = pedir_texto("Nome do modelo:") if url else ""
        if not modelo:
            return False
        if url.startswith("https") and not self._pedir_chave("Chave dessa API:", "outro"):
            return False
        self.trocar_modelo(modelo, url)
        self._testar_chave()
        return True

    def trocar_modelo(self, modelo: str, url: str = "") -> None:
        if self.ocupado:
            self.balao.mostrar(texto="Troco assim que terminar este pedido. Tente de novo daqui a pouco.")
            return
        self.config.modelo, self.config.url = modelo, url
        self.config.salvar()
        self.agente = None
        self.balao.mostrar("", f"Agora uso {modelo}.", 5)

    def _testar_chave(self) -> None:
        """Confere a chave na hora, sem gastar: só pede a lista de modelos."""
        modelo, url = self.config.modelo, self.config.url
        self.balao.mostrar("", "Conferindo a chave…")

        def fio() -> None:
            try:
                if url:
                    lista = pedir(url.rstrip("/") + "/models", ler_chave("outro"), prazo=30).get("data") or []
                    nomes = [str(m.get("id", "")).removeprefix("models/") for m in lista]
                    if nomes and modelo not in nomes:
                        raise RuntimeError(f"A chave funciona, mas não achei o modelo {modelo}")
                else:
                    cliente_do_claude(ler_chave(), 30).models.retrieve(modelo)
                self.chave_testada.emit("")
            except Exception as erro:
                self.registro.warning("teste da chave: %s", type(erro).__name__)
                self.chave_testada.emit(explicar(erro))

        threading.Thread(target=fio, daemon=True).start()

    def _chave_testada(self, erro: str) -> None:
        primeira = not self.config.apresentado
        if not erro:
            self._apresentado()
        if erro:
            self.balao.mostrar("", erro, 15)
        elif primeira and not self.ouvido:
            self.balao.mostrar("", "Tudo certo com a chave!", 6)
            QTimer.singleShot(900, self, self.ligar_microfone)
        elif self.ouvido and self.ouvido.vivo:
            self.balao.mostrar("", "Tudo certo. Pode falar comigo.", 6)
        else:
            self.balao.mostrar("", "Tudo certo com a chave. Toque em mim para eu ouvir.", 8)

    def ligar_ao_claude(self) -> bool:
        texto = (
            "Acrescentar o Peek ao aplicativo do Claude?\n\n"
            "Antes, feche o Claude por completo: botão direito no ícone dele, perto do relógio, e Sair. "
            "Aberto, ele pode desfazer a mudança."
        )
        if not sim_ou_nao(texto, "Acrescentar"):
            return False
        try:
            ligar_ao_claude()
        except (OSError, ValueError) as erro:
            self._falhou(f"Não consegui: {erro}")
            return False
        self.balao.mostrar("", "Pronto. Abra o Claude e peça por lá: “usa o Peek para ver o que está aberto”.", 15)
        return True

    # --- a IA e as ferramentas ---

    def _ferramentas(self) -> Ferramentas:
        if not self.ferramentas:
            self.mao = self.mao or Mao()
            f = Ferramentas(self.mao, self.autorizar, self.escolher_arquivo, self.andamento.emit, self._parar.is_set)
            f.quadro, f.pode_ver, f.guardar_nota = self.quadro, self._pode_ver, self._guardar_nota
            f.para_onde = self._para_onde
            f.liberados, f.liberar = set(self.config.liberados), self._liberar
            self.ferramentas = f
        self.ferramentas.devagar = self.config.devagar
        return self.ferramentas

    def _para_onde(self) -> str:
        """Quem recebe o que a IA lê. Vazio quando o modelo roda neste computador."""
        if self.conector:
            return "o aplicativo do Claude"
        aqui = self.config.url.startswith(("http://localhost", "http://127.0.0.1"))
        return "" if aqui else self.config.modelo

    def _pode_ver(self) -> bool:
        if self.config.ver_tela:
            return True
        quem = self._para_onde() or self.config.modelo
        detalhes = [("O que vai", "uma imagem da janela, quando precisar"), ("Para", quem), ("Fica guardada", "não")]
        if self.autorizar("Posso olhar a tela?", detalhes):
            self.config.ver_tela = True
            self.config.salvar()
        return self.config.ver_tela

    def _liberar(self, programa: str) -> None:
        self.config.liberados = sorted({*self.config.liberados, programa})
        self.config.salvar()

    def _proibir(self, programa: str) -> None:
        self.config.liberados = [p for p in self.config.liberados if p != programa]
        self.config.salvar()
        if self.ferramentas:
            self.ferramentas.liberados.discard(programa)

    def _guardar_nota(self, nota: str) -> None:
        self.config.notas = [*[n for n in self.config.notas if n != nota], nota][-60:]
        self.config.salvar()

    def usar_ferramenta(self, nome: str, dados: dict) -> tuple[str, bool, str]:
        """Caminho do aplicativo do Claude. As autorizações são as mesmas."""
        if time.monotonic() - self.interrompido_em < 10:
            return "a pessoa mandou parar. Não continue sem ela pedir", True, ""
        self._parar.clear()
        try:
            f = self._ferramentas()
            if time.monotonic() - self.ultimo_uso > 10:
                f.vez.terminei()  # a pessoa estava conversando no Claude, não interrompendo
            texto, erro = f.usar(nome, dados)
            self.ultimo_uso = time.monotonic()
            return texto, erro, "" if erro else f.imagem
        except ErroMao as falha:
            return explicar(falha), True, ""

    def _agente(self) -> Agente:
        if self.agente:
            return self.agente
        falas = (self._falar, self.pedaco.emit, self.passo.emit)
        comum = {"contexto": self.config.pessoal, "gasto": self.gastos.somar}
        if self.config.url:
            chave = ler_chave("outro")
            self.agente = AgenteCompativel(
                self.config.url, chave, self._ferramentas(), *falas, self.config.modelo, **comum
            )
            return self.agente
        if not self.cliente:
            chave = ler_chave()
            if not chave:
                raise RuntimeError("Falta a chave da IA. Botão direito em mim > Modelo.")
            self.cliente = cliente_do_claude(chave, 90)
        self.agente = Agente(
            self.cliente, self._ferramentas(), *falas, self.config.modelo, self.config.esforco, **comum
        )
        return self.agente

    # --- microfone ---

    def tocar(self) -> None:
        """Um toque: manda parar se estiver trabalhando ou falando; senão, liga ou desliga o microfone."""
        if self.ocupado or (self.voz and self.voz.falando):
            self.interromper()
        else:
            self.alternar_microfone()

    def alternar_microfone(self) -> None:
        if self.ouvido and self.ouvido.vivo:
            self.ouvido.desligar()
            self.config.microfone_ligado = False
            self.config.salvar()
            self.avatar.mudar("dormindo")
            self.balao.mostrar("", "Microfone desligado.", 3)
        else:
            self.ligar_microfone()

    def ligar_microfone(self) -> None:
        if self.preparando or (self.ouvido and self.ouvido.vivo):
            return
        if not self.config.microfone_ligado:
            texto = (
                "Ligar o microfone?\n\nO som é transcrito neste computador e não é gravado. "
                "Só o texto dos pedidos feitos a mim vai para a IA."
            )
            if modelos.faltam():
                texto += "\n\nNa primeira vez, vou baixar cerca de 620 MB."
            if not sim_ou_nao(texto, "Ligar o microfone"):
                self.balao.mostrar("", "Tudo bem. Para escrever, botão direito em mim > Escrever um pedido.", 8)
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
                self.calar,
                eco,
                lambda: self.andamento.emit(SEM_SOM),
            )
            self.voz_pronta.emit(None)
        except Exception as erro:
            self.registro.exception("preparo da voz")
            self.voz_pronta.emit(erro)

    def _voz_pronta(self, erro) -> None:
        self.preparando = False
        if not erro:
            try:
                self.ouvido.ligar()
            except Exception as falha:
                self.registro.exception("microfone")
                erro = falha
        if erro:
            self.avatar.mudar("dormindo")
            self.balao.mostrar("", f"Não consegui ligar a escuta: {erro}", 12)
            return
        self._descansar()
        dica = "Diga “Peek” e o pedido." if self.config.chamar_pelo_nome else "Pode falar."
        self.balao.mostrar("", f"Estou ouvindo. {dica}", 6)

    def _nivel(self, nivel: float, estado: str) -> None:
        if self.avatar.estado == estado:
            self.avatar.ouvir_nivel(nivel)

    def _parcial(self, texto: str) -> None:
        if self.balao.perguntando:
            return
        # Conversa alheia não aparece: só mostra o que é com ele.
        antes = self.atencao.ate
        if self.atencao.filtrar(texto) is not None:
            if not self.ocupado:
                self.avatar.mudar("ouvindo")
                self.balao.mostrar(texto, "")
        else:
            self.atencao.ate = antes

    def _final(self, texto: str, chamou: bool = False) -> None:
        if self.balao.perguntando:
            decisao = resposta(texto, para_enviar=self._voz_vale == "enviar")
            # Ação perigosa só com clique: a voz pode ser de outra pessoa.
            if decisao is False or (decisao and self._voz_vale != "nada"):
                self.decidir("sim" if decisao else "nao")
            return
        if self.ocupado and normalizar(texto) in PARAR:
            self.interromper()  # “para!” vale sem o nome
            return
        pedido = self.atencao.filtrar(texto, chamou)
        if pedido is None:
            return
        if self.ocupado:
            if resposta(texto) is False:
                self.interromper()
            elif pedido and self.agente:
                # Fala no meio do trabalho corrige o rumo, sem começar de novo.
                self.agente.acrescentar(pedido)
                self.balao.mostrar(ouvido=pedido, texto="Certo, vou considerar isso.")
            return
        if not pedido:
            self.avatar.mudar("ouvindo")
            self.balao.mostrar("", "Oi! Pode falar.", 5)
            return
        self.pedir(pedido)

    def _atalho(self) -> None:
        """O atalho do teclado."""
        if self.ocupado:
            self.interromper()
        elif self.ouvido and self.ouvido.vivo:
            self.atencao.prolongar()
            self.avatar.mudar("ouvindo")
            self.balao.mostrar("", "Pode falar.", 5)
        else:
            self.escrever.abrir(self.avatar)

    # --- pedido e resposta ---

    def pedir(self, pedido: str) -> None:
        if self.ocupado:
            if self.agente:
                self.agente.acrescentar(pedido)
                self.balao.mostrar(ouvido=pedido, texto="Certo, vou considerar isso.")
            return
        if self.voz:
            self.voz.parar()
        self._parar.clear()
        self.ocupado, self.resposta = True, ""
        self.avatar.mudar("pensando")
        self.balao.mostrar(pedido, "")
        self.vigia.start(50)
        self.demora.start(1800)
        self.fila.put(pedido)

    def _trabalhar(self) -> None:
        while True:
            pedido = self.fila.get()
            inicio = time.monotonic()
            try:
                if rapido := interpretar(pedido):
                    self.respondeu.emit(self._na_hora(*rapido))
                else:
                    self.respondeu.emit(self._agente().conversar(pedido))
                self.registro.info("pedido atendido em %.1f s", time.monotonic() - inicio)
            except Exception as erro:
                self.registro.exception("pedido")
                self.falhou.emit(explicar(erro))

    def _na_hora(self, acao: str, valor: str) -> str:
        """Comando simples, sem IA. O que age na tela passa pelas mesmas regras."""
        agora = dt.datetime.now()
        dias = "segunda-feira terça-feira quarta-feira quinta-feira sexta-feira sábado domingo".split()
        if acao == "hora":
            return self._dizer(f"São {agora.hour} horas e {agora.minute} minutos.")
        if acao == "data":
            return self._dizer(f"Hoje é {dias[agora.weekday()]}, {agora.day} de {MESES[agora.month - 1]}.")
        if acao == "volume":
            volume(valor)
            return ""
        if acao in ("dormir", "tour"):
            self.faz_na_janela.emit(acao)
            return ""
        if acao == "limpar":
            self.quadro.limpar()
            return ""
        f = self._ferramentas()
        f.novo_pedido(valor)
        if acao == "arrumacao":
            texto, erro = f.usar("organizar_arquivos", {"mudancas": [], "desfazer": True})
            if not erro:
                volta = json.loads(texto)
                resto = f" {len(volta['problemas'])} não deram." if volta["problemas"] else ""
                return self._dizer(f"Pronto, voltei {volta['voltaram']} arquivos para o lugar.{resto}")
        elif acao == "abrir":
            texto, erro = f.usar("abrir_programa", {"nome": valor})
        else:
            janelas = f.situacao()["janelas"]
            alvo = next((j["id"] for j in janelas if j["em_uso"]), None)
            if not alvo:
                return self._dizer("Não sei em qual janela. Clique nela e peça de novo.")
            if acao == "rolar":
                f.usar("ler_tela", {"janela": alvo, "procurar": "\0"})
                texto, erro = f.usar("rolar", {"janela": alvo, "direcao": valor, "quanto": "pagina"})
            elif acao == "janela":
                texto, erro = f.usar("organizar_janela", {"janela": alvo, "acao": valor})
            else:
                texto, erro = f.usar("apertar_teclas", {"janela": alvo, "teclas": valor})
        if erro:
            return self._dizer(f"Não deu: {json.loads(texto)['erro']}.")
        return self._dizer("Abri.") if acao == "abrir" else ""

    def _na_janela(self, acao: str) -> None:
        if acao == "tour":
            self.apresentar()
        elif self.ouvido and self.ouvido.vivo:
            self.alternar_microfone()

    def _dizer(self, texto: str) -> str:
        self.pedaco.emit(texto)
        self._falar(texto)
        return texto

    def _falar(self, frase: str) -> None:
        if self.voz and self.config.falar:
            self.voz.falar(frase)

    def _avisar_demora(self) -> None:
        """Silêncio longo parece defeito. Uma palavrinha mostra que ele ouviu."""
        if self.ocupado and not self.resposta and not self.balao.perguntando:
            self._falar(random.choice(ENQUANTO_ISSO))

    def _passo(self, nome: str) -> None:
        if self.conector:
            self.avatar.mudar("pensando")
            self.vigia.start(50)
        if not self.resposta:
            self.balao.mostrar(texto=PASSOS.get(nome, "Trabalhando…"))

    def _pedaco(self, texto: str) -> None:
        self.resposta += texto
        self.balao.mostrar(texto=self.resposta.strip())
        if self.voz and self.config.falar:
            self.avatar.mudar("falando")

    def _acabou(self) -> None:
        self.ocupado = False
        self.demora.stop()

    def _respondeu(self, texto: str) -> None:
        self._acabou()
        self.atencao.prolongar()
        if self._parar.is_set():
            self.balao.mostrar("", "Parei.", 4)
        elif not texto and not self.conector:
            self.balao.hide()
        if not (self.voz and self.voz.falando):
            self._descansar()

    def _falhou(self, texto: str) -> None:
        self._acabou()
        self._descansar()
        self.balao.mostrar(texto=texto, segundos=15)

    def _descansar(self) -> None:
        if self.ocupado:
            self.avatar.mudar("pensando")
            return
        self.vigia.stop()
        acordado = self.conector or (self.ouvido and self.ouvido.vivo)
        self.avatar.mudar("repouso" if acordado else "dormindo")
        self.atencao.prolongar()
        self.balao.some.start(9000)

    def _vigiar(self) -> None:
        if self.dois_esc.olhar():
            self.interromper()

    def calar(self) -> None:
        """A pessoa começou a falar por cima: ele se cala, mas continua o trabalho."""
        if self.voz:
            self.voz.parar()

    def interromper(self) -> None:
        """Para de falar e abandona o que ainda não fez."""
        self._parar.set()
        self.interrompido_em = time.monotonic()
        if self.agente:
            self.agente.cancelar()
        self.calar()
        if self.ocupado:
            self.balao.mostrar(texto="Parando…")

    def _vidro(self, sim: bool) -> None:
        for janela in (self.avatar, self.balao):
            atravessar(janela, sim)

    # --- autorização: a thread do agente espera a pessoa decidir ---

    def autorizar(self, titulo: str, detalhes: list[tuple[str, str]], sempre: str = "") -> bool | str:
        """Devolve False, True ou "sempre", quando a pessoa libera o programa de uma vez."""
        if self._parar.is_set():
            return False
        self._decidiu.clear()
        self._sim = False
        self.pergunta.emit(titulo, list(detalhes), NOMES.get(sempre, sempre))
        while not self._decidiu.wait(0.1):
            if self._parar.is_set():
                self._sim = False
                self.fecha_pergunta.emit()
                break
        self.registro.info("cartão: %s", self._sim or "não")
        return self._sim

    def _perguntar(self, titulo: str, detalhes: list, sempre: str) -> None:
        palavras = set(normalizar(titulo).split())
        if palavras & (set(PERIGOSOS) - {"enviar"} | {"terminal", "comprar", "site", "executar"}):
            self._voz_vale, dica = "nada", "Só com clique"
        elif "enviar" in palavras:
            self._voz_vale, dica = "enviar", "Clique, ou diga “pode enviar”"
        else:
            self._voz_vale, dica = "sim", "Clique, ou diga “sim”"
        self.avatar.mudar("ouvindo")
        self.balao.perguntar(titulo, detalhes, sempre, dica if self.ouvido and self.ouvido.vivo else "")

    def decidir(self, resposta: str) -> None:
        self._sim = {"sim": True, "sempre": "sempre"}.get(resposta, False)
        self.balao.fechar_pergunta()
        self.avatar.mudar("pensando")
        self._decidiu.set()

    def escolher_arquivo(self) -> str:
        self._decidiu.clear()
        self.pede_arquivo.emit()
        self._decidiu.wait()
        return self._arquivo

    def _escolher(self) -> None:
        filtro = "Planilhas (*.xlsx *.xlsm *.csv)"
        self._arquivo, _ = QFileDialog.getOpenFileName(self.avatar, "Escolha a planilha", "", filtro)
        self._decidiu.set()

    # --- demonstração, sem IA e sem mexer em nada ---

    def apresentar(self) -> None:
        g = QGuiApplication.primaryScreen().geometry()
        dpr = QGuiApplication.primaryScreen().devicePixelRatio()
        ponto = lambda fx, fy: (g.x() + g.width() * dpr * fx, g.y() + g.height() * dpr * fy)  # noqa: E731
        meio, canto = ponto(0.5, 0.42), ponto(0.72, 0.62)
        cenas = (
            (0, "Oi! Eu sou o Peek. Fale comigo ou escreva, e eu uso os programas com você.", None),
            (
                5200,
                "Eu mostro onde fica cada coisa.",
                [
                    {"tipo": "circulo", "pontos": [*meio, 60], "cor": "verde", "texto": "", "mascote": True},
                    {"tipo": "texto", "pontos": [meio[0] + 80, meio[1] - 16], "cor": "branco", "texto": "É aqui!"},
                ],
            ),
            (
                9800,
                "Posso desenhar na tela para explicar.",
                [
                    {"tipo": "seta", "pontos": [*meio, *canto], "cor": "roxo", "texto": ""},
                    {"tipo": "caixa", "pontos": [canto[0], canto[1], 180, 80], "cor": "amarelo", "texto": ""},
                ],
            ),
            (14200, "E antes de salvar, enviar ou apagar, eu sempre pergunto.", None),
        )
        for quando, fala, formas in cenas:

            def cena(fala=fala, formas=formas) -> None:
                self.avatar.mudar("falando")
                self.avatar.ouvir_nivel(0.4)
                self.balao.mostrar("", fala, 5)
                self._falar(fala)
                if formas:
                    self.quadro.mostrar(formas, 4.2)

            QTimer.singleShot(quando, self, cena)
        QTimer.singleShot(18500, self, self._descansar)

    # --- menu ---

    def _menu(self) -> QMenu:
        menu = QMenu()

        def item(destino: QMenu, nome: str, acao, marcado: bool | None = None) -> None:
            novo = QAction(nome, destino)
            if marcado is not None:
                novo.setCheckable(True)
                novo.setChecked(marcado)
            novo.triggered.connect(lambda _=False: acao())
            destino.addAction(novo)

        item(menu, f"Escrever um pedido\t{self.atalho}", lambda: self.escrever.abrir(self.avatar))
        item(menu, "Microfone", self.alternar_microfone, bool(self.ouvido and self.ouvido.vivo))
        item(menu, "Demonstração", self.apresentar)
        menu.addSeparator()
        m = menu.addMenu("Modelo")
        for nome, modelo in MODELOS.items():
            ativo = self.config.modelo == modelo and not self.config.url
            item(m, nome, lambda x=modelo: self._escolher_claude(x), ativo)
        item(m, "Gemini, com a sua chave", self.usar_gemini, self.config.url == GEMINI[1])
        item(m, "Outro: Ollama…", self.pedir_outro_modelo, bool(self.config.url) and self.config.url != GEMINI[1])
        m.addSeparator()
        item(m, "Trocar a chave do Claude", self.pedir_chave)
        item(m, "Usar no aplicativo do Claude, com o meu plano", self.ligar_ao_claude)
        a = menu.addMenu("Ajustes")
        item(a, "O que eu sei de você…", self.abrir_ajustes)
        item(a, "Só atender pelo nome", lambda: self._trocar("chamar_pelo_nome"), self.config.chamar_pelo_nome)
        item(a, "Responder em voz alta", lambda: self._trocar("falar"), self.config.falar)
        item(a, "Pode olhar a tela", lambda: self._trocar("ver_tela"), self.config.ver_tela)
        item(a, "Clicar devagar, para eu acompanhar", lambda: self._trocar("devagar"), self.config.devagar)
        if self.config.liberados:
            livres = a.addMenu("Programas com “sempre”")
            for p in self.config.liberados:
                nome = f"ler a pasta {Path(p[4:]).name}" if p.startswith("ler ") else NOMES.get(p, p)
                item(livres, nome, lambda x=p: self._proibir(x), True)
        if getattr(sys, "frozen", False) and sys.platform == "win32":
            ligado = abrir_com_o_windows()
            item(a, "Abrir junto com o Windows", lambda: abrir_com_o_windows(not ligado), ligado)
        item(a, "Copiar diagnóstico", self.copiar_diagnostico)
        menu.addSeparator()
        rodape = menu.addAction(self.gastos.hoje())
        rodape.setEnabled(False)
        item(menu, "Sair", self.sair)
        self._menu_aberto = menu  # sem guardar, o Qt apaga o menu
        return menu

    def _escolher_claude(self, modelo: str) -> None:
        if not self.cliente and not ler_chave() and not self.pedir_chave():
            return
        self.trocar_modelo(modelo)

    def abrir_menu(self, ponto: QPoint | QPointF) -> None:
        menu = self._menu()
        menu.popup(ponto.toPoint() if isinstance(ponto, QPointF) else ponto)
        menu.activateWindow()  # sem isso, no Windows, o menu não fecha ao clicar fora

    def abrir_ajustes(self) -> None:
        janela = Ajustes(self.config.instrucoes, self.config.notas)
        if janela.exec():
            self.config.instrucoes, self.config.notas = janela.resultado()
            self.config.salvar()
            if self.agente and not self.ocupado:
                self.agente.recomecar()

    def copiar_diagnostico(self) -> None:
        extra = {
            "endereço": "outro" if self.config.url else "Claude",
            "microfone": bool(self.ouvido and self.ouvido.vivo),
            "eco": bool(self.ouvido and self.ouvido.eco and self.ouvido.eco.ativo),
            "atalho": self.atalho or "nenhum",
        }
        with contextlib.suppress(ErroMao):
            extra["agent-desktop"] = ".".join(map(str, (self.mao or Mao()).versao()))
        QGuiApplication.clipboard().setText(registro.diagnostico(self.config.modelo, extra))
        self.balao.mostrar("", "Copiei. É só colar onde for pedir ajuda.", 6)

    def _trocar(self, nome: str) -> None:
        setattr(self.config, nome, not getattr(self.config, nome))
        self.atencao.exigir_nome = self.config.chamar_pelo_nome
        self.config.salvar()

    def sair(self) -> None:
        if not self.conector:
            casa = self.avatar.casa or self.avatar.pos()
            self.config.x, self.config.y = casa.x(), casa.y()
            self.config.salvar()
        if self.ouvido:
            self.ouvido.desligar()
        QApplication.quit()


def cliente_do_claude(chave: str, prazo: float):
    import anthropic

    # Os certificados do próprio Windows: rede de empresa costuma ter um que só está lá.
    rede = anthropic.DefaultHttpxClient(verify=ssl.create_default_context())
    return anthropic.Anthropic(api_key=chave, timeout=prazo, max_retries=2, http_client=rede)


def explicar(erro: Exception) -> str:
    if isinstance(erro, ErroMao):
        return f"{erro.mensagem}. {erro.sugestao}".strip()
    if isinstance(erro, RuntimeError):
        texto = str(erro)
        return texto[:1].upper() + texto[1:] + ("" if texto.endswith(".") else ".")
    return {
        "AuthenticationError": "A chave do Claude não foi aceita. Confira em Modelo > Trocar a chave.",
        "PermissionDeniedError": "Essa chave não tem acesso a esse modelo do Claude.",
        "NotFoundError": "Essa conta não tem esse modelo do Claude. Escolha outro em Modelo.",
        "RateLimitError": "O limite de uso do Claude foi atingido. Tente daqui a pouco.",
        "BadRequestError": "O Claude recusou o pedido. Se for falta de crédito, confira em platform.claude.com.",
        "APIConnectionError": "Sem conexão com o Claude. Confira a internet.",
        "APITimeoutError": "O Claude demorou demais para responder. Tente de novo.",
        "OverloadedError": "O Claude está sobrecarregado agora. Tente de novo em um minuto.",
    }.get(type(erro).__name__, f"Deu errado: {erro}")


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
    trava = QLockFile(str(pasta_de_dados() / "aberto.lock"))
    if not trava.tryLock(200):
        aviso("O Peek já está aberto. Procure o mascote na tela ou o ícone perto do relógio.")
        return 0
    assistente = Assistente()
    assistente.mostrar()
    return app.exec()
