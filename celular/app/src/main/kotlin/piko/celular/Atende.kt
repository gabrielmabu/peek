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
import piko.nucleo.Agendado
import piko.nucleo.Atendente
import piko.nucleo.IaDoAtendente
import piko.nucleo.Notificacao
import piko.nucleo.Parecer
import piko.nucleo.atende
import piko.nucleo.cartaoDaResposta
import piko.nucleo.chamarPor
import piko.nucleo.comecarRotina
import piko.nucleo.confirmacao
import piko.nucleo.consultaDoPlano
import piko.nucleo.cortar
import piko.nucleo.eAudio
import piko.nucleo.ecoa
import piko.nucleo.lerParecer
import piko.nucleo.podeComecar
import piko.nucleo.recadoPara
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.concurrent.Executors

/**
 * O atendente. Chega uma mensagem, a IA diz se está no que a pessoa deixou responder, e um aviso conta o que o cliente falou e a resposta. A
 * resposta vai pela notificação da conversa, sem abrir o aplicativo, e por isso funciona com o celular bloqueado e com o Piko fora da tela.
 */
object Atende {
    private const val CANAL = "atendente"
    private const val FEITO = "atendente-feito"
    private const val AVISO = 900
    private const val JUNTAR = 6_000L // quem escreve em pedaços termina de falar
    private const val CONTAGEM = 10_000L

    private class Espera(val marca: String, val n: Notificacao, val resposta: String, val quantidade: Int)

    private val principal = Handler(Looper.getMainLooper())
    private val fila = Executors.newSingleThreadExecutor()
    private val atendente = Atendente()
    private val chegando = mutableMapOf<String, Runnable>() // só na linha principal
    private val esperas = mutableMapOf<String, Espera>()
    private val indo = mutableMapOf<String, Runnable>()
    private val rotinas = mutableMapOf<String, Espera>() // a rotina que espera o sim dela
    private val emRotina = mutableMapOf<Int, Espera>() // o que um cliente pediu e ainda está sendo feito
    private val ouvindo = mutableSetOf<String>() // abri a conversa para ouvir: a notificação some, e não foi ela quem cuidou
    private val vistas = mutableMapOf<String, List<String>>() // o WhatsApp mostra de novo a mesma notificação por qualquer coisa

    private val mandadas = mutableMapOf<String, String>() // a última que foi em cada conversa: ela volta na notificação, e não é do cliente

    /** Há com quem pensar? */
    fun pensa(config: Config) = config.atendePeloPlano || ia(config) != null

    /** Pergunta ao Claude da conta dela, ou à IA da chave. */
    fun parecer(contexto: Context, n: Notificacao): Parecer {
        val config = Config(contexto)
        if (!config.atendePeloPlano) return ia(config)?.parecer(config.escopo, n) ?: Parecer("", "falta escolher quem pensa")
        val atendimento = PikoServico.vivo?.atendimento ?: return Parecer("", "estou desligado")
        return atendimento.consultar(consultaDoPlano(config.escopo, n))?.let(::lerParecer) ?: Parecer("", "o Claude não respondeu a tempo")
    }

