package piko.celular

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import android.os.Build
import android.os.Handler
import android.os.Looper
import piko.nucleo.Atendente
import piko.nucleo.IaDoAtendente
import piko.nucleo.Notificacao
import piko.nucleo.Parecer
import piko.nucleo.atende
import piko.nucleo.cartaoDaResposta
import piko.nucleo.ecoa
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.concurrent.Executors

/**
 * O atendente. Chega uma mensagem, a IA diz se está no que a pessoa deixou responder, e um aviso conta o que o cliente falou e a resposta. A
 * resposta vai pela notificação da conversa, sem abrir o aplicativo, e por isso funciona com o celular bloqueado e com o Piko fora da tela.
 */
object Atende {
    private const val CANAL = "atendente"
    private const val AVISO = 900
    private const val JUNTAR = 6_000L // quem escreve em pedaços termina de falar
    private const val CONTAGEM = 10_000L

    private class Espera(val marca: String, val n: Notificacao, val resposta: String)

    private val principal = Handler(Looper.getMainLooper())
    private val fila = Executors.newSingleThreadExecutor()
    private val atendente = Atendente()
    private val chegando = mutableMapOf<String, Runnable>() // só na linha principal
    private val esperas = mutableMapOf<String, Espera>()
    private val indo = mutableMapOf<String, Runnable>()
    private val vistas = mutableMapOf<String, List<String>>() // o WhatsApp mostra de novo a mesma notificação por qualquer coisa

    private val mandadas = mutableMapOf<String, String>() // a última que foi em cada conversa: ela volta na notificação, e não é do cliente

    /** Quem pensa. Com o plano, o Claude só pensa quando a pessoa pede: aqui é preciso uma chave. */
    fun ia(config: Config): IaDoAtendente? {
        val claude = config.chave("gemini").isEmpty() || config.ia == "claude" && config.chave("claude").isNotEmpty()
        val chave = config.chave(if (claude) "claude" else "gemini").ifEmpty { return null }
        val teste = if (BuildConfig.DEBUG) config.guardado.getString("endereco", null) else null
        return if (teste != null) IaDoAtendente(chave, claude, teste, config) else IaDoAtendente(chave, claude, gasto = config)
    }

    /** Chegou ou mudou a notificação de uma conversa. */
    fun chegou(contexto: Context, n: Notificacao) {
        val marca = n.origem.toString()
        principal.post {
            // Outra mensagem, ou a própria pessoa respondeu: a resposta que esperava não serve mais.
            if (vistas[marca] == n.textos && !n.minha) return@post
            chegando.remove(marca)?.let(principal::removeCallbacks)
            largar(contexto, marca)
            vistas[marca] = n.textos
            if (vistas.size > 200) vistas.remove(vistas.keys.first())
            if (ecoa(n, mandadas[marca]) || !atende(Config(contexto).escopo, n)) return@post
            val depois = Runnable {
                chegando.remove(marca)
                fila.execute { pensar(contexto, marca, n) }
            }
            chegando[marca] = depois
            principal.postDelayed(depois, JUNTAR)
        }
    }

    /** A notificação saiu: a pessoa abriu a conversa, ou a dispensou. */
    fun saiu(contexto: Context, chave: String) {
        principal.post {
            chegando.remove(chave)?.let(principal::removeCallbacks)
            vistas.remove(chave)
            if (esperas.containsKey(chave)) largar(contexto, chave)
        }
    }

    private fun largar(contexto: Context, marca: String) {
        indo.remove(marca)?.let(principal::removeCallbacks)
        if (esperas.remove(marca) != null) avisos(contexto).cancel(marca, AVISO)
    }

    private fun pensar(contexto: Context, marca: String, n: Notificacao) {
        val config = Config(contexto)
        val parecer = try {
            ia(config)?.parecer(config.escopo, n) ?: Parecer("", "falta a chave da IA")
        } catch (erro: RuntimeException) {
            Parecer("", erro.message ?: "a IA não respondeu")
        }
        principal.post {
            if (vistas[marca] != n.textos) return@post // chegou outra enquanto a IA pensava, ou a pessoa já cuidou desta
            val escopo = Config(contexto).escopo
            if (!atende(escopo, n)) return@post
            if (parecer.resposta.isEmpty() || cartaoDaResposta(n, parecer.resposta) == null) {
                val motivo = parecer.motivo.ifEmpty { "não posso responder a esta conversa" }
                anotar(contexto, n, "Não respondi: $motivo")
                return@post mostrar(contexto, marca, "${n.de} precisa de você", "${falou(n)}\n\nNão respondi: $motivo.")
            }
            esperas[marca] = Espera(marca, n, parecer.resposta)
            val texto = "${falou(n)}\n\nResposta: ${parecer.resposta}"
            if (!atendente.vaiSozinho(escopo, n, parecer.resposta, LocalDateTime.now().hour)) {
                return@post mostrar(contexto, marca, "Responder ${n.de}?", texto, "Enviar" to ENVIAR, "Não enviar" to NAO)
            }
            mostrar(contexto, marca, "Respondo ${n.de} em ${CONTAGEM / 1000} segundos", texto, "Cancelar" to NAO, "Enviar já" to ENVIAR)
            val vai = Runnable { enviar(contexto, marca, sozinho = true) }
            indo[marca] = vai
            principal.postDelayed(vai, CONTAGEM)
        }
    }

