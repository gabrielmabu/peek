package ficticio

import android.content.ContextParams
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.provider.Settings
import android.speech.RecognitionService
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import kotlin.concurrent.thread
import kotlin.math.abs

/**
 * No lugar do reconhecimento do Google: “entende” a frase que o teste deixou nos ajustes do Android. Se ela tem uma barra, o que vem antes é o
 * que ele vai entendendo, e o que vem depois é como ele termina. Como o do Google, demora a perceber que a pessoa se calou.
 */
class OuvidoServico : RecognitionService() {
    @Volatile
    private var vez = 0

    @Volatile
    private var chega = false

    override fun onStartListening(pedido: Intent, quem: Callback) {
        val minha = ++vez
        val som = if (Build.VERSION.SDK_INT < 33) null else pedido.getParcelableExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE, ParcelFileDescriptor::class.java)
        if (som == null) return quem.error(SpeechRecognizer.ERROR_AUDIO)
        // Com isto, quem confere a permissão do microfone é este serviço. Ele não abre o microfone: só lê o som que mandaram.
        createContext(ContextParams.Builder().setNextAttributionSource(quem.callingAttributionSource).build())
        val frase = Settings.Global.getString(contentResolver, "fala_de_mentira").orEmpty()
        val palavras = frase.substringBefore('|').split(' ')
        chega = false
        thread {
            ParcelFileDescriptor.AutoCloseInputStream(som).buffered().use { entrada ->
                val quadro = ByteArray(640)
                var altos = 0
                var quietos = 0
                while (vez == minha && !chega && quietos < 500 && entrada.readNBytes(quadro, 0, 640) == 640) {
                    val alto = (1 until 640 step 2).any { abs(quadro[it].toInt()) > 4 }
                    quietos = if (alto) 0 else quietos + 1
                    if (alto && ++altos % 15 == 0 && altos / 15 <= palavras.size) quem.partialResults(entendi(palavras.take(altos / 15).joinToString(" ")))
                }
            }
            if (vez == minha) if (frase.isEmpty()) quem.error(SpeechRecognizer.ERROR_NO_MATCH) else quem.results(entendi(frase.substringAfter('|')))
        }
    }

    private fun entendi(texto: String) = Bundle().apply { putStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION, arrayListOf(texto)) }

    override fun onCancel(quem: Callback) {
        vez++
    }

    override fun onStopListening(quem: Callback) {
        chega = true
    }
}
