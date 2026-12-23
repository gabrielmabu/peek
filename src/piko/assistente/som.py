"""Ouvido e voz: microfone, detecção de fala, transcrição, fala e cancelamento de eco."""

from __future__ import annotations

import contextlib
import queue
import threading
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future

import numpy as np

from ..texto import normalizar
from . import modelos
from .atencao import HA_FALA, PARAR, tirar_nome

TAXA = 16000
QUADRO = 160  # 10 ms
ESPERA = 4  # segundos de microfone aberto à espera da internet, para quem fez uma pausa no meio da frase


def nome_do_microfone() -> str:
    """Como ele aparece no Windows. Vazio se não der para saber."""
    with contextlib.suppress(Exception):
        import sounddevice as sd

        return str(sd.query_devices(kind="input")["name"])
    return ""


def tem_microfone(renovar: bool = True) -> bool:
    """Falso só quando o Windows diz que não há nenhum. Na dúvida, quem tentar abrir descobre.

    `renovar`: a lista é de quando o programa abriu, e a pessoa pode ter ligado um depois. Não vale com som tocando."""
    try:
        import sounddevice as sd

        for vez in range(2 if renovar else 1):
            if vez:
                sd._terminate()
                sd._initialize()
            if any(d["max_input_channels"] for d in sd.query_devices()):
                return True
        return False
    except Exception:
        return True


class Eco:
    """Tira do microfone a voz do próprio Piko (WebRTC). Sem a biblioteca, avisa que não dá."""

    def __init__(self):
        try:
            from livekit import rtc
        except ImportError:
            self.ativo = False
            return
        self.rtc = rtc
        self.filtro = rtc.AudioProcessingModule(
            echo_cancellation=True, noise_suppression=True, high_pass_filter=True, auto_gain_control=True
        )
        self.trava = threading.Lock()
        self.ativo = True

    def _quadro(self, amostras: np.ndarray, taxa: int):
        inteiros = (np.clip(amostras, -1, 1) * 32767).astype(np.int16)
        return self.rtc.AudioFrame(inteiros.tobytes(), taxa, 1, len(inteiros))

    def tocado(self, amostras: np.ndarray, taxa: int) -> None:
        if self.ativo:
            with self.trava:
                self.filtro.process_reverse_stream(self._quadro(amostras, taxa))

    def limpar(self, amostras: np.ndarray, atraso_ms: int) -> np.ndarray:
        if not self.ativo:
            return amostras
        quadro = self._quadro(amostras, TAXA)
        with self.trava:
            self.filtro.set_stream_delay_ms(atraso_ms)
            self.filtro.process_stream(quadro)
        return np.frombuffer(quadro.data, dtype=np.int16).astype(np.float32) / 32768


class Transcritor:
    local = True

    def __init__(self, fios: int = 2):
        import sherpa_onnx

        p = modelos.pasta() / modelos.OUVIR
        self.motor = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(p / "encoder.int8.onnx"),
            decoder=str(p / "decoder.int8.onnx"),
            joiner=str(p / "joiner.int8.onnx"),
            tokens=str(p / "tokens.txt"),
            num_threads=fios,
            model_type="nemo_transducer",
        )

    def transcrever(self, amostras: np.ndarray) -> str:
        fluxo = self.motor.create_stream()
        fluxo.accept_waveform(TAXA, amostras)
        self.motor.decode_stream(fluxo)
        return fluxo.result.text.strip()