    /** A IA da chave, se houver uma. */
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
            if (ecoa(n, mandadas[marca])) return@post
            val config = Config(contexto)
            // Com o recado ligado, o atendente espera: ninguém recebe duas respostas à mesma mensagem.
            val comRecado = config.recado.vale(LocalDateTime.now())
            if (if (comRecado) !config.recado.serve(n, LocalDateTime.now()) else !atende(config.escopo, n)) return@post
            val depois = Runnable {
                chegando.remove(marca)
                if (comRecado) return@Runnable deixarRecado(contexto, marca, n)
                fila.execute { pensar(contexto, marca, n) }
            }
            chegando[marca] = depois
            principal.postDelayed(depois, JUNTAR)
        }
    }

    /** O recado fixo que ela aprovou. Não passa por nenhuma IA, e vai uma vez para cada um. */
    private fun deixarRecado(contexto: Context, marca: String, n: Notificacao) {
        val config = Config(contexto)
        val recado = config.recado
        if (!recado.serve(n, LocalDateTime.now())) return // ela desligou, ou a hora acabou, enquanto eu esperava
        val texto = recadoPara(recado.texto, chamarPor(n, config.escopo.palavra))
        val foi = cartaoDaResposta(n, texto) != null && OuvinteServico.responder(contexto, marca, texto)
        if (foi) {
            config.recado = recado.avisado(n)
            mandadas[marca] = texto
        }
        anotar(contexto, n, if (foi) "Deixei o seu recado: $texto" else "O recado não foi")
        mostrar(contexto, marca, if (foi) "Deixei o seu recado para ${n.de}" else "O recado não foi para ${n.de}", "${falou(n)}\n\nRecado: $texto", feito = true)
    }

    /** A notificação saiu: a pessoa abriu a conversa, ou a dispensou. */
    fun saiu(contexto: Context, chave: String) {
        principal.post {
            if (chave in ouvindo) return@post
            chegando.remove(chave)?.let(principal::removeCallbacks)
            vistas.remove(chave)
            if (esperas.containsKey(chave)) largar(contexto, chave)
        }
    }

    private fun largar(contexto: Context, marca: String) {
        indo.remove(marca)?.let(principal::removeCallbacks)
        if (esperas.remove(marca) != null) avisos(contexto).cancel(marca, AVISO)
    }

    private fun pensar(contexto: Context, marca: String, veio: Notificacao) {
        val n = if (eAudio(veio)) ouvir(contexto, marca, veio) ?: return else atendente.comHistorico(veio)
        val parecer = try {
            parecer(contexto, n)
        } catch (erro: RuntimeException) {
            Parecer("", erro.message ?: "a IA não respondeu")
        }
        principal.post {
            if (vistas[marca] != veio.textos) return@post // chegou outra enquanto a IA pensava, ou a pessoa já cuidou desta
            val config = Config(contexto)
            val escopo = config.escopo
            if (!atende(escopo, veio)) return@post
            if (parecer.resposta.isEmpty() || cartaoDaResposta(n, parecer.resposta) == null) {
                return@post comVoce(contexto, marca, n, parecer.motivo.ifEmpty { "não posso responder a esta conversa" })
            }
            val quantidade = parecer.quantidade.takeIf { podeComecar(escopo, n, it, config.rotinas) } ?: 0
            esperas[marca] = Espera(marca, n, parecer.resposta, quantidade)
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

    private fun comVoce(contexto: Context, marca: String, n: Notificacao, motivo: String) {
        anotar(contexto, n, "Não respondi: $motivo")
        mostrar(contexto, marca, "${n.de} precisa de você", "${falou(n)}\n\nNão respondi: $motivo.")
    }

    /** O áudio só vira texto dentro da conversa. Sem a tela, ou sem o botão, fica com ela. */
    private fun ouvir(contexto: Context, marca: String, audio: Notificacao): Notificacao? {
        val atendimento = PikoServico.vivo?.atendimento
        principal.post { ouvindo += marca }
        val dito = if (atendimento?.livre() == true) atendimento.ouvirAudio(audio) { OuvinteServico.abrir(contexto, marca) } else null
        principal.postDelayed({ ouvindo -= marca }, 3_000)
        if (dito != null) {
            val falado = Notificacao(audio.app, audio.de, audio.textos.dropLast(1) + cortar(dito, 1000), audio.responde, audio.origem)
            return atendente.comHistorico(falado)
        }
        principal.post {
            if (vistas[marca] != audio.textos) return@post
            comVoce(contexto, marca, audio, if (atendimento?.livre() == true) "não consegui transcrever o áudio" else "é um áudio, e só ouço com a tela acesa e livre")
        }
        return null
    }

    private fun falou(n: Notificacao) = "No ${n.app.nome}: ${n.textos.takeLast(3).joinToString(" / ").takeLast(140)}"

    private fun enviar(contexto: Context, marca: String, sozinho: Boolean) {
        indo.remove(marca)?.let(principal::removeCallbacks)
        val espera = esperas.remove(marca) ?: return avisos(contexto).cancel(marca, AVISO)
        // Desligou o atendente durante a contagem? Então não vai.
        val pode = !sozinho || atendente.vaiSozinho(Config(contexto).escopo, espera.n, espera.resposta, LocalDateTime.now().hour)
        val conversa = marca.removePrefix(FIM)
        if (conversa == marca) vistas[marca] = espera.n.textos
        val foi = pode && OuvinteServico.responder(contexto, conversa, espera.resposta)
        if (foi) {
            mandadas[conversa] = espera.resposta
            atendente.respondi(espera.n, espera.resposta)
        }
        if (foi && sozinho) atendente.foi(espera.n)
        anotar(contexto, espera.n, if (foi) "${if (sozinho) "Respondi sozinho" else "Respondi com o seu sim"}: ${espera.resposta}" else "A resposta não foi")
        if (foi && espera.quantidade > 0) return rotina(contexto, marca, espera)
        if (foi) mostrar(contexto, marca, "Respondi ${espera.n.de}", "${falou(espera.n)}\n\nRespondi: ${espera.resposta}", feito = true)
        else mostrar(contexto, marca, "Não consegui responder ${espera.n.de}", "${falou(espera.n)}\n\nAbra a conversa para responder.")
    }

    /** O cliente disse quantos: começa a rotina, ou pergunta a ela. */
    private fun rotina(contexto: Context, marca: String, espera: Espera) {
        val config = Config(contexto)
        val n = espera.n
        val oQue = "“${config.escopo.pedido.rotina}” para ${n.de}: ${espera.quantidade}"
        if (!atendente.comecaSozinho(config.escopo, n, espera.quantidade, config.rotinas, LocalDateTime.now().hour)) {
            // Outra marca: a próxima mensagem do cliente troca o aviso da conversa, e não pode levar esta pergunta junto.
            val propria = "rotina $marca"
            rotinas[propria] = espera
            mostrar(contexto, marca, "Respondi ${n.de}", "${falou(n)}\n\nRespondi: ${espera.resposta}", feito = true)
            return mostrar(contexto, propria, "Começar a rotina?", "$oQue\n\n${falou(n)}\n\nRespondi: ${espera.resposta}", "Começar" to COMECAR, "Não" to NAO)
        }
        comecar(contexto, marca, espera, oQue)
    }

    private fun comecar(contexto: Context, marca: String, espera: Espera, oQue: String) {
        val config = Config(contexto)
        val foi = comecarRotina(config.escopo, espera.n, espera.quantidade, config, LocalDateTime.now())
        if (foi != null) {
            atendente.comecou(espera.n)
            emRotina[foi.id] = espera
        }
        anotar(contexto, espera.n, if (foi != null) "Comecei $oQue" else "Não consegui começar $oQue")
        mostrar(contexto, marca, if (foi != null) "Vou fazer a rotina" else "Não consegui começar a rotina", "$oQue\n\nRespondi: ${espera.resposta}", feito = foi != null)
        if (foi != null) Agenda.conferir(contexto)
    }

    /** A rotina que o cliente pediu terminou. Ele só fica sabendo se deu certo, e com as palavras que a pessoa escolheu. */
    fun rotinaAcabou(contexto: Context, qual: Agendado, deuCerto: Boolean) {
        val espera = emRotina.remove(qual.id) ?: return
        val escopo = Config(contexto).escopo
        val oQue = "“${qual.texto}” para ${qual.para}: ${qual.numero}"
        val fala = confirmacao(escopo, espera.quantidade)
        anotar(contexto, espera.n, if (deuCerto) "Terminei $oQue" else "Não terminei $oQue")
        // Se o cliente escreveu outra coisa nesse meio tempo, a conversa dele já tem uma resposta esperando: a confirmação vai num aviso à parte.
        val marca = "$FIM${espera.marca}"
        if (!deuCerto) return mostrar(contexto, marca, "A rotina não terminou", "$oQue\n\nNão confirmei ao cliente. Veja o que faltou.")
        if (fala.isEmpty()) return mostrar(contexto, marca, "A rotina terminou", oQue, feito = true)
        val nova = Espera(marca, espera.n, fala, 0)
        esperas[marca] = nova
        if (cartaoDaResposta(espera.n, fala) == null || !atendente.vaiSozinho(escopo, espera.n, fala, LocalDateTime.now().hour)) {
            return mostrar(contexto, marca, "Terminei. Confirmar para ${espera.n.de}?", "$oQue\n\nMensagem: $fala", "Enviar" to ENVIAR, "Não enviar" to NAO)
        }
        mostrar(contexto, marca, "Confirmo para ${espera.n.de} em ${CONTAGEM / 1000} segundos", "$oQue\n\nMensagem: $fala", "Cancelar" to NAO, "Enviar já" to ENVIAR)
        val vai = Runnable { enviar(contexto, marca, sozinho = true) }
        indo[marca] = vai
        principal.postDelayed(vai, CONTAGEM)
    }

    /** O toque da pessoa num botão do aviso. */
    fun tocou(contexto: Context, acao: String, marca: String) {
        val esperava = rotinas.remove(marca)
        if (acao == COMECAR) {
            return if (esperava != null) comecar(contexto, marca, esperava, "“${Config(contexto).escopo.pedido.rotina}” para ${esperava.n.de}: ${esperava.quantidade}")
            else avisos(contexto).cancel(marca, AVISO)
        }
        if (acao == ENVIAR) return enviar(contexto, marca, sozinho = false)
        esperas[marca]?.let { anotar(contexto, it.n, "Você não quis enviar: ${it.resposta}") }
        largar(contexto, marca)
        avisos(contexto).cancel(marca, AVISO)
    }

    private fun anotar(contexto: Context, n: Notificacao, oQue: String) =
        Registro(contexto).guardar("${LocalDateTime.now().format(DateTimeFormatter.ofPattern("dd/MM HH:mm"))}, atendente\n${n.de}, ${falou(n)}\n$oQue")

    private fun avisos(contexto: Context) = contexto.getSystemService(NotificationManager::class.java)

    private fun mostrar(contexto: Context, marca: String, titulo: String, texto: String, vararg botoes: Pair<String, String>, feito: Boolean = false) {
        val avisos = avisos(contexto)
        avisos.createNotificationChannel(NotificationChannel(CANAL, "Atendente: precisa de você", NotificationManager.IMPORTANCE_HIGH))
        avisos.createNotificationChannel(NotificationChannel(FEITO, "Atendente: já resolvido", NotificationManager.IMPORTANCE_LOW))
        // O Android junta os avisos parecidos num bloco fechado, e os botões somem. O que já foi feito fica quieto, em outro bloco.
        val canal = if (feito) FEITO else CANAL
        if (avisos.activeNotifications.any { it.tag == marca && it.id == AVISO && it.notification.channelId != canal }) avisos.cancel(marca, AVISO)
        val abre = PendingIntent.getActivity(contexto, 0, Intent(contexto, AtendenteActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val aviso = Notification.Builder(contexto, canal).setSmallIcon(R.drawable.mascote_liso).setContentTitle(titulo).setContentText(texto)
            .setStyle(Notification.BigTextStyle().bigText(texto)).setContentIntent(abre).setAutoCancel(true)
            .setVisibility(Notification.VISIBILITY_PRIVATE).setCategory(Notification.CATEGORY_MESSAGE)
        for ((rotulo, acao) in botoes) {
            val toque = Intent(contexto, AtendeReceiver::class.java).setAction(acao).putExtra("marca", marca)
            val leva = PendingIntent.getBroadcast(contexto, (acao + marca).hashCode(), toque, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            val botao = Notification.Action.Builder(Icon.createWithResource(contexto, R.drawable.mascote_liso), rotulo, leva)
            // Bloqueado, quem pegar o celular não responde por ela. Cancelar pode.
            if (Build.VERSION.SDK_INT >= 31 && acao != NAO) botao.setAuthenticationRequired(true)
            aviso.addAction(botao.build())
        }
        avisos.notify(marca, AVISO, aviso.build())
    }

    const val ENVIAR = "piko.celular.ATENDE_ENVIAR"
    private const val FIM = "fim "
    const val COMECAR = "piko.celular.ATENDE_COMECAR"
    const val NAO = "piko.celular.ATENDE_NAO"
}

/** Os botões dos avisos do atendente. Só o próprio Piko e o Android falam com este receptor. */
class AtendeReceiver : BroadcastReceiver() {
    override fun onReceive(contexto: Context, recado: Intent) = Atende.tocou(contexto.applicationContext, recado.action.orEmpty(), recado.getStringExtra("marca").orEmpty())
}
