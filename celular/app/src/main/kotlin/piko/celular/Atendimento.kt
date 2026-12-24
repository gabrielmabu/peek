package piko.celular

import android.accessibilityservice.AccessibilityService
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.widget.Toast
import kotlinx.serialization.json.JsonObject
import piko.nucleo.Agendado
import piko.nucleo.App
import piko.nucleo.CLAUDE_DO_CELULAR
import piko.nucleo.Cartao
import piko.nucleo.Conversa
import piko.nucleo.Fio
import piko.nucleo.Linha
import piko.nucleo.NaoDeu
import piko.nucleo.Notificacao
import piko.nucleo.Pessoa
import piko.nucleo.Presenca
import piko.nucleo.Regras
import piko.nucleo.Relator
import piko.nucleo.Resposta
import piko.nucleo.TELA_INICIAL
import piko.nucleo.Tecla
import piko.nucleo.corrige
import piko.nucleo.falado
import piko.nucleo.pedidoDaRotina
import piko.nucleo.respostaFalada
import piko.nucleo.senhaFalada
import piko.nucleo.terminouMesmo
import piko.nucleo.transcrever
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

/**
 * Junta o mascote, o painel, a voz e a conversa. A conversa trabalha em outra linha de execução e chama os métodos de
 * Presenca e Pessoa; tudo o que mexe na tela volta para a principal.
 */
class Atendimento(private val servico: PikoServico) : Presenca, Pessoa {
    private val principal = Handler(Looper.getMainLooper())
    val config = Config(servico)
    private val painel = Painel(servico, ::tocaram, ::seguraram)
    private val voz = Voz(servico)
    val celular = Celular(servico, painel)
    private val relator = Relator(config, dolar = config::dolar, guardar = Registro(servico)::guardar)
    private val conversa = Conversa(celular, this, config, this, relator, ::levar, bloqueado = { celular.bloqueado() }) { config.cerebro(relator) }
    private var fio: Fio? = null // até a ponte, por onde chega o Claude do plano
    private var acordado = false // a tela está acesa e desbloqueada

    /** Quem espera o meu nome. Falta em Android antigo. */
    val escuta = if (Build.VERSION.SDK_INT >= Escuta.ANDROID) Escuta(servico, config::apelidos, ::chamaram) else null
    private val cuidar = Runnable { cuidarDaEscuta() }

    /** Como está o caminho até a ponte. */
    var linha = Linha.DESLIGADA
        private set
    private var saindo = false // um banco está abrindo, e eu já estou de saída

    @Volatile
    private var icones = emptyMap<String, App>() // os aplicativos que me fazem sair, pelo nome do ícone

    /** `aviso`: ninguém pergunta nada, e a mensagem vai sozinha se ela não cancelar. */
    private class Espera(val cartao: Cartao?, val aviso: Boolean = false) {
        val resposta = ArrayBlockingQueue<Resposta>(1)
        var explicou = false
    }

    private var espera: Espera? = null // a pergunta que espera a pessoa
    private var naMao = false // a pessoa está falando, escrevendo ou no menu
    private var depois: (() -> Unit)? = null // o que o Piko quis mostrar enquanto isso
    private var dito = "" // o que o Piko já disse neste pedido
    private var falta = "" // o que disso ainda não saiu em voz alta
    private var duvida = "" // o que o Claude quer saber, até a pessoa responder
    @Volatile
    private var aula: Pair<String, List<String>>? = null // o que ela está me ensinando, e os passos até aqui
    private val fimDaAula = Runnable {
        aula = null
        if (!conversa.trabalhando && !naMao) descansar()
    }
    private val fecha = Runnable { descansar() }

    /** A tela está apagada há uns minutos: ninguém percebe a troca de versão. */
    private val atualiza = Runnable {
        val naFrente = servico.frente()
        Atualiza.quandoDer(servico, trabalhando, App(celular.nomes.de(naFrente), naFrente))
    }
    val trabalhando get() = conversa.trabalhando

    /** Com o Claude no modo de voz, o que eu dissesse entraria no microfone dele, e o meu ouviria o que é para ele. Aí eu só mostro. */
    private val falo get() = config.fala && !conversa.conector.falaLa
    private val agenda = Runnable { Agenda.conferir(servico) }

