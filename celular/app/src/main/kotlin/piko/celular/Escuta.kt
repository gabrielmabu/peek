package piko.celular

import android.annotation.SuppressLint
import android.annotation.TargetApi
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.speech.RecognitionListener
import android.speech.RecognitionService
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import piko.nucleo.Chamado
import piko.nucleo.Portao
import piko.nucleo.QUADRO
import piko.nucleo.TAXA
import piko.nucleo.chamado
import piko.nucleo.semONome
import java.io.IOException
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

/** De onde vem o som. */
interface Fonte : AutoCloseable {
    /** Qual das gravações deste celular é a minha. */
    val sessao: Int

    /** Espera o próximo pedaço de som e enche o quadro. Devolve false se não há mais. */
    fun ler(quadro: ShortArray): Boolean
}

/** Só abre com a permissão da pessoa: quem liga a escuta já conferiu. */
@SuppressLint("MissingPermission")
private class Microfone : Fonte {
    private val gravador = AudioRecord(
        MediaRecorder.AudioSource.VOICE_RECOGNITION, TAXA, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, TAXA, // meio segundo
    )

    override val sessao get() = gravador.audioSessionId

    init {
        try {
            gravador.startRecording()
        } catch (erro: IllegalStateException) {
            gravador.release()
            throw erro
        }
    }

    override fun ler(quadro: ShortArray) = gravador.read(quadro, 0, quadro.size) == quadro.size

    override fun close() = gravador.release()
}

/**
 * Espera alguém dizer “Piko”. O som não sai daqui enquanto ninguém fala. Quando uma fala começa, o trecho vai para o reconhecimento de voz
 * do Android, que é quem entende, e para de ir assim que se vê que não é comigo. Só a linha principal chama os métodos.
 *
 * `apelidos` são os nomes que ele escreve quando esta pessoa me chama.
 */
@TargetApi(Escuta.ANDROID)
class Escuta(private val contexto: Context, private val apelidos: () -> Set<String>, private val chamaram: (pedido: String, acabou: Boolean) -> Unit) {
    private val principal = Handler(Looper.getMainLooper())
    private var quemEntende: ComponentName? = null

    @Volatile
    private var vez = 0 // muda quando ligo ou desligo, e quem é da vez antiga para

    @Volatile
    private var trecho: Trecho? = null

    @Volatile
    private var descanso = 0L // até quando não incomodo quem entende

    /** A gravação que é minha, para eu saber quando outro aplicativo também está gravando. */
    @Volatile
    var sessao = 0
        private set

    var ligada = false
        private set

    /** Já ouvi o meu nome, e a frase ainda não acabou. */
    val atendendo get() = trecho?.comigo == true

    /** Por que não está dando certo, para a pessoa ver na tela. */
    var problema = ""
        private set

    /** O começo da última fala que ouvi: mostra à pessoa por que não atendi. Fica só aqui, e some comigo. */
    var ultima = ""
        private set

    /** Enquanto a pessoa me ensina a voz dela, quem recebe os textos de cada fala. Nesse tempo eu não atendo. */
    var aprendiz: ((textos: List<String>) -> Unit)? = null

    fun ligar() {
        if (ligada) return
        ligada = true
        quemEntende = entendedor()
        val minha = ++vez
        thread(name = "escuta") {
            while (vez == minha) {
                try {
                    fonte().use {
                        sessao = it.sessao
                        prestarAtencao(it, minha)
                    }
                } catch (_: RuntimeException) {
                    // outro aplicativo está com o microfone, ou o som deste celular ainda não respondeu
                }
                if (vez == minha) Thread.sleep(2000)
            }
        }
    }

    fun desligar() {
        if (!ligada) return
        ligada = false
        vez++
        trecho?.largar()
    }

    private fun prestarAtencao(som: Fonte, minha: Int) {
        val portao = Portao()
        val antes = ArrayDeque<ShortArray>() // a fala começa um pouco antes de eu perceber
        while (vez == minha) {
            val quadro = ShortArray(QUADRO)
            if (!som.ler(quadro)) return
            val comecou = portao.ouvir(quadro)
            antes += quadro
            if (antes.size > ANTES) antes.removeFirst()
            val atual = trecho
            if (atual != null) {
                atual.som += quadro
                if (portao.silencio == SILENCIO) principal.post(atual::calou)
            } else if (comecou && SystemClock.uptimeMillis() > descanso) {
                val novo = Trecho(antes)
                trecho = novo
                principal.post { if (vez == minha) novo.comecar() else novo.largar() }
            }
        }
    }

