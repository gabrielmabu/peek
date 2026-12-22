"""Teclado de verdade e respeito a quem está no computador.

O agent-desktop só digita em campo que ele reconhece. Para tabela de ERP,
jogo ou janela desenhada pelo próprio programa, a tecla precisa ir para quem
está com o foco. Aqui a janela é conferida antes de cada pedaço de texto.
"""

from __future__ import annotations

import contextlib
import re
import subprocess
import sys
import time

NO_WINDOWS = sys.platform == "win32"


class PessoaNoComando(Exception):
    """A pessoa mexeu no mouse ou no teclado. Quem manda é ela."""

    def __init__(self):
        super().__init__("a pessoa está usando o mouse ou o teclado. Olhe a tela de novo antes de continuar")


if NO_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _u = ctypes.windll.user32
    _k = ctypes.windll.kernel32

    class _Teclado(ctypes.Structure):
        _fields_ = [
            ("tecla", wintypes.WORD),
            ("codigo", wintypes.WORD),
            ("marcas", wintypes.DWORD),
            ("hora", wintypes.DWORD),
            ("extra", ctypes.c_size_t),
        ]

    class _Mouse(ctypes.Structure):
        _fields_ = [
            ("x", wintypes.LONG),
            ("y", wintypes.LONG),
            ("dados", wintypes.DWORD),
            ("marcas", wintypes.DWORD),
            ("hora", wintypes.DWORD),
            ("extra", ctypes.c_size_t),
        ]

    class _Uniao(ctypes.Union):
        _fields_ = [("teclado", _Teclado), ("mouse", _Mouse)]

    class _Entrada(ctypes.Structure):
        _fields_ = [("tipo", wintypes.DWORD), ("u", _Uniao)]

    class _Ultima(ctypes.Structure):
        _fields_ = [("tamanho", wintypes.UINT), ("hora", wintypes.DWORD)]

    def _mandar(eventos: list[tuple[int, int, int]]) -> None:
        lista = (_Entrada * len(eventos))()
        for entrada, (tecla, codigo, marcas) in zip(lista, eventos, strict=True):
            entrada.tipo = 1
            entrada.u.teclado = _Teclado(tecla, codigo, marcas, 0, 0)
        if _u.SendInput(len(lista), lista, ctypes.sizeof(_Entrada)) != len(lista):
            raise OSError("o Windows recusou o teclado. O programa pode estar como administrador")

    def _dono(janela) -> int:
        pid = wintypes.DWORD()
        _u.GetWindowThreadProcessId(janela, ctypes.byref(pid))
        return pid.value

    def janela_da_frente() -> int:
        """Processo do programa em uso. Aplicativo da loja da Microsoft fica dentro de uma moldura de outro processo."""
        frente = _u.GetForegroundWindow()
        moldura, dentro = _dono(frente), None
        while dentro := _u.FindWindowExW(frente, dentro, "Windows.UI.Core.CoreWindow", None):
            if _dono(dentro) != moldura:
                return _dono(dentro)
        return moldura

    def _parado_ha() -> tuple[int, int]:
        """(hora da última entrada, hora de agora), no relógio do Windows em milissegundos."""
        dados = _Ultima(ctypes.sizeof(_Ultima), 0)
        _u.GetLastInputInfo(ctypes.byref(dados))
        return dados.hora, _k.GetTickCount() & 0xFFFFFFFF

    _u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    _u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p

    @contextlib.contextmanager
    def _pixels_reais():
        """Com a tela em 125% ou 150%, o Windows só fala em pixels de verdade com quem pede."""
        antes = _u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # por monitor, versão 2
        try:
            yield
        finally:
            if antes:
                _u.SetThreadDpiAwarenessContext(antes)

    def mouse_em() -> tuple[int, int]:
        ponto = wintypes.POINT()
        with _pixels_reais():
            _u.GetCursorPos(ctypes.byref(ponto))
        return ponto.x, ponto.y

    _u.WindowFromPoint.argtypes = [wintypes.POINT]
    _u.WindowFromPoint.restype = _u.GetForegroundWindow.restype = _u.GetAncestor.restype = ctypes.c_void_p
    _u.GetAncestor.argtypes = [ctypes.c_void_p, wintypes.UINT]
    _u.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    _u.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    _u.FindWindowExW.restype = ctypes.c_void_p
    _u.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]

    def ponto_livre(x: float, y: float, janela: str) -> bool:
        """O clique nesse ponto cairia nessa janela, ou num menu dela?"""
        alvo = int(janela.removeprefix("w-"))  # o agent-desktop usa o número da janela no Windows
        with _pixels_reais():
            embaixo = _u.WindowFromPoint(wintypes.POINT(round(x), round(y)))
        if not embaixo:
            return False
        if _u.GetAncestor(embaixo, 3) == _u.GetAncestor(alvo, 3):  # GA_ROOTOWNER
            return True
        # Menu e lista aberta costumam ser janelas soltas do mesmo programa, sem barra de título.
        solta = _u.GetAncestor(embaixo, 2)  # GA_ROOT
        com_titulo = _u.GetWindowLongW(solta, -16) & 0x00C00000 == 0x00C00000  # GWL_STYLE e WS_CAPTION
        return _dono(solta) == _dono(alvo) and not com_titulo

    _u.SendMessageTimeoutW.argtypes = [
        ctypes.c_void_p, wintypes.UINT, ctypes.c_size_t, ctypes.c_void_p, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
    ]  # fmt: skip
    _u.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    _u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    _VISITA = ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p)
    _u.EnumChildWindows.argtypes = [ctypes.c_void_p, _VISITA, ctypes.c_void_p]

    def _perguntar(janela, mensagem: int, numero: int = 0, destino=None) -> int:
        """Pergunta a um controle. -1 se ele não responder logo: programa travado não pode travar o Piqui."""
        volta = ctypes.c_ssize_t()
        foi = _u.SendMessageTimeoutW(janela, mensagem, numero, destino, 2, 300, ctypes.byref(volta))
        return volta.value if foi else -1

    def _opcoes_de(janela) -> tuple[str, ...]:
        achadas = []
        for i in range(min(_perguntar(janela, 0x0146), 200)):  # CB_GETCOUNT
            tamanho = _perguntar(janela, 0x0149, i)  # CB_GETLBTEXTLEN
            if not 0 <= tamanho < 1000:
                return ()
            texto = ctypes.create_unicode_buffer(tamanho + 1)
            _perguntar(janela, 0x0148, i, ctypes.cast(texto, ctypes.c_void_p))  # CB_GETLBTEXT
            if not texto.value.isprintable():
                return ()  # lista desenhada pelo programa: isto não é texto
            achadas.append(texto.value)
        return tuple(dict.fromkeys(a for a in achadas if a.strip()))

    def opcoes_das_listas(janela: str) -> list[tuple[int, int, int, int, tuple[str, ...]]]:
        """(esquerda, topo, direita, base, opções) das listas. Por acessibilidade, só com a lista aberta."""
        achadas = []

        def visitar(filho, _):
            classe, r = ctypes.create_unicode_buffer(256), wintypes.RECT()
            _u.GetClassNameW(filho, classe, 256)
            if "combobox" in classe.value.lower() and _u.IsWindowVisible(ctypes.c_void_p(filho)):
                _u.GetWindowRect(filho, ctypes.byref(r))
                if opcoes := _opcoes_de(filho):
                    achadas.append((r.left, r.top, r.right, r.bottom, opcoes))
            return True

        with _pixels_reais():
            _u.EnumChildWindows(int(janela.removeprefix("w-")), _VISITA(visitar), None)
        return achadas

    def esc_apertado() -> bool:
        return bool(_u.GetAsyncKeyState(0x1B) & 0x8000)

    def _clicou() -> bool:
        """Algum botão do mouse foi apertado desde a última vez que perguntamos?"""
        return any([_u.GetAsyncKeyState(b) & 0x8001 for b in (1, 2, 4)])  # lista: precisa zerar os três

    def som(acao: str) -> None:
        """As teclas de volume e de música do teclado. O Windows entrega a quem está tocando, mesmo em segundo plano."""
        teclas = {"mudo": 0xAD, "abaixar": 0xAE, "aumentar": 0xAF, "proxima": 0xB0, "anterior": 0xB1, "pausar": 0xB3}
        for _ in range(5 if acao in ("abaixar", "aumentar") else 1):
            _mandar([(teclas[acao], 0, 0), (teclas[acao], 0, 2)])

    TECLAS = {"tab": 0x09, "enter": 0x0D, "down": 0x28}
    SHIFT = 0x10

    def _escrever(texto: str) -> None:
        eventos = []
        bruto = texto.encode("utf-16-le")
        for i in range(0, len(bruto), 2):
            codigo = int.from_bytes(bruto[i : i + 2], "little")
            eventos += [(0, codigo, 4), (0, codigo, 6)]  # KEYEVENTF_UNICODE, e soltar
        _mandar(eventos)

    def _tecla(nome: str) -> None:
        nome, com_shift = nome.removeprefix("shift+"), nome.startswith("shift+")
        codigo = _u.MapVirtualKeyW(TECLAS[nome], 0)  # programa antigo lê o código físico, não o virtual
        toque = [(TECLAS[nome], codigo, 0), (TECLAS[nome], codigo, 2)]
        if com_shift:
            fisico = _u.MapVirtualKeyW(SHIFT, 0)
            toque = [(SHIFT, fisico, 0), *toque, (SHIFT, fisico, 2)]
        _mandar(toque)