    @Volatile
    private var ligado = false

    private val bloqueio = object : BroadcastReceiver() {
        override fun onReceive(contexto: Context, aviso: Intent) {
            val bloqueado = aviso.action == Intent.ACTION_SCREEN_OFF || (aviso.action == Intent.ACTION_SCREEN_ON && celular.bloqueado())
            if (bloqueado) calarEFechar()
            if (aviso.action == Intent.ACTION_SCREEN_OFF) principal.postDelayed(atualiza, if (BuildConfig.DEBUG) 3_000 else 120_000) else principal.removeCallbacks(atualiza)
            painel.bloqueado = bloqueado
            acordado = !bloqueado
            if (acordado && aula != null && !conversa.trabalhando) descansar()
            esperarOClaude()
            cuidarDaEscuta()
            verAgenda()
            if (BuildConfig.DEBUG) Espiao.tela(acordado)
        }
    }

    fun abrir() {
        ligado = true
        config.ligar = true
        VoltaServico.voltei(servico)
        painel.perguntaDoAndroid = true // até ver quem está na frente: posso ter voltado com a pergunta na tela
        principal.postDelayed(vejaPergunta, 400)
        mostrarBoneco()
        painel.abrir()
        lerIcones()
        val avisos = IntentFilter(Intent.ACTION_SCREEN_OFF).apply {
            addAction(Intent.ACTION_SCREEN_ON)
            addAction(Intent.ACTION_USER_PRESENT)
        }
        servico.registerReceiver(bloqueio, avisos)
        acordado = !celular.bloqueado() && servico.getSystemService(PowerManager::class.java).isInteractive
        painel.bloqueado = !acordado
        esperarOClaude()
        cuidarDaEscuta()
        verAgenda()
        if (BuildConfig.DEBUG) principal.postDelayed({ Espiao.ligado(painel.mascote) }, 800)
    }

    fun encerrar() {
        ligado = false
        servico.unregisterReceiver(bloqueio)
        fio?.desligar()
        parar()
        principal.removeCallbacks(fecha)
        principal.removeCallbacks(vejaQuem)
        principal.removeCallbacks(vejaPergunta)
        principal.removeCallbacks(atualiza)
        principal.removeCallbacks(agenda)
        principal.removeCallbacks(fimDaAula)
        cuidarDaEscuta()
        voz.encerrar()
        painel.encerrar()
    }

    /** O que vem da conversa pode chegar depois de o serviço desligar. Aí não há mais tela para mexer. */
    private fun naTela(faz: () -> Unit) {
        principal.post { if (ligado) faz() }
    }

    fun girou() = painel.girou()

    /** A pessoa escolheu ver o mascote sempre, ou só enquanto eu trabalho. */
    fun mostrarBoneco() {
        painel.fica = config.boneco
    }

    /** Um aplicativo veio para a frente: pelo ícone, por uma notificação ou por um link. */
    fun abriram(pacote: String) {
        darLugar(App(celular.nomes.de(pacote), pacote))
        if (Regras.perguntaDoAndroid(pacote)) painel.perguntaDoAndroid = true
        principal.removeCallbacks(vejaPergunta)
        principal.postDelayed(vejaPergunta, 400)
        if (pacote != CLAUDE_DO_CELULAR && !conversa.conector.aberto && !painel.naConversa) return
        principal.removeCallbacks(vejaQuem)
        principal.postDelayed(vejaQuem, 400)
    }

    private val vejaPergunta = Runnable { painel.perguntaDoAndroid = Regras.perguntaDoAndroid(servico.frente()) }

    /** A pessoa foi para a conversa com o Claude, ou saiu dela? Lá, quem digita é ela. */
    private val vejaQuem = Runnable {
        val noClaude = servico.frente() == CLAUDE_DO_CELULAR
        painel.naConversa = noClaude
        if (noClaude) conversa.conector.voltaram()
        if (conversa.conector.aberto && espera == null && !naMao) mostrarTeclado(noClaude)
    }

    /**
     * A pessoa tocou em alguma coisa. Se foi no ícone de um banco, ele vai abrir: saindo já, ele nem chega a me ver. O ícone pode
     * se chamar “Banco, 2 notificações”.
     */
    fun tocaram(onde: String, textos: List<CharSequence>) {
        if (icones.isEmpty() || celular.nomes.de(onde) != TELA_INICIAL) return
        textos.firstNotNullOfOrNull { icones[it.toString()] ?: icones[it.toString().substringBefore(',')] }?.let(::darLugar)
    }

