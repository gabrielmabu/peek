"""O celular como microfone do Piko, na mesma rede.

O computador mostra um QR code com o endereço dele na rede e uma chave. A chave vai depois do #, a parte do endereço que
o navegador não manda para ninguém. Quem tem a chave fala com o Piko. Quem só está na mesma rede não lê nem manda nada:
as mensagens vão cifradas e assinadas com ela.

A cifra é feita aqui e na página, com HMAC-SHA256, porque o navegador só oferece a dele em endereço https, e o de uma
rede local não tem certificado. Uma chave gera a sequência que cifra, e outra assina o que foi cifrado.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import secrets
import socket
import sys
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORTA = 7456  # PIKO, no teclado de um telefone
ESPERA = 20  # segundos que o celular fica na linha, à espera de novidade
PRESENTE = ESPERA + 15  # sem ouvir dele por esse tempo, não está mais com a página aberta
MAIOR = 32_000  # bytes de uma mensagem
NA_LINHA = 24  # conversas ao mesmo tempo. Cada celular usa duas
SAL, SELO = 16, 32
PAGINA = Path(__file__).with_name("celular.html")
CABECALHOS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def nova_chave() -> str:
    return secrets.token_urlsafe(16)


def _hmac(chave: bytes, *partes: bytes) -> bytes:
    return hmac.digest(chave, b"".join(partes), hashlib.sha256)


class Cofre:
    """Fecha e abre as mensagens. A ida e a volta têm chaves próprias: a resposta de uma não serve de pedido."""

    def __init__(self, chave: str):
        raiz = hashlib.sha256(b"piko:" + chave.encode()).digest()
        self.chaves = {
            lado: (_hmac(raiz, lado.encode(), b":cifra"), _hmac(raiz, lado.encode(), b":selo"))
            for lado in ("ida", "volta")
        }

    @staticmethod
    def _cifrar(chave: bytes, sal: bytes, dados: bytes) -> bytes:
        blocos = range(-(-len(dados) // 32))
        sequencia = b"".join(_hmac(chave, sal, n.to_bytes(4, "big")) for n in blocos)[: len(dados)]
        return (int.from_bytes(dados, "big") ^ int.from_bytes(sequencia, "big")).to_bytes(len(dados), "big")

    def fechar(self, lado: str, dados: dict, junto: bytes = b"") -> bytes:
        """`junto`: o sal do pedido, na resposta. Uma resposta velha não vale para um pedido novo."""
        cifra, selo = self.chaves[lado]
        sal = secrets.token_bytes(SAL)
        fechado = self._cifrar(cifra, sal, json.dumps(dados, ensure_ascii=False).encode())
        return sal + fechado + _hmac(selo, sal, junto, fechado)

    def abrir(self, lado: str, pacote: bytes, junto: bytes = b"") -> tuple[bytes, dict]:
        """(o sal, o que veio). ValueError se não foi fechado com esta chave."""
        cifra, selo = self.chaves[lado]
        sal, fechado, assinado = pacote[:SAL], pacote[SAL:-SELO], pacote[-SELO:]
        if len(pacote) <= SAL + SELO or not hmac.compare_digest(assinado, _hmac(selo, sal, junto, fechado)):
            raise ValueError("não foi fechado com esta chave")
        dados = json.loads(self._cifrar(cifra, sal, fechado))
        if not isinstance(dados, dict):
            raise ValueError("não é uma mensagem do Piko")
        return sal, dados


def enderecos() -> list[str]:
    """Os endereços deste computador na rede, do mais provável para o menos."""
    achados = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("203.0.113.1", 9))  # não manda nada: só diz por qual placa ele sairia
            achados.append(s.getsockname()[0])
    except OSError:
        pass  # sem internet, a rede da casa ainda serve
    try:
        outros = socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        outros = []
    # O Hyper-V, o WSL e o VirtualBox criam redes que só existem dentro do computador, e nelas ele é o número 1.
    achados += sorted(outros, key=lambda e: e.endswith(".1"))
    return [e for e in dict.fromkeys(achados) if _de_perto(e) and not e.startswith(("127.", "169.254."))]


def _de_perto(endereco: str) -> bool:
    """Da mesma rede, ou de uma rede privada entre aparelhos da pessoa. Da internet, não."""
    ip = ipaddress.ip_address(endereco)
    return ip.is_private or ip in ipaddress.ip_network("100.64.0.0/10")


class Celular:
    """A porta por onde o celular entra. Não sabe nada do Assistente: só recebe pedidos e conta como ele está."""

    def __init__(
        self,
        chave: str,
        receber: Callable[[dict], None],
        icone: bytes = b"",
        porta: int | None = None,
        onde: str = "0.0.0.0",
    ):
        self.chave, self.receber, self.icone, self.onde = chave, receber, icone, onde
        self.porta = PORTA if porta is None else porta
        self.cofre = Cofre(chave)
        self.vida = secrets.token_hex(8)  # um pedido gravado ontem não vale hoje
        self.usados: set[bytes] = set()
        self.agora: dict = {}
        self.versao = 0
        self.mudou = threading.Condition()
        self.visto = -PRESENTE
        self.vagas = threading.BoundedSemaphore(NA_LINHA)
        self.servidor: ThreadingHTTPServer | None = None

    def ligar(self) -> None:
        if self.servidor:
            return
        for porta in (self.porta, 0):  # ocupada, qualquer outra serve
            try:
                self.servidor = _Servidor((self.onde, porta), _atendente(self))
                break
            except OSError:
                if not porta:
                    raise
        self.porta = self.servidor.server_port
        threading.Thread(target=self.servidor.serve_forever, daemon=True, name="celular").start()

    def desligar(self) -> None:
        servidor, self.servidor = self.servidor, None
        if servidor:
            servidor.shutdown()
            servidor.server_close()
            with self.mudou:
                self.mudou.notify_all()

    def link(self, endereco: str) -> str:
        return f"http://{endereco}:{self.porta}/#{self.chave}"

    @property
    def presente(self) -> bool:
        """Há um celular com a página aberta."""
        return time.monotonic() - self.visto < PRESENTE

    def publicar(self, agora: dict) -> None:
        with self.mudou:
            if agora != self.agora:
                self.agora, self.versao = agora, self.versao + 1
                self.mudou.notify_all()

    def atender(self, pacote: bytes) -> bytes:
        sal, dito = self.cofre.abrir("ida", pacote)
        self.visto = time.monotonic()
        if dito.get("o") == "ver":
            return self.cofre.fechar("volta", self._esperar(dito), sal)
        with self.mudou:
            repetido = dito.get("vida") != self.vida or sal in self.usados
            self.usados.add(sal)
        if not repetido:
            self.receber(dito)
        return self.cofre.fechar("volta", {"vida": self.vida, "certo": not repetido}, sal)

    def _esperar(self, dito: dict) -> dict:
        """Segura a resposta até haver novidade. Assim o celular sabe na hora, sem perguntar toda hora."""
        with self.mudou:
            ja_viu = dito.get("n") if dito.get("vida") == self.vida else None
            self.mudou.wait_for(lambda: self.versao != ja_viu or not self.servidor, ESPERA)
            if not self.servidor:
                raise ConnectionError("desligado")
            self.visto = time.monotonic()
            return {"vida": self.vida, "n": self.versao, **self.agora}


class _Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # No Windows, reaproveitar o endereço deixaria outro programa abrir a mesma porta e ficar no lugar do Piko.
    allow_reuse_address = sys.platform != "win32"

    def handle_error(self, request, client_address) -> None:
        """O celular fechou a página no meio de uma resposta: não é defeito."""


def _atendente(dono: Celular) -> type[BaseHTTPRequestHandler]:
    class Atendente(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = ESPERA + 10
        server_version, sys_version = "Piko", ""

        def log_message(self, *_) -> None:
            pass

        def _responder(self, codigo: int, corpo: bytes = b"", tipo: str = "application/octet-stream") -> None:
            self.send_response(codigo)
            for nome, valor in {"Content-Type": tipo, "Content-Length": str(len(corpo)), **CABECALHOS}.items():
                self.send_header(nome, valor)
            if codigo >= 400:
                self.close_connection = True
                self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(corpo)

        def do_GET(self) -> None:
            if not _de_perto(self.client_address[0]):
                self._responder(403)
            elif self.path == "/":
                self._responder(200, PAGINA.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/icone.png" and dono.icone:
                self._responder(200, dono.icone, "image/png")
            else:
                self._responder(404)

        def do_POST(self) -> None:
            if not dono.servidor:  # a conversa que já estava aberta também acaba quando ele desliga
                return self._responder(503)
            tamanho = self.headers.get("Content-Length") or ""
            if not _de_perto(self.client_address[0]) or not tamanho.isdigit() or int(tamanho) > MAIOR:
                return self._responder(403)
            if not dono.vagas.acquire(blocking=False):
                return self._responder(503)
            try:
                resposta = dono.atender(self.rfile.read(int(tamanho)))
            except ValueError:  # outra chave: o QR code foi trocado, ou quem chamou não o tem
                time.sleep(0.5)
                return self._responder(403)
            except ConnectionError:
                return self._responder(503)
            finally:
                dono.vagas.release()
            self._responder(200, resposta)

    return Atendente