else:

    def _x(*args: str) -> str:
        with contextlib.suppress(FileNotFoundError):
            return subprocess.run(["xdotool", *args], capture_output=True, text=True, check=False).stdout.strip()
        return ""

    def janela_da_frente() -> int:
        return int(_x("getactivewindow", "getwindowpid") or 0)

    def _parado_ha() -> tuple[int, int]:
        return 0, 1_000_000

    def mouse_em() -> tuple[int, int]:
        achado = re.findall(r"-?\d+", _x("getmouselocation"))
        return (int(achado[0]), int(achado[1])) if len(achado) > 1 else (-1, -1)

    def ponto_livre(x: float, y: float, janela: str) -> bool:
        return True

    def opcoes_das_listas(janela: str) -> list[tuple[int, int, int, int, tuple[str, ...]]]:
        return []

    def esc_apertado() -> bool:
        return False

    def _clicou() -> bool:
        return False

    def som(acao: str) -> None:
        raise OSError("som só no Windows")

    def _escrever(texto: str) -> None:
        # O xdotool troca o mapa do teclado a cada letra acentuada, e o programa precisa de tempo para notar.
        for pedaco in re.findall(r"[ -~]+|[^ -~]", texto):
            _x("type", "--clearmodifiers", "--delay", "4" if pedaco.isascii() else "60", "--", pedaco)
            if not pedaco.isascii():
                time.sleep(0.06)

    def _tecla(nome: str) -> None:
        _x("key", {"tab": "Tab", "enter": "Return", "down": "Down", "shift+enter": "shift+Return"}[nome])