    /** Se é um banco, eu me desligo antes, e ele abre sem mim. */
    private fun darLugar(app: App) {
        if (saindo || !Regras.saio(app, config.desligo)) return
        saindo = true
        celular.sairDeCena(app, "")
    }

    /** Me ligaram com um banco já aberto. Saio sem abrir de novo, para a pessoa não perder o que estava fazendo. */
    fun jaAberto(pacote: String) {
        if (saindo || !Regras.saio(App(celular.nomes.de(pacote), pacote), config.desligo)) return
        saindo = true
        Toast.makeText(servico, "Com o banco aberto eu fico desligado. ${Volta.como(servico)}.", Toast.LENGTH_LONG).show()
        VoltaServico.esperar(servico, pacote)
        servico.disableSelf()
    }

    fun lerIcones() {
        thread(name = "icones") { icones = celular.nomes.todos().filter { Regras.saio(it, config.desligo) }.associateBy { it.nome } }
    }

    fun trocarCerebro() {
        mostrarBoneco()
        conversa.trocarCerebro()
        esperarOClaude()
    }

    // --- o Claude do plano ---

    /** Quem escolheu o plano é atendido enquanto pode ver o que acontece: com a tela acesa e desbloqueada. */
    private fun esperarOClaude() {
        if (ligado && (acordado && config.ia == Config.PLANO || consultando)) (fio ?: novoFio().also { fio = it }).ligar() else fio?.desligar()
    }

    @Volatile
    private var consultando = false

    /** O atendente pergunta ao Claude da pessoa. Só para isso a ponte me alcança com o celular bloqueado. Chamado de outra linha de execução. */
    fun consultar(pedido: JsonObject): String? {
        if (!ligado) throw NaoDeu("estou desligado")
        consultando = true
        principal.post(::esperarOClaude)
        try {
            return conversa.conector.consultar(pedido) { config.tarefa.comecar() }
        } finally {
            consultando = false
            principal.postDelayed(::esperarOClaude, 5_000) // a última resposta ainda está indo para a ponte
        }
    }

    /** Abre a conversa e lê a transcrição do áudio. Devolve null se agora não dá, ou se não achei o botão. */
    fun ouvirAudio(n: Notificacao, abrir: () -> Boolean): String? {
        if (!livre()) return null
        return conversa.naVez {
            if (!avisar(Cartao("Vou ouvir o áudio de ${n.de}", listOf("No" to n.app.nome), sim = "Ouvir"))) return@naVez null
            transcrever(celular, n, abrir).also { celular.tecla(Tecla.VOLTAR) }
        }
    }

    /** A tela está à vista, e nem ela nem eu estamos no meio de algo comigo. */
    fun livre() = ligado && acordado && !saindo && !naMao && espera == null && aula == null && !conversa.trabalhando && !conversa.conector.aberto

    private fun novoFio(): Fio {
        lateinit var novo: Fio
        novo = Fio(
            config.ponte, config.segredo(), conversa.conector::atender, conversa.conector::desistiram,
            { nova, veio ->
                naTela {
                    if (fio !== novo) return@naTela
                    linha = nova
                    if (veio && !config.claudeVeio) {
                        config.claudeVeio = true
                        Toast.makeText(servico, "O Claude já me achou. Pode pedir por lá.", Toast.LENGTH_LONG).show()
                    }
                    PikoServico.pagina?.refazer()
                }
            },
        )
        return novo
    }

    /** A chave mudou, e quem tem a antiga não chega mais aqui. */
    fun trocarSegredo() {
        fio?.desligar()
        fio = null
        linha = Linha.DESLIGADA
        esperarOClaude()
    }