    private fun falou(n: Notificacao) = "No ${n.app.nome}: ${n.textos.takeLast(3).joinToString(" / ").takeLast(140)}"

    private fun enviar(contexto: Context, marca: String, sozinho: Boolean) {
        indo.remove(marca)?.let(principal::removeCallbacks)
        val espera = esperas.remove(marca) ?: return avisos(contexto).cancel(marca, AVISO)
        // Desligou o atendente durante a contagem? Então não vai.
        val pode = !sozinho || atendente.vaiSozinho(Config(contexto).escopo, espera.n, espera.resposta, LocalDateTime.now().hour)
        vistas[marca] = espera.n.textos
        val foi = pode && OuvinteServico.responder(contexto, marca, espera.resposta)
        if (foi) mandadas[marca] = espera.resposta
        if (foi && sozinho) atendente.foi(espera.n)
        anotar(contexto, espera.n, if (foi) "${if (sozinho) "Respondi sozinho" else "Respondi com o seu sim"}: ${espera.resposta}" else "A resposta não foi")
        if (foi) mostrar(contexto, marca, "Respondi ${espera.n.de}", "${falou(espera.n)}\n\nRespondi: ${espera.resposta}")
        else mostrar(contexto, marca, "Não consegui responder ${espera.n.de}", "${falou(espera.n)}\n\nAbra a conversa para responder.")
    }

    /** O toque da pessoa num botão do aviso. */
    fun tocou(contexto: Context, acao: String, marca: String) {
        if (acao == ENVIAR) return enviar(contexto, marca, sozinho = false)
        esperas[marca]?.let { anotar(contexto, it.n, "Você não quis enviar: ${it.resposta}") }
        largar(contexto, marca)
        avisos(contexto).cancel(marca, AVISO)
    }

    private fun anotar(contexto: Context, n: Notificacao, oQue: String) =
        Registro(contexto).guardar("${LocalDateTime.now().format(DateTimeFormatter.ofPattern("dd/MM HH:mm"))}, atendente\n${n.de}, ${falou(n)}\n$oQue")

    private fun avisos(contexto: Context) = contexto.getSystemService(NotificationManager::class.java)

    private fun mostrar(contexto: Context, marca: String, titulo: String, texto: String, vararg botoes: Pair<String, String>) {
        val avisos = avisos(contexto)
        avisos.createNotificationChannel(NotificationChannel(CANAL, "Atendente", NotificationManager.IMPORTANCE_HIGH))
        val abre = PendingIntent.getActivity(contexto, 0, Intent(contexto, AtendenteActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val aviso = Notification.Builder(contexto, CANAL).setSmallIcon(R.drawable.mascote_liso).setContentTitle(titulo).setContentText(texto)
            .setStyle(Notification.BigTextStyle().bigText(texto)).setContentIntent(abre).setAutoCancel(true)
            .setVisibility(Notification.VISIBILITY_PRIVATE).setCategory(Notification.CATEGORY_MESSAGE)
        for ((rotulo, acao) in botoes) {
            val toque = Intent(contexto, AtendeReceiver::class.java).setAction(acao).putExtra("marca", marca)
            val leva = PendingIntent.getBroadcast(contexto, (acao + marca).hashCode(), toque, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            val botao = Notification.Action.Builder(Icon.createWithResource(contexto, R.drawable.mascote_liso), rotulo, leva)
            // Bloqueado, quem pegar o celular não responde por ela. Cancelar pode.
            if (Build.VERSION.SDK_INT >= 31 && acao == ENVIAR) botao.setAuthenticationRequired(true)
            aviso.addAction(botao.build())
        }
        avisos.notify(marca, AVISO, aviso.build())
    }

    const val ENVIAR = "piko.celular.ATENDE_ENVIAR"
    const val NAO = "piko.celular.ATENDE_NAO"
}

/** Os botões dos avisos do atendente. Só o próprio Piko e o Android falam com este receptor. */
class AtendeReceiver : BroadcastReceiver() {
    override fun onReceive(contexto: Context, recado: Intent) = Atende.tocou(contexto.applicationContext, recado.action.orEmpty(), recado.getStringExtra("marca").orEmpty())
}