class Vez:
    """De quem é a vez de mexer: a pessoa sempre ganha.

    Se ela só passou o mouse, basta esperar ela parar. Se clicou ou digitou, a
    tela pode ter mudado, e quem pediu a ação precisa olhar de novo.
    """

    def __init__(self, entrada=None, cursor=None, clicou=None):
        self.entrada = entrada or _parado_ha
        self.cursor = cursor or mouse_em
        self.clicou = clicou or _clicou
        self.nossa = 0  # hora em que a nossa última ação terminou
        self.onde = (-1, -1)

    def esperar(self, paciencia: float = 20) -> None:
        mudou = mexeu = False
        limite = time.monotonic() + paciencia
        while True:
            ultima, agora = self.entrada()
            if ultima <= self.nossa + 120:
                break
            mexeu = True
            # Entrada sem o cursor sair do lugar é teclado.
            mudou = mudou or self.clicou() or self.cursor() == self.onde
            if agora - ultima > (900 if mudou else 350):
                break
            if time.monotonic() > limite:
                mudou = True
                break
            time.sleep(0.08)
        if mexeu:
            self.terminei()
        if mudou:
            raise PessoaNoComando

    def terminei(self) -> None:
        self.nossa = self.entrada()[1]
        self.onde = self.cursor()
        self.clicou()  # zera a marca dos nossos próprios cliques


def digitar(texto: str, pid: int, nova_linha: str = "shift+enter") -> None:
    """Digita em quem está com o foco, conferindo a janela a cada pedaço.

    Quebra de linha vira Shift+Enter: em conversa, Enter sozinho enviaria.
    """
    for n, linha in enumerate(texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")):
        if n:
            tecla(nova_linha, pid)
        for i in range(0, len(linha), 40):
            _conferir(pid)
            _escrever(linha[i : i + 40])
            time.sleep(0.02)


def tecla(nome: str, pid: int) -> None:
    _conferir(pid)
    _tecla(nome)
    time.sleep(0.03)


def _conferir(pid: int) -> None:
    if janela_da_frente() != pid:
        raise PessoaNoComando