    /** Com o plano, o que a pessoa pede aqui começa a tarefa dela no Claude. Sem a tarefa, vai para uma conversa nova. */
    private fun levar(pedido: String): String? {
        val tarefa = config.tarefa
        return when {
            config.ia != Config.PLANO -> null
            !config.claudeVeio -> "Falta ligar o Claude a mim. Abra o Piko, toque em Conector do Claude e siga os passos."
            tarefa.pronta -> tarefa.comecar()
            else -> celular.levarAoClaude(pedido, relator::naoEnviei) { conversa.conector.aberto }
                .let { if (it == Celular.ENVIADO && aula != null) "" else it } // na aula, o passo só acaba quando ele fizer
        }
    }

    // --- chamar pelo nome ---

    /**
     * Liga e desliga a escuta conforme o que está acontecendo, algumas vezes por segundo. Ela fica de fora enquanto o microfone é de outro,
     * enquanto eu falo, com um cartão aberto e quando este celular está tocando algo: ela ouviria isso, e não a pessoa.
     */
    fun cuidarDaEscuta() {
        principal.removeCallbacks(cuidar)
        val escuta = escuta ?: return
        val quer = ligado && acordado && config.peloNome && voz.podeOuvir()
        val livre = !naMao && espera == null && duvida.isEmpty() && !voz.ouvindo && !voz.falando && !voz.ocupada(escuta.sessao)
        if (quer && (livre || escuta.atendendo)) escuta.ligar() else escuta.desligar()
        if (quer) principal.postDelayed(cuidar, 300)
    }

    /** Alguém disse o meu nome. O que veio depois dele é o pedido, como se a pessoa tivesse tocado em mim. */
    private fun chamaram(pedido: String, acabou: Boolean) {
        principal.removeCallbacks(fecha)
        naMao = true
        painel.mascote.estado = Mascote.Estado.OUVINDO
        when {
            !acabou -> painel.dizer(pedido.ifEmpty { "Estou ouvindo…" }, "Cancelar", ::tocaram)
            pedido.isEmpty() -> ouvir() // só chamou, e agora vai falar
            else -> recebeu(pedido)
        }
    }

    /** O Piko só mexe no painel quando a pessoa não está falando, escrevendo ou escolhendo no menu. */
    private fun mostrar(faz: () -> Unit) {
        if (naMao) depois = faz else faz()
    }

    // --- a pessoa chama ---

    private fun tocaram() {
        espera?.takeIf { it.aviso }?.let { responder(it, Resposta.NAO) } // quem me chama agora quer mudar alguma coisa
        when {
            naMao -> recebeu("")
            voz.ouvindo -> voz.pararDeOuvir()
            espera != null && espera?.cartao?.soToque != false -> Unit // senha e dinheiro não se resolvem por voz
            else -> {
                voz.calar()
                ouvir()
            }
        }
    }

    private fun seguraram() {
        if (espera != null) return
        voz.pararDeOuvir()
        voz.calar()
        principal.removeCallbacks(fecha)
        painel.mascote.estado = Mascote.Estado.REPOUSO
        naMao = true
        painel.menu(
            listOf(
                "Escrever um pedido" to ::escrever,
                "Ajustes do Piko" to {
                    recebeu("")
                    abrirAjustes()
                },
                "Desligar o Piko" to servico::desligar,
                "Fechar" to { recebeu("") },
            ),
        )
    }

    private fun escrever() {
        voz.calar()
        naMao = true
        mostrarTeclado(true)
        painel.escrever(enviar = ::recebeu, desistir = { recebeu("") })
    }

    private fun abrirAjustes() = servico.startActivity(Intent(servico, InicioActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))

    private fun ouvir() {
        principal.removeCallbacks(fecha)
        if (config.fala) voz.preparar()
        if (!voz.podeOuvir()) {
            painel.dizer("Preciso do microfone para ouvir você.", "Abrir o Piko") {
                painel.fechar()
                abrirAjustes()
            }
            return
        }
        val pergunta = espera // com um cartão aberto, o microfone só espera um sim ou um não
        naMao = pergunta == null
        painel.mascote.estado = Mascote.Estado.OUVINDO
        fun mostra(texto: String) = if (aula != null) mostrarAula(listOf(duvida, texto).filter { it.isNotEmpty() }.joinToString("\n\n")) else painel.dizer(if (duvida.isEmpty()) texto else "$duvida\n\n$texto", "Cancelar", ::tocaram)
        if (pergunta == null) mostra("Estou ouvindo…")
        escuta?.desligar() // o microfone é um só
        if (BuildConfig.DEBUG) Espiao.abriuMicrofone()
        voz.ouvir(
            parcial = { if (pergunta == null) mostra(it) },
            volume = { painel.mascote.nivel = it },
            fim = { texto, problema ->
                if (BuildConfig.DEBUG) Espiao.ouviu(texto, problema)
                painel.mascote.nivel = 0f
                if (pergunta == null) recebeu(texto, problema) else responderPorTexto(pergunta, texto)
            },
        )
    }

