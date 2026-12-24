package piko.celular

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.app.usage.UsageEvents
import android.app.usage.UsageStatsManager
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import piko.nucleo.App
import piko.nucleo.Passagem
import piko.nucleo.Regras
import piko.nucleo.TELA_INICIAL
import piko.nucleo.deixouOBanco

/**
 * Fica no lugar do Piko enquanto o banco está aberto, e o liga quando a pessoa deixa o banco. Não vê a tela: o Android só conta
 * qual aplicativo chegou à frente. O aviso dele fica à vista o tempo todo.
 */
class VoltaServico : Service() {
    private val principal = Handler(Looper.getMainLooper())
    private val nomes by lazy { Nomes(this) }
    private val desligo by lazy { Config(this).desligo }
    private val passagens = mutableListOf<Passagem>()
    private var aberto = "" // o aplicativo que me fez sair
    private var comeco = 0L
    private var desliguei = false

    override fun onBind(quem: Intent?): IBinder? = null

    override fun onStartCommand(pedido: Intent?, marcas: Int, vez: Int): Int {
        esperando = true
        try {
            startForeground(AVISO, aviso(this, "Volto sozinho quando você sair do banco.", agora = true))
        } catch (_: IllegalStateException) {
            // Depois de matar o serviço, o Android pode não deixar que ele volte assim. Ele espera enquanto puder.
        }
        principal.removeCallbacksAndMessages(null)
        if (pedido?.action == AGORA) {
            voltar()
        } else {
            aberto = pedido?.getStringExtra("pacote").orEmpty()
            comeco = System.currentTimeMillis() - 3000 // o banco pode ter chegado um pouco antes de mim
            passagens.clear()
            desliguei = false
            principal.postDelayed(::olhar, 1000)
        }
        return START_REDELIVER_INTENT
    }

    private fun olhar() {
        if (PikoServico.vivo == null) desliguei = true else if (desliguei) return acabar() // a pessoa me ligou antes
        ler()
        val fora = deixouOBanco(passagens, System.currentTimeMillis(), banco = { it == aberto || Regras.saio(App(nomes.de(it), it), desligo) }, inicio = { nomes.de(it) == TELA_INICIAL })
        if (fora) voltar() else principal.postDelayed(::olhar, 1000)
    }

    private fun ler() {
        val desde = passagens.lastOrNull()?.quando ?: comeco
        val eventos = getSystemService(UsageStatsManager::class.java).queryEvents(desde, System.currentTimeMillis() + 1000)
        val evento = UsageEvents.Event()
        while (eventos.getNextEvent(evento)) {
            val chegou = when (evento.eventType) {
                UsageEvents.Event.ACTIVITY_RESUMED -> true
                UsageEvents.Event.ACTIVITY_PAUSED, UsageEvents.Event.ACTIVITY_STOPPED -> false
                else -> continue
            }
            val nova = Passagem(evento.timeStamp, evento.packageName.orEmpty(), evento.className.orEmpty(), chegou)
            if (nova !in passagens) passagens += nova
        }
    }

    private fun voltar() {
        if (PikoServico.vivo == null) Volta.ligar(this)
        acabar()
    }

    private fun acabar() {
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        esperando = false
        principal.removeCallbacksAndMessages(null)
        super.onDestroy()
    }

    companion object {
        private const val AVISO = 1
        private const val AGORA = "agora"

        /** Um banco está aberto, e eu espero a pessoa sair dele. */
        @Volatile
        var esperando = false
            private set

        /** Avisa que o Piko está desligado e, se a pessoa liberou, fica esperando a hora de ligar. */
        fun esperar(contexto: Context, pacote: String) {
            try {
                if (Volta.sozinha(contexto)) {
                    contexto.startForegroundService(Intent(contexto, VoltaServico::class.java).putExtra("pacote", pacote))
                    return
                }
            } catch (_: IllegalStateException) {
                // O Android não deixou começar daqui. Fica só o aviso.
            }
            val aviso = aviso(contexto, Volta.como(contexto) + ".", agora = false)
            contexto.getSystemService(NotificationManager::class.java).notify(AVISO, aviso) // sem a permissão, o Android só ignora
        }

        /** O Piko voltou: o aviso de que ele está desligado não vale mais. */
        fun voltei(contexto: Context) = contexto.getSystemService(NotificationManager::class.java).cancel(AVISO)

        private fun aviso(contexto: Context, volta: String, agora: Boolean): Notification {
            contexto.getSystemService(NotificationManager::class.java)
                .createNotificationChannel(NotificationChannel("voltar", "Ligar o Piko de novo", NotificationManager.IMPORTANCE_LOW))
            val abre = PendingIntent.getActivity(contexto, 0, Intent(contexto, InicioActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
            val aviso = Notification.Builder(contexto, "voltar").setSmallIcon(R.drawable.mascote_liso).setContentTitle("Estou desligado").setContentText(volta)
                .setContentIntent(abre).setGroup("voltar")
            if (!agora) return aviso.setAutoCancel(true).build()
            if (Build.VERSION.SDK_INT >= 31) aviso.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
            val liga = PendingIntent.getService(contexto, 0, Intent(contexto, VoltaServico::class.java).setAction(AGORA), PendingIntent.FLAG_IMMUTABLE)
            return aviso.setOngoing(true).addAction(Notification.Action.Builder(null, "Ligar agora", liga).build()).build()
        }
    }
}
