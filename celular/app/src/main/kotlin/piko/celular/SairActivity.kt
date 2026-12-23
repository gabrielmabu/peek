package piko.celular

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.widget.Toast
import piko.nucleo.App
import piko.nucleo.normalizar

/**
 * A porta de saída: desliga o Piko e só depois abre o aplicativo da pessoa. O banco olha quem está ligado assim que
 * abre, e um serviço desligado já não consegue abrir nada. Quem fica para fechar a porta é esta tela, que não se vê.
 */
class SairActivity : Activity() {
    private val principal = Handler(Looper.getMainLooper())
    private var voltas = 0

    private val pacote get() = intent.getStringExtra("pacote").orEmpty()

    override fun onCreate(guardado: Bundle?) {
        super.onCreate(guardado)
        // Se o banco passou à minha frente, o Android só me abre quando a pessoa sai dele. Aí já não é hora de abrir nada.
        val atraso = SystemClock.elapsedRealtime() - intent.getLongExtra("hora", 0)
        if (guardado != null || atraso > 8000) finish() else esperar()
    }

    private fun esperar() {
        val desligou = PikoServico.vivo == null && !PikoServico.permitido(this)
        if (!desligou && voltas++ < 40) {
            principal.postDelayed(::esperar, 100)
            return
        }
        Toast.makeText(applicationContext, "Me desliguei. ${Volta.como(this)}.", Toast.LENGTH_LONG).show()
        val pix = intent.getStringExtra("pix").orEmpty()
        val portas = listOfNotNull(if (pix.isEmpty()) null else portaDoPix(this, pacote, pix), packageManager.getLaunchIntentForPackage(pacote))
        portas.any(::entrar)
        finish()
    }

    /** Começa o aplicativo do zero: se ele já tinha recusado o Piko, voltar para a mesma tela mostraria a recusa de novo. */
    private fun entrar(porta: Intent) = try {
        startActivity(porta.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK))
        true
    } catch (_: ActivityNotFoundException) {
        false
    } catch (_: SecurityException) {
        false
    }

    override fun onDestroy() {
        principal.removeCallbacksAndMessages(null)
        super.onDestroy()
    }

    companion object {
        /** Compartilhar um texto serve a muita coisa. Só vale a porta que diz que é de pagar. */
        private val DE_PIX = Regex("pix|pag(?:ar|ue|amento)|transfer|copia e cola|qr ?code")

        fun para(contexto: Context, app: App, pix: String): Intent =
            Intent(contexto, SairActivity::class.java).putExtra("pacote", app.pacote).putExtra("pix", pix)
                .putExtra("hora", SystemClock.elapsedRealtime()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK)

        /**
         * Por onde este banco recebe um Pix pronto de outro aplicativo, ou null. O endereço “pix://” é o do Banco Central, e
         * leva o código do Pix inteiro. Outros bancos recebem o código como um texto compartilhado ou selecionado.
         */
        fun portaDoPix(contexto: Context, pacote: String, pix: String): Intent? {
            val meuSite = contexto.packageName.split('.').reversed().joinToString(".") // o padrão pede o site de quem fez o código
            val endereco = Uri.Builder().scheme("pix").authority(meuSite).appendQueryParameter("qr", pix).build()
            val portas = listOf(
                Intent(Intent.ACTION_VIEW, endereco),
                Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, pix),
                Intent(Intent.ACTION_PROCESS_TEXT).setType("text/plain").putExtra(Intent.EXTRA_PROCESS_TEXT, pix).putExtra(Intent.EXTRA_PROCESS_TEXT_READONLY, true),
            )
            return portas.firstNotNullOfOrNull { porta ->
                contexto.packageManager.queryIntentActivities(porta.setPackage(pacote), PackageManager.MATCH_DEFAULT_ONLY)
                    .firstOrNull {
                        val nome = normalizar("${it.loadLabel(contexto.packageManager)} ${it.activityInfo.name.substringAfterLast('.')}")
                        it.activityInfo.exported && it.activityInfo.permission == null && (porta.action == Intent.ACTION_VIEW || DE_PIX.containsMatchIn(nome))
                    }
                    ?.let { porta.setComponent(ComponentName(pacote, it.activityInfo.name)) }
            }
        }
    }
}