    /** O que a pessoa falou ou escreveu. Vazio quando ela desistiu ou não deu para entender. */
    private fun recebeu(texto: String, problema: String = "") {
        voz.pararDeOuvir()
        escuta?.desligar()
        painel.mascote.nivel = 0f
        naMao = false
        val perguntou = espera // chegou enquanto a pessoa falava, e ela ainda não viu
        val faz = depois
        depois = null
        if (conversa.trabalhando) mostrarTeclado(false)
        when {
            texto.isNotBlank() -> {
                conversa.ouvir(texto)
                if (perguntou != null) responder(perguntou, Resposta.NAO) else if (conversa.trabalhando) passo("Entendi")
            }
            faz != null -> faz()
            duvida.isNotEmpty() -> mostrarDuvida()
            conversa.trabalhando -> passo("Continuando")
            problema.isEmpty() -> descansar()
            else -> {
                painel.mascote.estado = Mascote.Estado.REPOUSO
                painel.dizer(problema, "Fechar", ::descansar)
                principal.postDelayed(fecha, 8000)
            }
        }
    }

    private fun responderPorTexto(qual: Espera, texto: String) {
        val cartao = qual.cartao ?: return
        val resposta = respostaFalada(texto, cartao)
        when {
            resposta != null -> responder(qual, if (resposta) Resposta.SIM else Resposta.NAO)
            corrige(texto) -> {
                conversa.ouvir(texto)
                responder(qual, Resposta.NAO)
            }
            // Falou outra coisa. Explica uma vez só: a conversa pode nem ser com ele.
            texto.isNotBlank() && !qual.explicou && podeResponderFalando(cartao) -> {
                qual.explicou = true
                voz.falar("Diga “${cartao.senhaFalada}”, ou “não” e o que mudar.")
                voz.quandoCalar { if (espera === qual) ouvir() }
            }
        }
    }

    private fun podeResponderFalando(cartao: Cartao) = !cartao.soToque && falo && voz.podeOuvir()

    /** Na versão de teste, um pedido vindo do computador no lugar da voz. */
    fun pedir(texto: String) {
        principal.removeCallbacks(fecha)
        espera?.let { responderPorTexto(it, texto) } ?: recebeu(texto)
    }

    private fun parar() {
        duvida = ""
        conversa.parar()
        espera?.resposta?.offer(Resposta.NAO)
        voz.pararDeOuvir()
        voz.calar()
    }

    private fun descansar() {
        principal.removeCallbacks(fecha)
        painel.mascote.estado = Mascote.Estado.REPOUSO
        if (aula != null && acordado) mostrarAula(if (aula?.second?.isNotEmpty() == true) "" else if (conversa.conector.falaLa) "Fale com o Claude, e eu anoto aqui." else "Toque em mim para dizer o próximo passo.") else painel.fechar()
    }

    // --- o que ela agendou ---

    /** O celular acabou de ser desbloqueado, ou eu de ligar: deixo a tela assentar e vejo se há algo esperando. */
    private fun verAgenda() {
        principal.removeCallbacks(agenda)
        if (ligado && acordado) principal.postDelayed(agenda, 2500)
    }

    /** Chegou a hora disto. Devolve false se agora não dá: bloqueado, ou com um banco abrindo. Ocupado, tento de novo daqui a pouco. */
    fun fazerAgendado(qual: Agendado): Boolean {
        if (!ligado || !acordado || saindo || celular.bloqueado()) return false
        if (naMao || espera != null || aula != null || conversa.trabalhando || conversa.conector.aberto) {
            principal.removeCallbacks(agenda)
            principal.postDelayed(agenda, 20_000)
            return true
        }
        Agenda.tirar(servico, qual)
        if (qual.tipo == Agendado.Tipo.ROTINA) {
            if (qual.para.isNotEmpty()) doCliente = qual
            conversa.ouvir(pedidoDaRotina(qual))
        } else if (!conversa.mandarAgendada(qual) { fala -> Agenda.avisar(servico, qual, "Agendado", fala) }) {
            Agenda.avisar(servico, qual, "Agendado", "Não mandei: eu estava no meio de outra coisa. ${qual.resumo()}")
        }
        return true
    }

