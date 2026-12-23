package piko.celular

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper

/**
 * A porta de saída: desliga o Piko e só depois abre o aplicativo da pessoa. O banco olha quem está ligado assim que
 * abre, e um serviço desligado já não consegue abrir nada. Quem fica para fechar a porta é esta tela, que não se vê.
 */
class SairActivity : Activity() {
    private val principal = Handler(Looper.getMainLooper())
    private var voltas = 0

    override fun onCreate(guardado: Bundle?) {
        super.onCreate(guardado)
        PikoServico.vivo?.disableSelf()
        esperar()
    }

    private fun esperar() {
        val desligou = PikoServico.vivo == null && !PikoServico.permitido(this)
        if (!desligou && voltas++ < 40) {
            principal.postDelayed(::esperar, 100)
            return
        }
        intent.getStringExtra("pacote")?.let(packageManager::getLaunchIntentForPackage)?.let(::startActivity)
        finish()
    }

    override fun onDestroy() {
        principal.removeCallbacksAndMessages(null)
        super.onDestroy()
    }

    companion object {
        fun para(contexto: Context, pacote: String): Intent =
            Intent(contexto, SairActivity::class.java).putExtra("pacote", pacote).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }
}
