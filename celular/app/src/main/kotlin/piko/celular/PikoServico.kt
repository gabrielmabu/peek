package piko.celular

import android.accessibilityservice.AccessibilityService
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.provider.Settings
import android.view.accessibility.AccessibilityEvent

/** O serviço que o Android liga quando a pessoa permite. Sem ele, o Piko não vê nem toca em nada. */
class PikoServico : AccessibilityService() {
    var atendimento: Atendimento? = null
        private set

    override fun onServiceConnected() {
        atendimento = Atendimento(this).also { it.abrir() }
        vivo = this
        if (InicioActivity.ligando) {
            InicioActivity.ligando = false
            startActivity(Intent(this, InicioActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }

    override fun onAccessibilityEvent(evento: AccessibilityEvent) {
        atendimento?.celular?.mudou(evento)
    }

    override fun onInterrupt() = Unit

    override fun onConfigurationChanged(nova: Configuration) {
        super.onConfigurationChanged(nova)
        atendimento?.girou()
    }

    override fun onUnbind(quem: Intent?): Boolean {
        vivo = null
        atendimento?.encerrar()
        atendimento = null
        return super.onUnbind(quem)
    }

    companion object {
        /** O serviço ligado, ou null. A tela do Piko mostra por aqui se falta ligar. */
        var vivo: PikoServico? = null
            private set

        /** Está ligado nos ajustes do Android? Alguns celulares matam o serviço e deixam a chave como ligada. */
        fun permitido(contexto: Context) =
            Settings.Secure.getString(contexto.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES).orEmpty().split(':')
                .any { ComponentName.unflattenFromString(it) == ComponentName(contexto, PikoServico::class.java) }
    }
}