    /** Uma fala, do começo até se saber se é comigo. Se for, até o fim dela. */
    private inner class Trecho(comeco: Collection<ShortArray>) : RecognitionListener {
        val som = LinkedBlockingQueue(comeco)
        private var cano: ParcelFileDescriptor? = null // por onde quem entende lê o som
        private var ouvido: SpeechRecognizer? = null
        private var entendido = ""
        private val textos = mutableListOf<String>()
        private var calou = false
        private val desiste = Runnable { fechar() }

        @Volatile
        private var acabou = false

        @Volatile
        var comigo = false
            private set

        fun comecar() {
            val (le, escreve) = ParcelFileDescriptor.createPipe()
            cano = le
            thread(name = "escuta-som") { mandar(escreve) }
            esperar(8000)
            ouvido = SpeechRecognizer.createSpeechRecognizer(contexto, quemEntende).also {
                it.setRecognitionListener(this)
                it.startListening(pedido(le))
            }
        }

        private fun mandar(cano: ParcelFileDescriptor) = try {
            ParcelFileDescriptor.AutoCloseOutputStream(cano).use { saida ->
                val bytes = ByteBuffer.allocate(QUADRO * 2).order(ByteOrder.LITTLE_ENDIAN)
                while (!acabou) {
                    val quadro = som.poll(1, TimeUnit.SECONDS) ?: continue
                    bytes.asShortBuffer().put(quadro)
                    saida.write(bytes.array())
                }
            }
        } catch (_: IOException) {
            // quem entende já parou de ler
        }

        fun largar() {
            if (acabou) return
            acabou = true
            comigo = false
            if (trecho === this) trecho = null
            principal.removeCallbacks(desiste)
            ouvido?.cancel()
            ouvido?.destroy()
            cano?.close()
        }

        /** A frase acabou, ou quem entende não disse mais nada. */
        private fun fechar() {
            val chamou = comigo
            val pedido = entendido
            largar()
            aprendiz?.let { return it(textos) }
            if (chamou) chamaram(pedido, true)
        }

        /** A pessoa se calou. Quem entende leva uns segundos para perceber sozinho, e ela está esperando. */
        fun calou() {
            if (acabou || calou) return
            calou = true
            ouvido?.stopListening()
            esperar(4000)
        }

        private fun esperar(ms: Long) {
            principal.removeCallbacks(desiste)
            principal.postDelayed(desiste, ms)
        }

        private fun entendeu(dados: Bundle?, fim: Boolean) {
            if (acabou) return
            // No fim vêm várias opções, e o meu nome pode não estar na primeira.
            val opcoes = dados?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION).orEmpty().map { it.trim() }.filter { it.isNotEmpty() }
            val texto = opcoes.firstOrNull { chamado(it, fim, apelidos()) is Chamado.Comigo } ?: opcoes.firstOrNull().orEmpty()
            if (BuildConfig.DEBUG) Espiao.escutou(opcoes.joinToString(" / "), fim)
            problema = ""
            if (texto.isEmpty()) return if (fim) fechar() else Unit
            textos += texto
            if (aprendiz != null) return if (fim) fechar() else Unit
            if (!comigo) ultima = texto.split(' ').take(4).joinToString(" ")
            when (val quem = chamado(texto, fim, apelidos())) {
                is Chamado.Comigo -> {
                    entendido = quem.pedido
                    if (!comigo && !calou) esperar(20_000)
                    comigo = true
                    if (!fim) chamaram(entendido, false)
                }
                Chamado.Outro, Chamado.Talvez -> if (comigo) entendido = semONome(texto, entendido) else if (quem == Chamado.Outro) return largar()
            }
            if (fim) fechar()
        }

        override fun onPartialResults(dados: Bundle?) = entendeu(dados, false)

        override fun onResults(dados: Bundle?) = entendeu(dados, true)

        override fun onEndOfSpeech() {
            calou = true
            esperar(4000)
        }

        override fun onError(codigo: Int) {
            if (acabou) return
            if (BuildConfig.DEBUG) Espiao.escutou("erro $codigo", true)
            val espera = when (codigo) {
                SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> 0
                SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT -> 15
                SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED, SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE -> 600
                else -> 5
            }
            problema = when (espera) {
                0 -> ""
                15 -> "Estou sem internet para entender a sua fala."
                600 -> "O reconhecimento de fala deste celular ainda não tem português. Instale o idioma nos ajustes do Google."
                else -> problema
            }
            descanso = SystemClock.uptimeMillis() + espera * 1000L
            fechar()
        }

        override fun onReadyForSpeech(dados: Bundle?) = Unit

        override fun onBeginningOfSpeech() = Unit

        override fun onRmsChanged(db: Float) = Unit

        override fun onBufferReceived(som: ByteArray?) = Unit

        override fun onEvent(tipo: Int, dados: Bundle?) = Unit
    }

    private fun pedido(som: ParcelFileDescriptor) = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
        .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR").putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
        .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, contexto.packageName).putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5)
        .putStringArrayListExtra(RecognizerIntent.EXTRA_BIASING_STRINGS, arrayListOf("Piko", "Pix", "WhatsApp"))
        .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE, som).putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_CHANNEL_COUNT, 1)
        .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_ENCODING, AudioFormat.ENCODING_PCM_16BIT)
        .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_SAMPLING_RATE, TAXA)

    /** O reconhecimento do Google que vem no Android aceita som de outro lugar que não o microfone. O do fabricante pode não aceitar. */
    private fun entendedor() = contexto.packageManager.queryIntentServices(Intent(RecognitionService.SERVICE_INTERFACE), 0).map { it.serviceInfo }
        .firstOrNull { it.packageName == preferido }?.let { ComponentName(it.packageName, it.name) }

    companion object {
        const val ANDROID = Build.VERSION_CODES.TIRAMISU // antes dele, quem entende só ouve pelo microfone
        private const val ANTES = 50 // quadros, um segundo
        private const val SILENCIO = 60 // quadros. Menos que isso corta quem para no meio da frase para pensar

        // Na versão de teste, uma gravação no lugar do microfone, e alguém de mentira para entender.
        var fonte: () -> Fonte = ::Microfone
        var preferido = "com.google.android.tts"
    }
}
