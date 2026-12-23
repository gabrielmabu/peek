package piko.celular

import android.accessibilityservice.AccessibilityService
import android.annotation.SuppressLint
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityWindowInfo
import piko.nucleo.TELA_INICIAL

/** O serviço que o Android liga quando a pessoa permite. Sem ele, o Piko não vê nem toca em nada. */
class PikoServico : AccessibilityService() {
    var atendimento: Atendimento? = null
        private set

    override fun onServiceConnected() {
        atendimento = Atendimento(this).also { it.abrir() }
        vivo = this
        pagina?.refazer()
        Handler(Looper.getMainLooper()).postDelayed({ atendimento?.jaAberto(frente()) }, 500)
        if (InicioActivity.ligando) {
            InicioActivity.ligando = false
            startActivity(Intent(this, InicioActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }

    override fun onAccessibilityEvent(evento: AccessibilityEvent) {
        val pacote = evento.packageName?.toString().orEmpty()
        if (evento.eventType == AccessibilityEvent.TYPE_VIEW_CLICKED) {
            atendimento?.tocaram(pacote, listOfNotNull(evento.contentDescription) + evento.text.filterNotNull())
            return
        }
        atendimento?.celular?.mudou(evento)
        if (evento.eventType != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) return
        atendimento?.abriram(pacote)
        if (pagina != null && noInicio()) pagina?.sair()
    }

    /** Quem está na frente agora. */
    private fun frente() = windows.firstOrNull { it.type == AccessibilityWindowInfo.TYPE_APPLICATION && it.isFocused }?.root?.packageName?.toString().orEmpty()

    /** A tela inicial ou a lista de recentes, que é dela, está na frente. */
    private fun noInicio() = atendimento?.celular?.nomes?.de(frente()) == TELA_INICIAL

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

        /** A tela do Piko que a pessoa está vendo. */
        @SuppressLint("StaticFieldLeak") // ela mesma se tira daqui quando some
        var pagina: Pagina? = null

        /** Está ligado nos ajustes do Android? Alguns celulares matam o serviço e deixam a chave como ligada. */
        fun permitido(contexto: Context) = estouEm(contexto, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES)

        /** A pessoa escolheu ligar e desligar o Piko segurando os dois botões de volume? Há celular que não deixa ler. */
        fun volumeLiga(contexto: Context) = try {
            estouEm(contexto, "accessibility_shortcut_target_service")
        } catch (_: SecurityException) {
            false
        }

        private fun estouEm(contexto: Context, ajuste: String) = Settings.Secure.getString(contexto.contentResolver, ajuste).orEmpty().split(':')
            .any { ComponentName.unflattenFromString(it) == ComponentName(contexto, PikoServico::class.java) }
    }
}
