package piko.celular

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.RemoteInput
import android.app.Service
import android.content.Context
import android.content.Intent
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.provider.Settings
import org.conscrypt.Conscrypt
import piko.nucleo.Adb
import piko.nucleo.CodigoErrado
import piko.nucleo.Tls
import piko.nucleo.codigoDigitado
import piko.nucleo.liberacao
import piko.nucleo.liberar
import java.io.IOException
import java.net.NetworkInterface
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

/**
 * A liberação sem cabo. Enquanto a pessoa está nos ajustes do Android, espera a janela “Parear com código” abrir e pede o código numa
 * notificação, porque a janela se fecha se ela sair de lá. O código é ela quem digita: o Piko não o lê da tela.
 */
class PareadorServico : Service() {
    private val principal = Handler(Looper.getMainLooper())
    private val rede by lazy { getSystemService(NsdManager::class.java) }
    private val adb by lazy { Adb(Tls(Conscrypt.newProvider()) { conexao, rotulo, bytes -> Conscrypt.exportKeyingMaterial(conexao, rotulo, null, bytes) }) }
    private var busca: Busca? = null
    private var porta = 0 // a da janela que está aberta agora
    private var trabalhando = false

    override fun onBind(quem: Intent?): IBinder? = null

    override fun onStartCommand(pedido: Intent?, marcas: Int, vez: Int): Int {
        val digitado = pedido?.let(RemoteInput::getResultsFromIntent)?.getCharSequence(CODIGO)
        try {
            if (digitado != null) contei = "Um instante…" to false
            startForeground(AVISO, aviso(contei.first, contei.second)) // “Abrir” de novo não tira o campo que já estava lá
        } catch (_: IllegalStateException) {
            stopSelf()
            return START_NOT_STICKY
        }
        if (digitado == null) comecar() else usar(digitado.toString())
        return START_NOT_STICKY
    }

    private fun comecar() {
        if (busca != null) return
        ultimoErro = ""
        principal.postDelayed(::acabar, DESISTE)
        busca = Busca(DE_PAREAR) { nova ->
            principal.post {
                porta = nova
                if (!trabalhando) contar(if (nova == 0) ESPERANDO else "Achei. Digite aqui o código que está na tela.", campo = nova != 0)
            }
        }
    }

    private fun usar(digitado: String) {
        val codigo = codigoDigitado(digitado)
        if (codigo == null || porta == 0) return contar(if (porta == 0) ESPERANDO else "O código tem seis números. Digite de novo.", campo = porta != 0)
        if (trabalhando) return
        trabalhando = true
        val aqui = porta
        thread(name = "pareador") {
            val problema = try {
                adb.parear(AQUI, aqui, codigo)
                rodar()
            } catch (_: CodigoErrado) {
                "O código não confere. Toque de novo em “Parear com código” e digite o que aparecer."
            } catch (_: IOException) {
                "O celular não respondeu. Toque de novo em “Parear com código” e digite o que aparecer."
            }
            principal.post { terminou(problema) }
        }
    }

    /** Já pareado: entra pela outra porta e roda a lista. Devolve o que deu errado, ou null. */
    private fun rodar(): String? {
        val achadas = ArrayBlockingQueue<Int>(4)
        val procura = Busca(DE_ENTRAR) { if (it != 0) achadas.offer(it) }
        try {
            val porta = achadas.poll(20, TimeUnit.SECONDS) ?: return "Pareou, mas não achei a depuração. Desligue e ligue a “Depuração por Wi-Fi” e tente de novo."
            val recusa = adb.entrar(AQUI, porta).use { conexao -> liberar(liberacao(packageName, xiaomi(), Build.VERSION.SDK_INT), conexao::rodar) } ?: return null
            android.util.Log.w("Piko", "a liberação foi recusada: ${recusa.take(300)}")
            return if (xiaomi()) "O celular não deixou. Ligue “Depuração USB (Configurações de segurança)” e pareie de novo." else "O celular não deixou."
        } finally {
            procura.parar()
        }
    }

    private fun terminou(problema: String?) {
        trabalhando = false
        ultimoErro = problema.orEmpty()
        if (problema != null) {
            contar(problema, campo = porta != 0)
            PikoServico.pagina?.refazer()
            return
        }
        desligarWifi()
        PikoServico.pagina?.refazer()
        acabar()
        getSystemService(NotificationManager::class.java).notify(PRONTO, aviso("Pronto! Toque aqui para voltar ao Piko.", fica = false))
    }

    /** A liberação fica, e a depuração já não serve para nada. Há banco que não abre com ela ligada. */
    private fun desligarWifi() = try {
        Settings.Global.putInt(contentResolver, "adb_wifi_enabled", 0)
    } catch (_: SecurityException) {
        false // a tela lembra a pessoa de desligar
    }

