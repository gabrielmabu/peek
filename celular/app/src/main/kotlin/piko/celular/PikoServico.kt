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
    private var cheguei = false // já vi quem estava na frente quando me ligaram
    private val principal = Handler(Looper.getMainLooper())
    private val fechaPagina = Runnable { if (noInicio()) pagina?.sair() }

    override fun onServiceConnected() {
        atendimento = Atendimento(this).also { it.abrir() }
        vivo = this
        pagina?.refazer()
        olharEmVolta(tentativas = 6)
        if (Pagina.ligando) {
            Pagina.ligando = false
            startActivity(Intent(this, InicioActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }

    /** Quem já está na frente quando me ligam também se anuncia ao Android, e parece ter acabado de abrir. Vejo antes quem é. */
    private fun olharEmVolta(tentativas: Int) {
        principal.postDelayed(
            {
                val pacote = frente()
                atendimento?.jaAberto(pacote)
                if (pacote.isEmpty() && tentativas > 1) return@postDelayed olharEmVolta(tentativas - 1)
                cheguei = true
                // Um banco que abriu bem agora ainda não estava na frente quando olhei, e o anúncio dele eu deixei passar.
                for (espera in listOf(700L, 2000L)) principal.postDelayed({ atendimento?.abriram(frente()) }, espera)
            },
            500,
        )
    }

    override fun onAccessibilityEvent(evento: AccessibilityEvent) {
        val pacote = evento.packageName?.toString().orEmpty()
        if (evento.eventType == AccessibilityEvent.TYPE_VIEW_CLICKED) {
            atendimento?.tocaram(pacote, listOfNotNull(evento.contentDescription) + evento.text.filterNotNull())
            return
        }
        atendimento?.celular?.mudou(evento)
        if (evento.eventType != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) return
        if (cheguei) atendimento?.abriram(pacote)
        if (pagina == null) return
        principal.removeCallbacks(fechaPagina) // quem acabou de abrir a minha tela ainda tem a inicial na frente por um instante
        principal.postDelayed(fechaPagina, 500)
    }

    /** A pessoa não me quer ligado: só volto quando ela pedir. */
    fun desligar() {
        atendimento?.config?.ligar = false
        disableSelf()
    }

    /** Quem está na frente agora. */
    fun frente() = windows.firstOrNull { it.type == AccessibilityWindowInfo.TYPE_APPLICATION && it.isFocused }?.root?.packageName?.toString().orEmpty()

    /** A tela inicial ou a lista de recentes, que é dela, está na frente. */
    private fun noInicio() = atendimento?.celular?.nomes?.de(frente()) == TELA_INICIAL

    override fun onInterrupt() = Unit

    override fun onConfigurationChanged(nova: Configuration) {
        super.onConfigurationChanged(nova)
        atendimento?.girou()
    }

    override fun onUnbind(quem: Intent?): Boolean {
        vivo = null
        principal.removeCallbacksAndMessages(null)
        atendimento?.encerrar()
        atendimento = null
        pagina?.refazer()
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