    // --- ela me ensina ---

    override fun aprendendo(nome: String, passos: List<String>) = naTela {
        aula = if (nome.isEmpty()) null else nome to passos
        principal.removeCallbacks(fimDaAula)
        if (aula != null) principal.postDelayed(fimDaAula, 600_000)
    }

    override fun anotando() = naTela { if (espera == null) mostrar(::descansar) }

    override fun outroOuve() = voz.outroOuve(escuta?.sessao ?: 0)

    /** A lista fica à vista entre um passo e outro. Os botões valem como se ela tivesse falado. */
    private fun mostrarAula(fala: String) {
        val (nome, passos) = aula ?: return
        painel.aula(nome, passos, fala, apagar = { recebeu("apaga o último") }, terminar = { recebeu("pronto") })
    }

    // --- a conversa conta o que está fazendo ---

    private fun mostrarTeclado(sim: Boolean) {
        val modo = if (sim) AccessibilityService.SHOW_MODE_AUTO else AccessibilityService.SHOW_MODE_HIDDEN
        servico.softKeyboardController.setShowMode(modo)
    }

    private var doCliente: Agendado? = null // a rotina que um cliente pediu, até ela terminar

    override fun comecou() {
        config.atualizarDolar()
        naTela {
            principal.removeCallbacks(fecha)
            voz.calar()
            dito = ""
            falta = ""
            mostrarTeclado(servico.frente() == CLAUDE_DO_CELULAR) // aberto, ele taparia os botões que o Piko vai tocar
        }
    }

    override fun passo(texto: String) {
        naTela {
            if (espera != null) return@naTela
            duvida = ""
            mostrar {
                painel.mascote.estado = Mascote.Estado.PENSANDO
                painel.dizer("$texto…", "Parar", ::parar)
            }
        }
    }

    override fun dizer(frase: String) {
        if (BuildConfig.DEBUG) Espiao.disse(frase)
        naTela {
            dito = "$dito $frase".trim()
            falta = "$falta $frase".trim()
            mostrar(::contar)
        }
    }

    override fun perguntar(frase: String) {
        if (BuildConfig.DEBUG) Espiao.disse(frase)
        naTela {
            duvida = frase
            mostrar {
                mostrarDuvida()
                if (falo) voz.falar(frase)
                voz.quandoCalar { if (duvida == frase && !naMao && falo && voz.podeOuvir()) ouvir() }
            }
        }
    }

    private fun mostrarDuvida() {
        principal.removeCallbacks(fecha)
        painel.mascote.estado = Mascote.Estado.REPOUSO
        if (aula != null) return mostrarAula(duvida)
        painel.responder(duvida, escrever = ::escrever, parar = ::parar)
    }

    private fun contar() {
        painel.mascote.estado = Mascote.Estado.FALANDO
        painel.dizer(dito, if (conversa.trabalhando) "Parar" else "Fechar", ::calarEFechar)
        if (falo && falta.isNotEmpty()) voz.falar(falta)
        falta = ""
    }

    private fun contarNaAula() {
        painel.mascote.estado = Mascote.Estado.FALANDO
        mostrarAula(dito)
        if (falo && falta.isNotEmpty()) voz.falar(falta)
        falta = ""
    }

    private fun calarEFechar() {
        naMao = false
        depois = null
        parar()
        descansar()
    }

    override fun terminou(esperaResposta: Boolean) {
        if (BuildConfig.DEBUG) Espiao.acabou()
        val agiu = conversa.agiu
        naTela {
            doCliente?.let { Atende.rotinaAcabou(servico, it, terminouMesmo(dito, agiu)) }
            doCliente = null
            mostrarTeclado(true)
            mostrar {
                if (dito.isEmpty()) return@mostrar descansar()
                if (aula == null || !esperaResposta) contar() else contarNaAula()
                voz.quandoCalar {
                    painel.mascote.estado = Mascote.Estado.REPOUSO
                    if (esperaResposta && voz.podeOuvir() && falo) ouvir() else principal.postDelayed(fecha, 4000L + dito.length * 50)
                }
            }
        }
    }

