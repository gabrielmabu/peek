package piko.celular

import android.app.ActivityOptions
import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.RemoteInput
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import piko.nucleo.NaoDeu
import piko.nucleo.Notificacao
import piko.nucleo.atende
import piko.nucleo.disparam
import piko.nucleo.disparar
import piko.nucleo.numaLinha
import java.time.LocalDateTime
import kotlin.concurrent.thread

/**
 * As notificações do celular, se a pessoa permitiu. O Piko só as lê quando ela pede. Quando uma chega, ele só vê de que aplicativo é e o
 * título, para saber se ela deixou algo começar por ali. Nada disso é guardado.
 */
class OuvinteServico : NotificationListenerService() {
    override fun onListenerConnected() {
        vivo = this
    }

    override fun onListenerDisconnected() {
        vivo = null
    }

    override fun onNotificationPosted(chegou: StatusBarNotification) {
        if (chegou.packageName == packageName || resumo(chegou)) return
        val config = Config(this)
        val recado = config.recado.vale(LocalDateTime.now())
        if (recado || config.escopo.pronto) {
            val n = ler(chegou, Nomes(this))
            if (recado || atende(config.escopo, n)) guardar(chegou)
            Atende.chegou(applicationContext, n)
        }
        if (config.gatilhos.isEmpty()) return
        val agora = System.currentTimeMillis()
        val servem = disparam(config.gatilhos, chegou.packageName, titulo(chegou.notification), agora)
        if (servem.count { disparar(it, config, agora, LocalDateTime.now()) } > 0) thread(name = "gatilho") { Agenda.conferir(this) }
    }

    override fun onNotificationRemoved(saiu: StatusBarNotification) = Atende.saiu(applicationContext, saiu.key)

    companion object {
        @Volatile
        private var vivo: OuvinteServico? = null

        fun componente(contexto: Context) = ComponentName(contexto, OuvinteServico::class.java)

        fun permitido(contexto: Context) = contexto.getSystemService(NotificationManager::class.java).isNotificationListenerAccessGranted(componente(contexto))

        /** O cartão que junta as outras do mesmo aplicativo só repete o que elas dizem. */
        private fun resumo(n: StatusBarNotification) = n.notification.flags and Notification.FLAG_GROUP_SUMMARY != 0

        private fun titulo(n: Notification) = numaLinha(n.extras.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE) ?: n.extras.getCharSequence(Notification.EXTRA_TITLE))

        private fun ativas(contexto: Context): List<StatusBarNotification>? {
            if (!permitido(contexto)) return null
            val ouvinte = vivo
            if (ouvinte == null) {
                requestRebind(componente(contexto))
                throw NaoDeu("ainda estou me ligando às notificações. Tente de novo em uns segundos")
            }
            return try {
                ouvinte.activeNotifications.orEmpty().filter { !resumo(it) }.sortedByDescending { it.postTime }
            } catch (_: SecurityException) {
                null // a pessoa acabou de tirar o acesso
            }
        }

        fun todas(contexto: Context, nomes: Nomes): List<Notificacao>? = ativas(contexto)?.map { ler(it, nomes) }

        private fun ler(n: StatusBarNotification, nomes: Nomes) = Notificacao(
            piko.nucleo.App(nomes.de(n.packageName), n.packageName), titulo(n.notification), textos(n.notification), resposta(n.notification) != null, n.key,
            grupo = n.notification.extras.getBoolean(Notification.EXTRA_IS_GROUP_CONVERSATION),
            minha = mensagens(n.notification).lastOrNull()?.let { it.senderPerson == null } == true, // sem dono é de quem usa o celular
            quando = mensagens(n.notification).lastOrNull()?.timestamp ?: n.postTime,
        )

        @Suppress("DEPRECATION") // o jeito novo só existe do Android 13 em diante
        private fun mensagens(n: Notification): List<Notification.MessagingStyle.Message> =
            n.extras.getParcelableArray(Notification.EXTRA_MESSAGES)?.let { Notification.MessagingStyle.Message.getMessagesFromBundleArray(it) }.orEmpty()

        private fun textos(n: Notification): List<String> {
            val conversa = mensagens(n)
            if (conversa.isNotEmpty()) {
                val quem = titulo(n)
                return conversa.takeLast(6).map { m -> listOfNotNull(m.senderPerson?.name?.toString()?.takeIf { it != quem }, m.text?.toString()).joinToString(": ") }
            }
            val linhas = n.extras.getCharSequenceArray(Notification.EXTRA_TEXT_LINES)?.map { it.toString() }.orEmpty()
            return linhas.ifEmpty { listOfNotNull(n.extras.getCharSequence(Notification.EXTRA_BIG_TEXT) ?: n.extras.getCharSequence(Notification.EXTRA_TEXT)).map { it.toString() } }
        }

        private fun resposta(n: Notification) = n.actions?.firstOrNull { acao -> acao.actionIntent != null && acao.remoteInputs.orEmpty().any { it.allowFreeFormInput } }

        /** As conversas que o atendente tem na mão: ouvir o áudio abre a conversa, e aí a notificação some. */
        private val guardadas = LinkedHashMap<String, Notification>()

        private fun guardar(n: StatusBarNotification) = synchronized(guardadas) {
            guardadas.remove(n.key)
            guardadas[n.key] = n.notification
            if (guardadas.size > 50) guardadas.remove(guardadas.keys.first())
        }

        private fun guardada(chave: Any) = synchronized(guardadas) { guardadas[chave] }

        /** O mesmo que tocar na notificação. */
        fun abrir(contexto: Context, chave: String): Boolean = try {
            val abre = guardada(chave)?.contentIntent
            val deixa = if (Build.VERSION.SDK_INT >= 34) {
                @Suppress("DEPRECATION")
                ActivityOptions.makeBasic().setPendingIntentBackgroundActivityStartMode(ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED).toBundle()
            } else null
            abre?.send(contexto, 0, null, null, null, null, deixa)
            abre != null
        } catch (_: PendingIntent.CanceledException) {
            false
        }

        /** Faz o que o Android faz quando a pessoa digita na notificação e toca em enviar. */
        fun responder(contexto: Context, chave: Any, texto: String): Boolean {
            val acao = ativas(contexto)?.firstOrNull { it.key == chave }?.notification.let { it ?: guardada(chave) }?.let(::resposta) ?: return false
            val escrito = Bundle()
            acao.remoteInputs.filter { it.allowFreeFormInput }.forEach { escrito.putCharSequence(it.resultKey, texto) }
            val leva = Intent().addFlags(Intent.FLAG_RECEIVER_FOREGROUND)
            RemoteInput.addResultsToIntent(acao.remoteInputs, leva, escrito)
            RemoteInput.setResultsSource(leva, RemoteInput.SOURCE_FREE_FORM_INPUT)
            return try {
                acao.actionIntent.send(contexto, 0, leva)
                true
            } catch (_: PendingIntent.CanceledException) {
                false
            }
        }
    }
}
