"""Ouvido e voz: microfone, detecção de fala, transcrição, fala e cancelamento de eco."""

from __future__ import annotations

import queue
import threading
import time
from collections import deque
from collections.abc import Callable

import numpy as np

from ..texto import normalizar
from . import modelos
from .atencao import PARAR, tirar_nome

TAXA = 16000
QUADRO = 160  # 10 ms


class Eco:
    """Tira do microfone a voz do próprio Piqui (WebRTC). Sem a biblioteca, avisa que não dá."""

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

    `final` recebe o texto e se o nome só foi percebido na segunda escuta.
    """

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
    ):
        import sherpa_onnx

        ajuste = sherpa_onnx.VadModelConfig()
        ajuste.silero_vad.model = str(modelos.pasta() / modelos.VAD)
        ajuste.silero_vad.threshold = 0.5
        ajuste.silero_vad.min_silence_duration = 0.6
        ajuste.silero_vad.min_speech_duration = 0.2
        ajuste.silero_vad.max_speech_duration = 25
        ajuste.sample_rate = TAXA
        self.vad = sherpa_onnx.VoiceActivityDetector(ajuste, buffer_size_in_seconds=60)
        self.transcritor, self.parcial, self.final = transcritor, parcial, final
        self.nivel, self.falando, self.interromper = nivel, falando, interromper
        self.eco, self.mudo = eco, mudo
        self.zeros = 0  # quadros seguidos de silêncio absoluto desde que ligou
        self.atraso_ms = 80
        self.fila: queue.Queue = queue.Queue(maxsize=3000)
        self.antes: deque = deque(maxlen=40)  # 0,4 s antes de a fala ser percebida
        self.fala: list[np.ndarray] = []
        self.ultimo_parcial = 0.0
        self.fluxo = None
        self.vivo = False

    def ligar(self) -> None:
        import sounddevice as sd

        if self.vivo:
            return
        self.vivo = True
        self.zeros = 0
        self.fluxo = sd.InputStream(
            samplerate=TAXA, channels=1, dtype="float32", blocksize=QUADRO, callback=self._chegou
        )
        try:
            self.fluxo.start()
        except Exception:
            self.vivo = False
            raise
        self.atraso_ms = min(500, int(self.fluxo.latency * 1000) + 60)
        threading.Thread(target=self._trabalhar, daemon=True, name="ouvido").start()

    def desligar(self) -> None:
        self.vivo = False
        if self.fluxo:
            self.fluxo.close()
            self.fluxo = None
        self.nivel(0)

    def _chegou(self, dados, *_):
        try:
            self.fila.put_nowait(dados[:, 0].copy())
        except queue.Full:
            pass  # computador sobrecarregado: perde áudio, não trava

    def _trabalhar(self) -> None:
        while self.vivo:
            try:
                quadro = self.fila.get(timeout=0.3)
            except queue.Empty:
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
                self.ultimo_parcial = time.monotonic()
            self.fala.append(quadro)
            if time.monotonic() - self.ultimo_parcial > 0.5 and len(self.fala) < 1500:
                texto = self.transcritor.transcrever(np.concatenate(self.fala))
                self.ultimo_parcial = time.monotonic()
                if texto:
                    if self.falando() and (len(texto.split()) >= 2 or normalizar(texto) in PARAR):
                        self.interromper()
                    self.parcial(texto)
        else:
            self.antes.append(quadro)
        while not self.vad.empty():
            trecho = np.array(self.vad.front.samples, dtype=np.float32)
            self.vad.pop()
            # O detector corta a primeira consoante. `fala` começa 0,4 s antes e não perde nada.
            if self.fala:
                trecho = np.concatenate(self.fala)
            self.fala = []
            self.antes.clear()
            texto = self.transcritor.transcrever(trecho)
            if texto:
                self.final(texto, tirar_nome(texto) is None and self._ouviu_o_nome(trecho))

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