    // --- o que só a pessoa decide ---

    override fun autorizar(cartao: Cartao, segundos: Long): Resposta {
        if (!ligado) return Resposta.NAO
        val nova = Espera(cartao)
        naTela {
            espera = nova
            mostrar { abrirCartao(nova, cartao) }
        }
        val resposta = nova.resposta.poll(segundos, TimeUnit.SECONDS) ?: Resposta.NAO
        naTela { fecharEspera(nova) }
        return resposta
    }

    override fun desistir() = naTela { espera?.let { responder(it, Resposta.NAO) } }

    private fun abrirCartao(nova: Espera, cartao: Cartao) {
        if (espera !== nova) return
        principal.removeCallbacks(fecha)
        voz.pararDeOuvir()
        voz.calar()
        painel.mascote.estado = Mascote.Estado.OUVINDO
        val falando = podeResponderFalando(cartao)
        painel.perguntar(cartao, if (falando) "Toque, ou diga “${cartao.senhaFalada}”" else "") {
            responder(nova, it)
            if (it == Resposta.SEMPRE) Toast.makeText(servico, "Anotado. Para eu voltar a perguntar, abra o Piko.", Toast.LENGTH_LONG).show()
        }
        if (falo) voz.falar(cartao.falado() + if (cartao.soToque) " Se estiver certo, toque no botão." else "")
        voz.quandoCalar { if (espera === nova && falando) ouvir() }
    }

    /** O tempo só corre com o aviso na tela: se ela está falando comigo, ele espera a vez. */
    override fun avisar(cartao: Cartao, segundos: Long): Boolean {
        if (!ligado) return false
        val tempo = if (BuildConfig.DEBUG) config.guardado.getLong("aviso", segundos) else segundos
        val nova = Espera(cartao, aviso = true)
        naTela {
            espera = nova
            mostrar {
                if (espera !== nova) return@mostrar
                principal.removeCallbacks(fecha)
                voz.calar()
                painel.mascote.estado = Mascote.Estado.FALANDO
                contagem(nova, tempo, painel.avisar(cartao) { responder(nova, Resposta.NAO) })
            }
        }
        val resposta = nova.resposta.poll(tempo + 60, TimeUnit.SECONDS)
        naTela { fecharEspera(nova) }
        return resposta == Resposta.SIM
    }

    private fun contagem(qual: Espera, faltam: Long, conta: (Long) -> Unit) {
        if (espera !== qual) return
        if (faltam == 0L) return responder(qual, Resposta.SIM)
        conta(faltam)
        principal.postDelayed({ contagem(qual, faltam - 1, conta) }, 1000)
    }

    private fun responder(qual: Espera, resposta: Resposta) {
        qual.resposta.offer(resposta)
        fecharEspera(qual)
    }

    private fun fecharEspera(qual: Espera) {
        if (espera !== qual) return
        espera = null
        voz.pararDeOuvir()
        voz.calar()
        if (conversa.trabalhando) passo("Continuando")
    }

    override fun esperar(recado: String, segundos: Long, pronto: () -> Boolean): Boolean {
        val nova = Espera(null)
        naTela {
            espera = nova
            mostrar {
                if (espera !== nova) return@mostrar
                principal.removeCallbacks(fecha)
                voz.calar()
                mostrarTeclado(true)
                painel.mascote.estado = Mascote.Estado.REPOUSO
                painel.esperar(recado, terminei = { responder(nova, Resposta.SIM) }, desisti = { responder(nova, Resposta.NAO) })
                if (falo) voz.falar(recado)
            }
        }
        val limite = SystemClock.uptimeMillis() + segundos * 1000
        var terminou = false
        while (ligado && SystemClock.uptimeMillis() < limite) {
            val resposta = nova.resposta.poll(700, TimeUnit.MILLISECONDS)
            if (resposta != null || pronto()) {
                terminou = resposta != Resposta.NAO
                break
            }
        }
        naTela {
            fecharEspera(nova)
            if (!naMao) mostrarTeclado(false)
        }
        return terminou
    }
}
