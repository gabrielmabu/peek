package piko.celular

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import java.util.Locale

/** Ouve e fala com o que o Android já tem. Só a linha principal usa. */
class Voz(private val contexto: Context) {
    private val principal = Handler(Looper.getMainLooper())
    @Volatile
    private var ouvido: SpeechRecognizer? = null

    @Volatile
    private var fechou = -SOLTAR // quando o meu microfone fechou
    private val aFalar = linkedMapOf<String, String>() // o que falta dizer, na ordem
    private var pronta = false
    private var muda = false // este celular não tem voz
    private var aoCalar: (() -> Unit)? = null
    private val som = contexto.getSystemService(AudioManager::class.java)
    private val jeito = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
    private val foco = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK).setAudioAttributes(jeito).build()
    private var boca: TextToSpeech? = null

    val ouvindo get() = ouvido != null
    val falando get() = aFalar.isNotEmpty()

    /** Este celular está tocando algo, numa ligação, ou outro aplicativo está gravando: um áudio do WhatsApp não é para mim. */
    fun ocupada(minha: Int) = som.isMusicActive || som.mode != AudioManager.MODE_NORMAL ||
        som.activeRecordingConfigurations.any { it.clientAudioSessionId != minha && it.clientAudioSource != OK_GOOGLE }

    /** Outro aplicativo está gravando? O reconhecimento que eu mesmo usei demora a soltar o microfone, e não conta. */
    fun outroOuve(minha: Int) = !ouvindo && SystemClock.uptimeMillis() - fechou > SOLTAR &&
        som.activeRecordingConfigurations.any { it.clientAudioSessionId != minha && it.clientAudioSource != OK_GOOGLE }

    fun podeOuvir() = contexto.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

    // --- falar ---

    /** Acordar a voz do Android leva quase um segundo: melhor começar enquanto a pessoa ainda fala. */
    fun preparar() {
        if (boca == null) boca = TextToSpeech(contexto) { estado -> principal.post { nasceu(estado == TextToSpeech.SUCCESS) } }
    }

    private fun nasceu(certo: Boolean) {
        val boca = boca
        if (!certo || boca == null) {
            muda = true
            aFalar.clear()
            calou()
            return
        }
        boca.language = Locale.forLanguageTag("pt-BR")
        boca.setAudioAttributes(jeito)
        boca.setOnUtteranceProgressListener(
            object : UtteranceProgressListener() {
                override fun onStart(id: String?) = Unit

                override fun onDone(id: String?) = acabou(id)

                @Deprecated("O Android ainda chama este em aparelho antigo.")
                override fun onError(id: String?) = acabou(id)
            },
        )
        pronta = true
        aFalar.keys.toList().forEach(::soltar)
    }

    private fun acabou(id: String?) {
        principal.post { if (aFalar.remove(id) != null && aFalar.isEmpty()) calou() }
    }

    fun falar(frase: String) {
        if (muda) return
        val id = "piko-${System.nanoTime()}"
        aFalar[id] = frase.replace(Regex("[*_#`]"), "")
        preparar()
        if (pronta) soltar(id)
    }

    private fun soltar(id: String) {
        som.requestAudioFocus(foco)
        if (boca?.speak(aFalar[id], TextToSpeech.QUEUE_ADD, null, id) != TextToSpeech.SUCCESS) acabou(id)
    }

    fun calar() {
        aFalar.clear()
        aoCalar = null
        boca?.stop()
        som.abandonAudioFocusRequest(foco)
    }

    /** Faz algo quando a fala acabar, ou já, se ninguém está falando. */
    fun quandoCalar(faz: () -> Unit) {
        aoCalar = faz
        if (aFalar.isEmpty()) calou()
    }

    private fun calou() {
        som.abandonAudioFocusRequest(foco)
        aoCalar.also { aoCalar = null }?.invoke()
    }

    // --- ouvir ---

    /** Abre o microfone para uma frase. `fim` recebe o texto, ou o que impediu de entender. */
    fun ouvir(parcial: (String) -> Unit, volume: (Float) -> Unit, fim: (texto: String, problema: String) -> Unit) {
        pararDeOuvir()
        if (!SpeechRecognizer.isRecognitionAvailable(contexto)) {
            return fim("", "Este celular não tem reconhecimento de fala. Instale o aplicativo Google, ou segure o mascote para escrever.")
        }
        val novo = SpeechRecognizer.createSpeechRecognizer(contexto)
        ouvido = novo
        fun terminar(texto: String, problema: String = "") {
            if (ouvido !== novo) return
            pararDeOuvir()
            fim(texto, problema)
        }
        // O reconhecedor às vezes emperra e não chama mais ninguém. Sem um limite, o microfone ficaria aberto.
        var silencio = false // o microfone abriu, e ninguém falou ainda
        var parou = false // a pessoa acabou a frase
        var entendido = "" // vale, se a confirmação não vier
        val desiste = Runnable {
            terminar(entendido, if (silencio || entendido.isNotEmpty()) "" else "O reconhecimento de fala não respondeu. Toque em mim e tente de novo.")
        }
        fun esperar() {
            principal.removeCallbacks(desiste)
            principal.postDelayed(desiste, if (!parou) 30_000 else if (entendido.isEmpty()) 15_000 else 5_000)
        }
        principal.postDelayed(desiste, 12_000)
        novo.setRecognitionListener(
            object : RecognitionListener {
                override fun onReadyForSpeech(dados: Bundle?) {
                    silencio = true
                }

                override fun onBeginningOfSpeech() {
                    silencio = false
                    esperar()
                }

                override fun onRmsChanged(db: Float) = volume((db / 10f).coerceIn(0f, 1f))

                override fun onBufferReceived(som: ByteArray?) = Unit

                override fun onEndOfSpeech() {
                    parou = true
                    esperar()
                }

                override fun onEvent(tipo: Int, dados: Bundle?) = Unit

                override fun onPartialResults(dados: Bundle?) {
                    val texto = frase(dados)
                    if (texto.isEmpty() || ouvido !== novo) return
                    silencio = false
                    entendido = texto
                    esperar()
                    parcial(texto)
                }

                override fun onResults(dados: Bundle?) = terminar(frase(dados).ifEmpty { entendido })

                override fun onError(codigo: Int) = terminar("", problema(codigo))
            },
        )
        // Sem pedir uma pausa maior no fim da frase: o Google a conta também antes da fala, e fecha na cara de quem ainda pensa.
        novo.startListening(
            Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR").putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, contexto.packageName)
                // Do Android 13 em diante, ajuda a acertar o que ele costuma ouvir errado.
                .putStringArrayListExtra(RecognizerIntent.EXTRA_BIASING_STRINGS, arrayListOf("Pix", "Piko", "WhatsApp")),
        )
    }

    private fun frase(dados: Bundle?) = dados?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty().trim()

    fun pararDeOuvir() {
        ouvido?.let {
            ouvido = null
            fechou = SystemClock.uptimeMillis()
            it.cancel()
            it.destroy()
        }
    }

    /** Silêncio não é problema: vazio só fecha o microfone. */
    private fun problema(codigo: Int) = when (codigo) {
        SpeechRecognizer.ERROR_SPEECH_TIMEOUT, SpeechRecognizer.ERROR_NO_MATCH -> ""
        SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT -> "Estou sem internet para entender a sua fala."
        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "Falta a permissão do microfone. Abra o Piko para liberar."
        SpeechRecognizer.ERROR_AUDIO, SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> "O microfone está ocupado. Tente de novo."
        ERRO_IDIOMA, ERRO_IDIOMA_AUSENTE -> "O reconhecimento de fala deste celular ainda não tem português. Instale o idioma nos ajustes do Google."
        else -> "Não entendi. Toque em mim e tente de novo."
    }

    fun encerrar() {
        pararDeOuvir()
        calar()
        boca?.shutdown()
    }

    private companion object {
        const val SOLTAR = 3000L
        const val ERRO_IDIOMA = 12 // SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED, do Android 12
        const val ERRO_IDIOMA_AUSENTE = 13
        const val OK_GOOGLE = 1999 // MediaRecorder.AudioSource.HOTWORD: em alguns celulares, ele grava o tempo todo
    }
}