class Ouvido:
    """Recebe áudio em quadros de 10 ms e chama `parcial` durante a fala e `final` no fim dela.

    `final` recebe o texto e se o nome só foi percebido na segunda escuta. Se o transcritor não é local, cada chamada
    manda som para fora: não há parciais nem segunda escuta, e quem liga e desliga o microfone é a vez da pessoa.
    """

    transcrevendo = 0.0  # desde quando, ou zero
    levou = 0.0  # segundos para transformar a última frase em texto

    def __init__(
        self,
        transcritor,
        parcial: Callable[[str], None],
        final: Callable[[str, bool], None],
        nivel: Callable[[float], None] = lambda _: None,
        falando: Callable[[], bool] = lambda: False,
        interromper: Callable[[], None] = lambda: None,
        eco: Eco | None = None,
        mudo: Callable[[], None] = lambda: None,
        falhou: Callable[[str], None] = lambda _: None,
    ):
        import sherpa_onnx

        ajuste = sherpa_onnx.VadModelConfig()
        ajuste.silero_vad.model = str(modelos.pasta() / modelos.VAD)
        ajuste.silero_vad.threshold = 0.5
        self.local = transcritor.local
        # Pela internet, cada pausa vira um pedido separado. Espera um pouco mais para a frase chegar inteira.
        ajuste.silero_vad.min_silence_duration = 0.6 if self.local else 0.9
        ajuste.silero_vad.min_speech_duration = 0.2
        ajuste.silero_vad.max_speech_duration = 25
        ajuste.sample_rate = TAXA
        self.vad = sherpa_onnx.VoiceActivityDetector(ajuste, buffer_size_in_seconds=60)
        self.pausa = None  # percebe a pausa antes: a transcrição já vai saindo enquanto se confirma que a frase acabou
        if not self.local:
            ajuste.silero_vad.min_silence_duration = 0.4
            self.pausa = sherpa_onnx.VoiceActivityDetector(ajuste, buffer_size_in_seconds=60)
        self.adiantada: Future | None = None
        self.transcritor, self.parcial, self.final = transcritor, parcial, final
        self.nivel, self.falando, self.interromper = nivel, falando, interromper
        self.eco, self.mudo, self.falhou = eco, mudo, falhou
        self.zeros = 0  # quadros seguidos de silêncio absoluto desde que ligou
        self.atraso_ms = 80
        self.fila: queue.Queue = queue.Queue(maxsize=3000)
        self.antes: deque = deque(maxlen=40)  # 0,4 s antes de a fala ser percebida
        self.fala: list[np.ndarray] = []
        self.ultimo_parcial = 0.0
        self.fluxo = self.fio = None
        self.vivo = False
        self.vez = 0  # muda quando a pessoa desliga: o que ainda estava sendo transcrito não vale mais

    @property
    def em_fala(self) -> bool:
        """Alguém está no meio de uma frase, ou ela acabou de ir para a transcrição."""
        return bool(self.fala) or bool(self.transcrevendo and time.monotonic() - self.transcrevendo < ESPERA)

    def ligar(self) -> None:
        import sounddevice as sd

        if self.vivo:
            return
        self.zeros = 0
        self.fluxo = sd.InputStream(
            samplerate=TAXA, channels=1, dtype="float32", blocksize=QUADRO, callback=self._chegou
        )
        self.vivo = True
        try:
            self.fluxo.start()
        except Exception:
            self.vivo = False
            raise
        self.atraso_ms = min(500, int(self.fluxo.latency * 1000) + 60)
        if not self.fio:
            self.fio = threading.Thread(target=self._trabalhar, daemon=True, name="ouvido")
            self.fio.start()

    def desligar(self, largar: bool = True) -> None:
        """`largar` falso fecha o microfone, mas ainda entrega a frase que está sendo transcrita."""
        self.vivo = False
        self.vez += largar
        if self.fluxo:
            self.fluxo.close()
            self.fluxo = None
        with contextlib.suppress(queue.Empty):
            while True:
                self.fila.get_nowait()
        self.fila.put_nowait(None)
        self.nivel(0)

    def _chegou(self, dados, *_):
        try:
            self.fila.put_nowait(dados[:, 0].copy())
        except queue.Full:
            pass  # computador sobrecarregado: perde áudio, não trava

    def _trabalhar(self) -> None:
        while True:
            quadro = self.fila.get()
            if quadro is None:  # desligou: a próxima vez começa do zero
                self.vad.reset()
                if self.pausa:
                    self.pausa.reset()
                self.adiantada = None
                self.fala = []
                self.antes.clear()
                continue
            if self.zeros >= 0:
                # Microfone de verdade sempre tem algum ruído. Zero puro é o Windows bloqueando.
                self.zeros = -1 if quadro.any() else self.zeros + 1
                if self.zeros == 500:
                    self.mudo()
            self.processar(quadro)

    def processar(self, quadro: np.ndarray) -> None:
        if self.eco and self.eco.ativo:
            quadro = self.eco.limpar(quadro, self.atraso_ms)
        elif self.falando():
            quadro = np.zeros_like(quadro)  # sem cancelar eco, não escuta enquanto fala
        self.nivel(min(1.0, float(np.sqrt(np.mean(quadro**2))) * 9))
        self.vad.accept_waveform(quadro)
        if self.vad.is_speech_detected():
            if not self.fala:
                self.fala = list(self.antes)
                self.ultimo_parcial = time.monotonic() if self.local else 0.0
            self.fala.append(quadro)
            if time.monotonic() - self.ultimo_parcial > 0.5 and len(self.fala) < 1500:
                texto = self.transcritor.transcrever(np.concatenate(self.fala)) if self.local else HA_FALA
                self.ultimo_parcial = time.monotonic()
                if texto:
                    if self.local and self.falando() and (len(texto.split()) >= 2 or normalizar(texto) in PARAR):
                        self.interromper()
                    self.parcial(texto)
        else:
            self.antes.append(quadro)
        if self.pausa:
            self._adiantar(quadro)
        while not self.vad.empty():
            trecho = np.array(self.vad.front.samples, dtype=np.float32)
            self.vad.pop()
            # O detector corta a primeira consoante. `fala` começa 0,4 s antes e não perde nada.
            if self.fala:
                trecho = np.concatenate(self.fala)
            self.transcrevendo = time.monotonic()
            adiantada, self.adiantada = self.adiantada, None
            self.fala = []
            self.antes.clear()
            try:
                self._terminar(trecho, adiantada)
            finally:
                self.transcrevendo = 0.0

    def _adiantar(self, quadro: np.ndarray) -> None:
        self.pausa.accept_waveform(quadro)
        if self.pausa.is_speech_detected():
            self.adiantada = None  # a pessoa continuou: o que foi transcrito está pela metade
        pausou = False
        while not self.pausa.empty():
            self.pausa.pop()
            pausou = True
        if pausou and self.fala:
            self.adiantada = Future()
            args = (self.adiantada, np.concatenate(self.fala))
            threading.Thread(target=self._transcrever_ja, args=args, daemon=True, name="transcricao").start()

    def _transcrever_ja(self, promessa: Future, trecho: np.ndarray) -> None:
        try:
            promessa.set_result(self.transcritor.transcrever(trecho))
        except Exception as erro:
            promessa.set_exception(erro)

    def _terminar(self, trecho: np.ndarray, adiantada: Future | None = None) -> None:
        vez = self.vez
        texto = ""
        if adiantada:
            with contextlib.suppress(Exception):  # não deu: vai pelo caminho normal, que explica o erro
                texto = adiantada.result(30)
        try:
            texto = texto or self.transcritor.transcrever(trecho)
        except RuntimeError as erro:
            self.falhou(str(erro))
            return
        self.levou = time.monotonic() - self.transcrevendo if self.transcrevendo else 0.0
        if texto and vez == self.vez:
            # Fora daqui, só chega som depois que a pessoa chamou. Então é com ele, mesmo sem o nome.
            self.final(texto, tirar_nome(texto) is None and (not self.local or self._ouviu_o_nome(trecho)))

    def _ouviu_o_nome(self, trecho: np.ndarray) -> bool:
        """Segunda escuta, só do começo: numa frase longa, o nome às vezes some da transcrição."""
        forte = np.abs(trecho) > max(0.01, float(np.abs(trecho).max()) * 0.08)
        inicio = max(0, int(np.argmax(forte)) - TAXA // 5)
        comeco = np.concatenate([trecho[inicio : inicio + int(TAXA * 0.8)], np.zeros(TAXA * 3 // 10, np.float32)])
        return tirar_nome(self.transcritor.transcrever(comeco)) is not None


class Voz:
    """Fala frase por frase, na ordem, e para na hora quando mandam."""

    def __init__(self, voz: int, nivel: Callable[[float], None], acabou: Callable[[], None], eco: Eco | None):
        import sherpa_onnx

        self.so = sherpa_onnx
        p = modelos.pasta() / modelos.FALAR
        self.motor = sherpa_onnx.OfflineTts(
            sherpa_onnx.OfflineTtsConfig(
                model=sherpa_onnx.OfflineTtsModelConfig(
                    supertonic=sherpa_onnx.OfflineTtsSupertonicModelConfig(
                        duration_predictor=str(p / "duration_predictor.int8.onnx"),
                        text_encoder=str(p / "text_encoder.int8.onnx"),
                        vector_estimator=str(p / "vector_estimator.int8.onnx"),
                        vocoder=str(p / "vocoder.int8.onnx"),
                        tts_json=str(p / "tts.json"),
                        unicode_indexer=str(p / "unicode_indexer.bin"),
                        voice_style=str(p / "voice.bin"),
                    ),
                    num_threads=2,
                    provider="cpu",
                )
            )
        )
        self.voz, self.nivel, self.acabou, self.eco = voz, nivel, acabou, eco
        self.fila: queue.Queue = queue.Queue()
        self.vez = 0
        self.pendentes = 0
        self.trava = threading.Lock()
        threading.Thread(target=self._trabalhar, daemon=True, name="voz").start()

    def gerar(self, texto: str) -> tuple[np.ndarray, int]:
        g = self.so.GenerationConfig()
        g.sid, g.num_steps, g.speed = self.voz, 6, 1.1
        g.extra["lang"] = "pt"
        audio = self.motor.generate(texto, g)
        return np.array(audio.samples, dtype=np.float32), audio.sample_rate

    def falar(self, texto: str) -> None:
        with self.trava:
            self.pendentes += 1
        self.fila.put((self.vez, texto))

    @property
    def falando(self) -> bool:
        return self.pendentes > 0

    def parar(self) -> None:
        self.vez += 1

    def _trabalhar(self) -> None:
        while True:
            vez, texto = self.fila.get()
            try:
                if vez == self.vez:
                    self._tocar(vez, *self.gerar(texto))
            except Exception as erro:  # sem saída de som, a resposta continua escrita no balão
                print(f"voz: {erro}")
            with self.trava:
                self.pendentes -= 1
                fim = self.pendentes == 0
            if fim:
                self.nivel(0)
                self.acabou()

    def _tocar(self, vez: int, amostras: np.ndarray, taxa: int) -> None:
        import sounddevice as sd

        passo = taxa // 100
        with sd.OutputStream(samplerate=taxa, channels=1, dtype="float32", blocksize=passo) as saida:
            for i in range(0, len(amostras) - passo + 1, passo):
                if vez != self.vez:
                    return
                bloco = amostras[i : i + passo]
                if self.eco:
                    self.eco.tocado(bloco, taxa)
                saida.write(bloco.reshape(-1, 1))
                self.nivel(min(1.0, float(np.sqrt(np.mean(bloco**2))) * 6))