    private fun acabar() {
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        principal.removeCallbacksAndMessages(null)
        busca?.parar()
        super.onDestroy()
    }

    // --- o aviso ---

    private fun contar(texto: String, campo: Boolean = false) {
        if (contei == texto to campo) return // o mesmo aviso, de novo e de novo, faz o Android 16 o deixar para depois
        contei = texto to campo
        getSystemService(NotificationManager::class.java).notify(AVISO, aviso(texto, campo))
    }

    private var contei = ESPERANDO to false

    private fun aviso(texto: String, campo: Boolean = false, fica: Boolean = true): Notification {
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel("preparar", "Preparar o celular", NotificationManager.IMPORTANCE_HIGH))
        val abre = PendingIntent.getActivity(this, 1, Intent(this, PrepararActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE)
        val aviso = Notification.Builder(this, "preparar").setSmallIcon(R.drawable.mascote_liso).setContentTitle("Preparar o celular").setContentText(texto)
            .setStyle(Notification.BigTextStyle().bigText(texto)).setContentIntent(abre).setGroup("preparar").setOngoing(fica).setAutoCancel(!fica)
        if (Build.VERSION.SDK_INT >= 31) aviso.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
        if (campo) {
            // O Android escreve o que a pessoa digitou dentro deste pedido, e por isso ele precisa poder mudar.
            val muda = PendingIntent.FLAG_UPDATE_CURRENT or if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0
            val volta = PendingIntent.getForegroundService(this, 2, Intent(this, PareadorServico::class.java), muda)
            val digita = RemoteInput.Builder(CODIGO).setLabel("Código de seis números").build()
            aviso.addAction(Notification.Action.Builder(null, "Digitar o código", volta).addRemoteInput(digita).build())
        }
        return aviso.build()
    }

    /** Procura na rede uma porta da depuração deste mesmo celular. Conta zero quando ela some. */
    private inner class Busca(tipo: String, private val achou: (Int) -> Unit) : NsdManager.DiscoveryListener {
        private var nome = ""

        init {
            rede.discoverServices(tipo, NsdManager.PROTOCOL_DNS_SD, this)
        }

        override fun onServiceFound(servico: NsdServiceInfo) = ver(servico, vezes = 5)

        private fun ver(servico: NsdServiceInfo, vezes: Int) {
            @Suppress("DEPRECATION") // o jeito novo só existe do Android 14 em diante
            rede.resolveService(
                servico,
                object : NsdManager.ResolveListener {
                    override fun onServiceResolved(visto: NsdServiceInfo) {
                        @Suppress("DEPRECATION")
                        val casa = visto.host ?: return
                        val meu = NetworkInterface.getNetworkInterfaces()?.asSequence().orEmpty().any { r -> r.inetAddresses.asSequence().any { it.hostAddress == casa.hostAddress } }
                        if (!meu) return // é a depuração de outro celular na mesma rede
                        nome = visto.serviceName
                        achou(visto.port)
                    }

                    override fun onResolveFailed(qual: NsdServiceInfo, erro: Int) {
                        if (vezes > 1) principal.postDelayed({ ver(servico, vezes - 1) }, 500) // ele só atende um por vez
                    }
                },
            )
        }

        override fun onServiceLost(servico: NsdServiceInfo) {
            if (servico.serviceName == nome) achou(0)
        }

        fun parar() = try {
            rede.stopServiceDiscovery(this)
        } catch (_: IllegalArgumentException) {
            // Nem chegou a começar.
        }

        override fun onDiscoveryStarted(tipo: String) = Unit

        override fun onDiscoveryStopped(tipo: String) = Unit

        override fun onStartDiscoveryFailed(tipo: String, erro: Int) = Unit

        override fun onStopDiscoveryFailed(tipo: String, erro: Int) = Unit
    }

    companion object {
        private const val AVISO = 3
        private const val PRONTO = 4
        private const val CODIGO = "codigo"
        private const val AQUI = "127.0.0.1"
        private const val DE_PAREAR = "_adb-tls-pairing._tcp"
        private const val DE_ENTRAR = "_adb-tls-connect._tcp"
        private const val DESISTE = 10 * 60_000L
        private const val ESPERANDO = "Em “Depuração por Wi-Fi”, toque em “Parear dispositivo com código de pareamento”, e não no do código QR. O campo para digitar aparece aqui."

        /** O que não deu certo da última vez, para a tela contar. */
        var ultimoErro = ""
            private set

        fun xiaomi() = Build.MANUFACTURER.equals("Xiaomi", ignoreCase = true)

        fun comecar(contexto: Context) {
            contexto.startForegroundService(Intent(contexto, PareadorServico::class.java))
        }
    }
}
