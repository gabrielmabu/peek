package piko.nucleo

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.double
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import java.net.URI
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.YearMonth
import kotlin.math.roundToInt

/** Não aconteceu, e o texto diz por quê. Vai para a IA junto com a tela. */
open class NaoDeu(motivo: String) : Exception(motivo)

private class NaoEsta(motivo: String) : NaoDeu(motivo)

class Saida(val texto: String, val erro: Boolean, val imagem: Imagem? = null)

private const val MAX_LINHAS = 140
private const val MAX_LETRAS = 7000
private const val MAX_LISTA = 14_000 // letras de uma lista longa, por vez
private const val SEM_NOTIFICACOES = "a pessoa não me deu acesso às notificações. Peça para ela abrir o Piko e permitir em “Ler e responder notificações”"
private const val MAX_ESCOPO = 3000
private const val MAX_ROLAGENS = 40
private const val TEMPO_DA_LISTA = 40_000L // quem pediu, pela ponte, também espera
private const val MAX_MESES = 24 // cada toque na seta leva quase um segundo
private const val EMPACOU = 6 // tantas ações seguidas sem a tela mudar: insistir só gasta

private val CONFIRMA = Regex("ok|pronto|conclui(?:r|do)|definir|aplicar|selecionar|confirmar|feito|set|done|apply|select")
private val MES_SEGUINTE = Regex("\\b(?:proximo mes|mes seguinte|next month)\\b|android id next$")
private val MES_ANTERIOR = Regex("\\b(?:mes anterior|mes passado|previous month)\\b|android id prev$")

/** Lugares por onde se passa, e não aplicativos que a pessoa usa. */
private val PASSAGEM = Regex("launcher|systemui|intentresolver|^android$|\\.home$|inputmethod")
private val OBTURADOR = Regex(
    "\\b(?:obturador|shutter|disparador|tirar (?:uma )?foto|capturar(?: foto| imagem)?|take (?:a )?(?:photo|picture)|capture)\\b",
)
private val PEDIU_PARA_LEMBRAR = Regex("\\b(?:lembr|anot|guard|memoriz|grav|aprend|errou|errad|da proxima|sempre|o certo)")
internal val NAO_SE_GUARDA = Regex("\\b(?:senha|pin|cvv|token|codigo de seguranca|cpf|cnpj|rg|cartao)\\b.*\\d|\\d{11,}|\\bsenha\\b")
private val CAMPO_SECRETO = Regex("\\b(?:senha|password|pin|cvv|cvc|codigo de seguranca|token|assinatura eletronica)\\b")
private val EMAIL = Regex("[^@\\s,;<>?&]+@[^@\\s,;<>?&]+\\.[^@\\s,;<>?&]+")
private val CONHECIDOS = setOf(
    "whatsapp.com", "instagram.com", "wa.me", "google.com", "google.com.br", "youtube.com", "youtu.be", "wikipedia.org",
    "gov.br", "mercadolivre.com.br", "correios.com.br", "globo.com", "uol.com.br", "facebook.com", "linkedin.com",
)
internal val APELIDOS = mapOf(
    "zap" to "whatsapp", "zapzap" to "whatsapp", "whats" to "whatsapp", "insta" to "instagram", "face" to "facebook",
    "telefone" to "telefone", "calculadora" to "calculadora", "fotos" to "fotos", "ajustes" to "configuracoes",
)

/** O que a pessoa pediu já diz em que aplicativo é. O par é: palavra no pedido, nome ou pacote do aplicativo. */
private val COMBINAM = listOf(
    "mensage\\w+|msg|zap\\w*|whats\\w*|responde\\w*|(?:mand|envi)(?:a|e|ar) (?!(?:um |o )?(?:pix|dinheiro))\\w+|" +
        "(?:avis|fal|diz|escrev)\\w* (?:pra|pro|para|com|a|o|pros|pras) \\w+" to "whatsapp|messaging|mms|telegram|mensageiro|mensagens",
    "fotos?|selfie|camera|video|filma\\w*|imagens?|imagem|galeria|prints?" to "camera|\\bcam\\b|gallery|galeria|photos|fotos|photopicker|providers\\.media",
    "lig(?:a|ar|ue|acao)|telefon\\w*|chamada" to "dialer|phone|telefone|incallui|contacts|contatos",
    "arquivos?|pdf|documentos?|downloads?|pastas?|apag\\w*|exclu\\w*" to "files|documentsui|filemanager|arquivos|galeria|gallery|photos|fotos",
    "alarmes?|despert\\w*|timer|cronometro|acord\\w*" to "clock|relogio",
    "agend\\w*|compromissos?|eventos?|reuni\\w*" to "calendar|agenda",
    "e ?mails?" to "\\.gm$|outlook|mail",
    "wi ?fi|bluetooth|configura\\w*|ajust\\w*|brilho|bateria|modo \\w+|dados moveis|internet" to "settings|configuracoes",
    "sites?|pesquis\\w*|internet|google|navegador|pagina" to "chrome|firefox|browser|opera|brave|emmx",
    "mapas?|rota|caminho|chegar|endereco" to "maps|waze",
    "musicas?|toca\\w*|playlist" to "music|spotify|deezer",
).map { (pedido, app) -> Regex("\\b(?:$pedido)\\b") to Regex(app) }
private val FALA_DE_BANCO = Regex("\\b(?:pix|banco|transfer\\w*|pag(?:a|ar|ue|amento)|saldo|extrato|boletos?|faturas?|cartao|deposit\\w*)\\b")

private const val DIRETO_PARA = 3 // pessoas
private const val DIRETO_VALE = 600_000L
private const val BOTOES_SEGUIDOS = 10 // toques sem perguntar, nesse mesmo tempo
private const val MAX_FEITO_NA_ROTINA = 30
private const val ROTINA_VALE = 600_000L // tanto tempo sem agir, e a rotina de antes não é mais assunto
private const val CONTINUA = "a mensagem continua escrita no campo: ela não foi enviada. Veja se há outro botão de enviar, ou peça para a pessoa tocar nele, com esperar_pessoa"

/** Número no formato do WhatsApp. Sem código de país, assume o Brasil. */
fun telefone(bruto: String): String {
    var n = bruto.filter { it.isDigit() }.trimStart('0')
    if (n.length in 10..11) n = "55$n"
    if (n.length !in 11..15) throw NaoDeu("“$bruto” não parece um telefone com DDD")
    return n
}

/** O mesmo número do jeito que um campo do banco espera: DDD e número. */
private fun semPais(numero: String) = if (numero.startsWith("55") && numero.length in 12..13) numero.drop(2) else numero

class Ferramentas(
    private val celular: Aparelho, private val pessoa: Pessoa, private val memoria: Memoria,
    private val relogio: () -> Long = { System.nanoTime() / 1_000_000 },
    private val agora: () -> LocalDateTime = LocalDateTime::now,
) {
    var pedido = ""
        private set
    private var ouvi = true // o pedido passou por mim, e dá para comparar com a tela

    /** O que rodou de verdade neste pedido. É por aqui que se sabe se a IA está dizendo a verdade. */
    var agiu = false
        private set
    var concluiu = false
        private set

    /** Uma tela mostrou que o pagamento deste pedido aconteceu. */
    var comprovado = false
        private set

    /** Nada do que se tenta muda esta tela. */
    val empacou get() = paradas >= EMPACOU

    /** Quem acompanha cada ação, para o registro. */
    var aoFazer: (nome: String, dados: JsonObject, saida: Saida, ms: Long) -> Unit = { _, _, _, _ -> }

    /** A pessoa está ensinando algo, passo a passo. Parada por muito tempo, a aula acaba, com o que já foi guardado. */
    var ensino: Ensino? = null
        private set
        get() = field?.takeIf { !it.velho }

    /** A lista de passos mudou, ou a aula começou ou acabou. */
    var aoEnsinar: () -> Unit = {}

    private val leitor = Leitor()
    private val licencas = mutableSetOf<String>()
    private val contatos = linkedMapOf<String, Contato>()
    private val arquivos = linkedMapOf<String, Arquivo>()
    private val lidos = mutableMapOf<String, MutableSet<String>>() // aplicativo -> textos que a IA viu ali
    private var autorizada: Pair<String, Operacao>? = null // em que aplicativo, e o quê
    private val notificacoes = linkedMapOf<String, Notificacao>()
    private var agendada: Agendado? = null // a mensagem que a pessoa aprovou antes, enquanto eu a mando
    private var pagando: Set<Long>? = null // os valores que a pessoa autorizou, ou vazio se ela mesma está terminando
    private val repetidas = mutableMapOf<String, Int>() // ação e tela -> quantas vezes neste pedido
    private var paradas = 0 // ações seguidas em que a tela não mudou
    private var mostrada = "" // a última tela que a IA recebeu
    private var linhas = emptyList<String>() // e o que ela dizia
    private var ultima: Tela? = null
    private var imagem: Pair<Imagem, String>? = null // e a tela que ela mostrava
    private var campoEscrito = ""
    private var antesDasFotos: Tela? = null // quem abriu a janela de escolher fotos
    private val foiDireto = mutableMapOf<String, Long>() // para quem mandei sem perguntar, e quando
    private val jaToquei = mutableMapOf<String, Long>() // o botão e o que havia no formulário, e quando

    /** A rotina de agora. O Claude faz uma pausa e volta em outro pedido, e ainda é ela. */
    private var seguindo: Seguindo? = null
        get() = field?.takeIf { relogio() - it.ultima < ROTINA_VALE }

    /** A rotina que ficou pelo meio no pedido de antes. */
    var pendente: Seguindo? = null
        private set

    /** O nome da rotina que está sendo feita, ou vazio. */
    val naRotina get() = seguindo?.rotina?.nome.orEmpty()
    private var lembrete = ""

    /** A IA disse que terminou: o que vier agora é outro assunto. */
    fun terminou() {
        seguindo = null
        pendente = null
    }

    fun novoPedido(texto: String, ouvi: Boolean = true) {
        pendente = seguindo?.takeIf { it.feito.isNotEmpty() }
        pedido = texto
        this.ouvi = ouvi
        agiu = false
        concluiu = false
        comprovado = false
        pagando = null
        paradas = 0
        repetidas.clear()
        licencas.clear()
        autorizada = null
        imagem = null
        antesDasFotos = null
        celular.pessoaTocou() // o que ela fez antes de pedir não é interrupção
    }

    /** A pessoa falou no meio do trabalho. Vale como parte do pedido. */
    fun ouvir(texto: String) {
        if (texto.isNotBlank()) pedido = "$pedido\n$texto"
    }

    /** A conversa recomeçou: a IA não lembra do que viu, então nada disso pode ir parar em outro lugar. */
    fun esquecer() {
        leitor.esquecer()
        contatos.clear()
        arquivos.clear()
        notificacoes.clear()
        lidos.clear()
        esquecerTela()
    }

    fun bancos(): List<String> = celular.aplicativos().filter { Regras.banco(it.nome, it.pacote) }
        .map { if (Regras.saio(it, memoria.desligo)) "${it.nome} (só abre com você desligado: use sair_de_cena)" else it.nome }

    /** A pessoa só quer este banco aberto, e não precisa de mim lá dentro: saio, como quando ela abre pelo ícone. */
    fun darLugar(nome: String): Boolean {
        val app = try {
            escolherApp(nome)
        } catch (_: NaoDeu) {
            return false
        }
        if (!Regras.saio(app, memoria.desligo)) return false
        celular.sairDeCena(app, "")
        return true
    }

    /** A tela de agora, para ir junto do pedido. Uma conversa nova precisa dela `inteira`, mesmo que não tenha mudado. */
    fun situacao(inteira: Boolean = false): JsonObject {
        if (inteira) esquecerTela()
        return descrever(ler())
    }

    /** Quem vai receber a próxima tela pode não ter visto a última. */
    fun esquecerTela() {
        mostrada = ""
        linhas = emptyList()
    }

    /** O que estava na frente na última vez que olhei era a conversa com o Claude. */
    val noClaude get() = ultima?.let(Regras::claude) == true

    /** O que a IA viu por último, para o registro. O que há num banco ou num pedido de senha fica de fora. */
    fun vista(): List<String> {
        val tela = ultima ?: return emptyList()
        val segredo = tela.foto.bloqueado || Regras.cofre(tela.app, tela.pacote) || Regras.financeiro(tela) || Regras.pedeSenha(tela)
        return if (segredo) listOf("${tela.app}, que eu não anoto") else listOf(tela.app) + linhas
    }

    fun usar(nome: String, dados: JsonObject, ultima: Boolean = true): Saida {
        val inicio = System.nanoTime()
        val saida = tentar(nome, dados, ultima)
        anotarNaAula(nome, dados, saida)
        seguindo?.let {
            it.ultima = relogio()
            val fez = ((lerJson(saida.texto))?.get("feito") as? JsonPrimitive)?.content.orEmpty()
            if (!saida.erro && fez.isNotEmpty() && nome !in SO_OLHAM && nome !in setOf("rolar", "tecla") && it.feito.size < MAX_FEITO_NA_ROTINA) it.feito += cortar(esconderCodigos(discreto(fez)), 120)
        }
        aoFazer(nome, dados, saida, (System.nanoTime() - inicio) / 1_000_000)
        return saida
    }

    /** Na aula, cada passo leva o rastro do que foi feito. O que só olha não conta, e o que foi digitado não fica. */
    private fun anotarNaAula(nome: String, dados: JsonObject, saida: Saida) {
        val aula = ensino ?: return
        if (nome in SO_OLHAM && nome != "esperar_pessoa" || nome in DA_AULA) return
        if (saida.erro) return aula.naoDeu()
        val enter = if ((dados["enter"] as? JsonPrimitive)?.content == "true") " e apertei Enter" else ""
        val feito = when (nome) {
            "rolar", "tecla" -> ""
            "escrever" -> "preenchi “${cortar(campoEscrito, 60)}”$enter"
            "esperar_pessoa" -> "esperei você fazer a sua parte"
            "sair_de_cena" -> "abri o banco e me desliguei"
            else -> ((Json.parseToJsonElement(saida.texto) as? JsonObject)?.get("feito") as? JsonPrimitive)?.content.orEmpty()
        }
        aula.fez(cortar(esconderCodigos(discreto(feito)), 120), pedido)
        aoEnsinar()
    }

    fun ensinar(nome: String): String {
        val limpo = cortar(numaLinha(nome).trim('“', '”', '"', '.'), 60)
        if (normalizar(limpo).isEmpty()) throw NaoDeu("diga o nome da rotina")
        if (NAO_SE_GUARDA.containsMatchIn(normalizar(limpo))) throw NaoDeu("o nome da rotina não pode ter senha, documento nem cartão")
        ensino?.acabar()
        ensino = Ensino(limpo, memoria, relogio)
        aoEnsinar()
        return "comecei a aula de “$limpo”"
    }

    /** Acaba a aula e devolve o que dizer à pessoa. */
    fun pararDeEnsinar(guardando: Boolean): String {
        val aula = ensino ?: return ""
        val fala = if (guardando) fimDaAula(aula.acabar()) else "Certo, não guardei “${aula.nome}”.".also { aula.desistir() }
        ensino = null
        aoEnsinar()
        return fala
    }

    // --- agendar ---

    private fun agendar(quando: String, contato: String, mensagem: String, rotina: String, aviso: String): String {
        val hora = lerQuando(quando, agora())
        if (listOf(mensagem, rotina, aviso).count { it.isNotEmpty() } != 1) throw NaoDeu("preencha só um: mensagem, rotina ou aviso")
        if (memoria.agendados.size >= MAX_AGENDADOS) throw NaoDeu("já há $MAX_AGENDADOS coisas agendadas. Peça para a pessoa cancelar alguma")
        val id = (memoria.agendados.maxOfOrNull { it.id } ?: 0) + 1
        val falado = quandoFalado(hora, agora())
        val espera = "Se o celular estiver bloqueado" to "eu aviso, e faço quando você desbloquear"
        val (novo, cartao) = when {
            mensagem.isNotEmpty() -> {
                val numero = numero(contato)
                val quem = contatos[contato.trim('{', '}')]
                val para = quem?.let { numaLinha(it.nome) } ?: numero
                val fim = if (quem == null) "" else " (final ${numero.takeLast(4)})"
                Agendado(id, hora, Agendado.Tipo.MENSAGEM, mensagem, para, numero) to Cartao(
                    "Enviar esta mensagem $falado?", listOf("Para" to para + fim, "Mensagem" to mensagem, "Quando" to falado, "Por onde" to "WhatsApp", espera), sim = "Agendar",
                )
            }
            rotina.isNotEmpty() -> {
                val achada = acharRotina(rotina, memoria.rotinas) ?: throw NaoDeu("a pessoa não ensinou “$rotina”. Só dá para agendar mensagem, aviso ou o que ela ensinou")
                if (naoSeAgenda(achada)) throw NaoDeu("“${achada.nome}” mexe com dinheiro ou apaga algo, e isso não se agenda: precisa do dedo dela na hora. Ofereça agendar um aviso")
                Agendado(id, hora, Agendado.Tipo.ROTINA, achada.nome) to
                    Cartao("Agendar “${achada.nome}”?", listOf("Quando" to falado, espera, "Na hora" to "o que for enviar pergunta de novo"), sim = "Agendar")
            }
            else -> Agendado(id, hora, Agendado.Tipo.AVISO, cortar(numaLinha(aviso), 200)) to
                Cartao("Agendar este aviso?", listOf("Aviso" to cortar(numaLinha(aviso), 200), "Quando" to falado), sim = "Agendar")
        }
        if (pessoa.autorizar(cartao) == Resposta.NAO) throw NaoDeu("a pessoa não quis agendar. Pergunte o que mudar")
        celular.pessoaTocou()
        memoria.agendados += novo
        agiu = true
        concluiu = true
        val pode = if (celular.marcarAgenda()) "" else ". Este celular pode atrasar uns minutos"
        val bloqueado = if (novo.tipo == Agendado.Tipo.AVISO) "" else ". Diga a ela que, com o celular bloqueado, eu aviso e só faço quando ela desbloquear"
        return "agendei para $falado$pode$bloqueado"
    }

    private fun JsonObjectBuilder.verAgendados(cancelar: String) {
        val gatilho = memoria.gatilhos.firstOrNull { "g${it.id}" == cancelar }
        if (gatilho != null) {
            memoria.gatilhos = memoria.gatilhos.filter { it.id != gatilho.id }
            celular.marcarLugares()
            agiu = true
            put("feito", "cancelei: ${gatilho.resumo()}")
        } else if (cancelar.isNotEmpty()) {
            val qual = memoria.agendados.firstOrNull { "${it.id}" == cancelar } ?: throw NaoDeu("não há nada agendado com o número $cancelar")
            memoria.agendados = memoria.agendados.filter { it.id != qual.id }
            celular.marcarAgenda()
            agiu = true
            put("feito", "cancelei: ${qual.resumo()}")
        }
        putJsonArray("agendados") { memoria.agendados.sortedBy { it.quando }.forEach { add("${it.id}. ${quandoFalado(it.quando, agora())}. ${it.resumo()}") } }
        if (memoria.gatilhos.isNotEmpty()) putJsonArray("comecam_sozinhos") { memoria.gatilhos.forEach { add("g${it.id}. ${it.resumo()}") } }
    }

    // --- o atendente ---

    private fun JsonObjectBuilder.verAtendente() {
        put("atendente", Json.parseToJsonElement(escreverEscopo(memoria.escopo)))
        putJsonArray("rotinas") { memoria.rotinas.filterNot(::naoSeAgenda).forEach { add(it.nome) } }
        val recado = memoria.recado
        if (recado.vale(agora())) put("recado", "“${recado.texto}”, ${quandoFalado(recado.ate!!, agora()).let { "até $it" }}. Já foi para ${recado.quantos}")
    }

    /** Só liga com o toque dela num cartão que mostra o texto inteiro. Desligar não pede nada: sem recado, nada vai. */
    private fun deixarRecado(d: Dados): String {
        val texto = numaLinha(d.texto("mensagem"))
        if (texto.isEmpty()) {
            if (!memoria.recado.vale(agora())) throw NaoDeu("não há recado ligado")
            memoria.recado = Recado()
            agiu = true
            concluiu = true
            return "o recado está desligado"
        }
        if (celular.notificacoes() == null) throw NaoDeu(SEM_NOTIFICACOES)
        erroDoRecado(texto)?.let { throw NaoDeu(it) }
        val apps = d.lista("aplicativos").map(::escolherApp)
        apps.firstOrNull { !Regras.conversa(it.pacote) }?.let { throw NaoDeu("${it.nome} não é de conversa") }
        if (apps.isEmpty()) throw NaoDeu("diga em quais aplicativos")
        val menos = d.lista("menos").map(::numaLinha).filter { it.isNotEmpty() }.distinct().take(100)
        val novo = Recado(texto, apps.map { it.pacote }.toSet(), lerAte(d.texto("ate"), agora()), menos)
        if (pessoa.autorizar(cartaoDoRecado(novo, apps.map { it.nome }, agora(), memoria.escopo.pronto)) == Resposta.NAO) throw NaoDeu("a pessoa não quis. Pergunte o que mudar")
        celular.pessoaTocou()
        if (!novo.vale(agora())) throw NaoDeu("a hora de acabar já passou")
        memoria.recado = novo.copy(desde = System.currentTimeMillis())
        agiu = true
        concluiu = true
        return "o recado está ligado, e se desliga sozinho ${quandoFalado(novo.ate!!, agora())}. Ela pode apagar a tela. Se quiser desligar antes, é em Atendente, na tela do Piko"
    }

    private fun prepararAtendente(d: Dados): String {
        if (celular.notificacoes() == null) throw NaoDeu(SEM_NOTIFICACOES)
        val texto = d.texto("texto").ifEmpty { throw NaoDeu("diga o que ele pode responder") }
        if (texto.length > MAX_ESCOPO) throw NaoDeu("o texto passou de $MAX_ESCOPO letras. Encurte")
        if (NAO_SE_GUARDA.containsMatchIn(normalizar(texto))) throw NaoDeu("não guardo senha nem documento, e o cliente não pode saber disso")
        val apps = d.lista("aplicativos").map(::escolherApp)
        apps.firstOrNull { !Regras.conversa(it.pacote) }?.let { throw NaoDeu("${it.nome} não é de conversa") }
        fun nomes(campo: String) = d.lista(campo).map(::numaLinha).filter { it.isNotEmpty() }.distinct().take(100)
        fun hora(campo: String) = d.numero(campo).toInt().takeIf { it in 0..23 } ?: throw NaoDeu("$campo é uma hora cheia, de 0 a 23")
        val palavra = numaLinha(d.texto("palavra"))
        if (palavra.isNotEmpty() && normalizar(palavra).length < 3) throw NaoDeu("a palavra é curta demais, e pegaria quem ela não quer")
        val novo = Escopo(true, texto, apps.map { it.pacote }.toSet(), d.sim("sozinho"), nomes("contatos"), hora("de"), hora("ate"), palavra, pedidoDoCliente(d), nomes("nunca"))
        if (apps.isEmpty()) throw NaoDeu("diga em quais aplicativos")
        if (!novo.escolheu) throw NaoDeu("diga quem atender: uma palavra do nome ou uma lista. Os contatos pessoais dela não podem entrar sem ela saber. Se ela só quer avisar a todos que está ocupada, use deixar_recado")
        if (pessoa.autorizar(cartaoDoEscopo(novo, apps.map { it.nome })) == Resposta.NAO) throw NaoDeu("a pessoa não quis. Pergunte o que mudar. O atendente ficou como estava")
        celular.pessoaTocou()
        memoria.escopo = novo
        agiu = true
        concluiu = true
        return "o atendente está ligado, do jeito que ela leu no cartão. Ela muda ou desliga em Atendente, na tela do Piko"
    }

    private fun pedidoDoCliente(d: Dados): PedidoDoCliente {
        val assunto = numaLinha(d.texto("assunto"))
        val nome = d.texto("rotina")
        if (assunto.isEmpty() && nome.isEmpty()) return PedidoDoCliente()
        if (assunto.isEmpty() || nome.isEmpty()) throw NaoDeu("assunto e rotina vão juntos")
        val rotina = acharRotina(nome, memoria.rotinas) ?: throw NaoDeu("a pessoa não ensinou “$nome” no celular. As que há estão em ver_atendente")
        if (naoSeAgenda(rotina)) throw NaoDeu("“${rotina.nome}” mexe com dinheiro ou apaga algo, e isso não começa sozinho")
        val maximo = d.numero("maximo").toInt().takeIf { it in 1..999 } ?: throw NaoDeu("pergunte a ela a maior quantidade que pode ir sem perguntar")
        val confirmacao = numaLinha(d.texto("confirmacao"))
        if (confirmacao.length > MAX_RESPOSTA) throw NaoDeu("a confirmação passou de $MAX_RESPOSTA letras. Encurte")
        return PedidoDoCliente(assunto, rotina.nome, maximo, confirmacao)
    }

    // --- o que começa sozinho ---

    private fun quandoAcontecer(evento: String, nomeDoApp: String, de: String, lugar: String, rotina: String, aviso: String): String {
        if (rotina.isEmpty() == aviso.isEmpty()) throw NaoDeu("preencha só um: rotina ou aviso")
        if (memoria.gatilhos.size >= MAX_GATILHOS) throw NaoDeu("já há $MAX_GATILHOS destes. Peça para a pessoa cancelar algum")
        val faz = if (rotina.isEmpty()) cortar(numaLinha(aviso), 200) else {
            val achada = acharRotina(rotina, memoria.rotinas) ?: throw NaoDeu("a pessoa não ensinou “$rotina”. Só dá para começar sozinho um aviso ou o que ela ensinou")
            if (naoSeAgenda(achada)) throw NaoDeu("“${achada.nome}” mexe com dinheiro ou apaga algo, e isso não começa sozinho. Ofereça um aviso")
            achada.nome
        }
        val id = (memoria.gatilhos.maxOfOrNull { it.id } ?: 0) + 1
        val novo = if (evento == "notificacao") {
            if (celular.notificacoes() == null) throw NaoDeu(SEM_NOTIFICACOES)
            if (nomeDoApp.isEmpty()) throw NaoDeu("diga de qual aplicativo é a notificação")
            Gatilho(id, Gatilho.Quando.NOTIFICACAO, faz, rotina.isEmpty(), escolherApp(nomeDoApp), numaLinha(de))
        } else {
            val nome = numaLinha(lugar).ifEmpty { throw NaoDeu("pergunte à pessoa que nome dar a este lugar") }
            val conhecido = memoria.gatilhos.firstOrNull { it.nome.isNotEmpty() && normalizar(it.nome) == normalizar(nome) }
            val quando = if (evento == "chegar") Gatilho.Quando.CHEGAR else Gatilho.Quando.SAIR
            Gatilho(id, quando, faz, rotina.isEmpty(), nome = conhecido?.nome ?: nome, lugar = conhecido?.lugar ?: celular.ondeEstou())
        }
        val detalhes = mutableListOf("Começa" to novo.condicao(), (if (novo.avisa) "Aviso" else "Rotina") to faz)
        if (evento != "notificacao" && memoria.gatilhos.none { it.nome == novo.nome }) detalhes += "Este lugar" to "onde você está agora. Fica só neste celular"
        if (!novo.avisa) detalhes += "Na hora" to "o que for enviar pergunta de novo, e com o celular bloqueado eu espero você"
        if (pessoa.autorizar(Cartao("Deixar isto começar sozinho?", detalhes, sim = "Deixar")) == Resposta.NAO) throw NaoDeu("a pessoa não quis. Pergunte o que mudar")
        celular.pessoaTocou()
        memoria.gatilhos += novo
        celular.marcarLugares()
        agiu = true
        concluiu = true
        return "combinado. ${novo.condicao()}, eu começo sozinho. Ela cancela em Agendados, na tela do Piko"
    }

    // --- notificações ---

    private fun JsonObjectBuilder.verNotificacoes() {
        val todas = celular.notificacoes() ?: throw NaoDeu(SEM_NOTIFICACOES)
        val servem = todas.filter { it.app.pacote != celular.meuPacote && podeLer(it) }.take(25)
        // O número continua valendo para quem já o viu, mesmo que a notificação saia da lista.
        val vistas = servem.map { n -> (notificacoes.entries.firstOrNull { it.value.origem == n.origem }?.key ?: "n${notificacoes.size + 1}").also { notificacoes[it] = n } to n }
        putJsonArray("conteudo_da_tela") {
            for ((codigo, n) in vistas) {
                val textos = n.textos.joinToString(" / ") { cortar(numaLinha(it), 300) }
                add(esconderTelefones("$codigo ${n.app.nome}, ${cortar(numaLinha(n.de), 80)}: $textos${if (n.responde) " (dá para responder)" else ""}"))
            }
        }
        val fora = todas.count { it.app.pacote != celular.meuPacote && !podeLer(it) }
        if (fora > 0) put("aviso", "há mais $fora de banco, de senha ou com código, que eu não leio")
        else if (servem.isEmpty()) put("aviso", "não há notificação nenhuma")
    }

    /** Vale a regra da conversa: o mesmo cartão, o mesmo “enviar sempre”, o mesmo limite. */
    private fun responder(codigo: String, mensagem: String): String {
        val vista = notificacoes[codigo] ?: throw NaoDeu("não conheço $codigo. Use ver_notificacoes antes")
        if (mensagem.isEmpty()) throw NaoDeu("diga o que responder")
        fun aindaLa() = (celular.notificacoes() ?: throw NaoDeu(SEM_NOTIFICACOES)).firstOrNull { it.origem == vista.origem && it.de == vista.de }
        val n = aindaLa()?.takeIf { it.responde } ?: throw NaoDeu("essa notificação não aceita mais resposta. Abra a conversa no ${vista.app.nome}")
        if (!podeLer(n) || !Regras.conversa(n.app.pacote)) throw NaoDeu("por esta notificação eu não respondo. Abra o ${n.app.nome}")
        val tela = Leitor().ler(comoConversa(n, mensagem))
        val juizo = julgar(tela, tela.itens.single { it.tipo == Tipo.BOTAO && it.nome == "Enviar" }, Gesto.TOCAR, "")
        val cartao = juizo.cartao
        if (cartao == null || juizo.mensagem != mensagem) throw NaoDeu(juizo.motivo.ifEmpty { "por esta notificação eu não consigo responder. Abra a conversa" })
        decidir(tela, juizo, cartao.com("Aplicativo" to n.app.nome))
        celular.pessoaTocou()
        if (!celular.responder(aindaLa() ?: throw NaoDeu("a notificação saiu enquanto a pessoa decidia, e a resposta não foi. Abra a conversa"), mensagem)) {
            throw NaoDeu("o ${n.app.nome} não aceitou a resposta. Abra a conversa")
        }
        anotarConclusao(juizo)
        return "respondi para ${cortar(numaLinha(n.de), 80)} pela notificação"
    }

    /**
     * Chegou a hora de uma mensagem. Não passa por IA: abre a conversa pelo número, confere quem é e o que está escrito, e só então envia.
     * O que não for igual ao que a pessoa aprovou não vai. Devolve o que dizer a ela.
     */
    fun mandarAgendada(a: Agendado): String {
        novoPedido(a.texto)
        val aprovado = listOf("Para" to a.para, "Mensagem" to a.texto)
        try {
            if (!pessoa.avisar(Cartao("Agendada", aprovado), 5)) return "Não mandei a mensagem agendada para ${a.para}, como você quis."
            celular.pessoaTocou()
            agendada = a
            conversa(a.numero, a.texto)
            val tela = ler()
            val mesma = !tela.topoIncerto && (normalizar(tela.topo) == normalizar(a.para) || tela.topo.filter { it.isDigit() }.let { it.length >= 8 && a.numero.endsWith(it.takeLast(8)) })
            if (!mesma) throw NaoDeu("a conversa que abriu não é a de ${a.para}")
            val botao = tela.itens.singleOrNull { it.tipo == Tipo.BOTAO && it.no.ligado && numaLinha(julgar(tela, it, Gesto.TOCAR, "").mensagem) == numaLinha(a.texto) }
                ?: throw NaoDeu("ela não ficou pronta para enviar no WhatsApp")
            tocar(botao.id, segurar = false)
            return "Mandei a mensagem agendada para ${a.para}."
        } catch (erro: NaoDeu) {
            return "Não mandei a mensagem agendada para ${a.para}: ${erro.message}."
        } finally {
            agendada = null
        }
    }

    /** O sim dado ao agendar vale para esta mensagem, desta vez, e só numa conversa comum: para um banco, não. */
    private fun jaAprovada(juizo: Juizo): Boolean {
        val a = agendada ?: return false
        if (juizo.peso != Peso.VOZ || numaLinha(juizo.mensagem) != numaLinha(a.texto)) throw NaoDeu("o que está na tela não é o que a pessoa aprovou")
        agendada = null
        if (celular.pessoaTocou()) throw NaoDeu("você mexeu na tela antes de ela ir")
        return true
    }

    // --- ensinar ---

    private fun lerJson(texto: String) = try {
        Json.parseToJsonElement(texto) as? JsonObject
    } catch (_: IllegalArgumentException) {
        null
    }

    private fun JsonObjectBuilder.verRotina(nome: String) {
        val rotina = acharRotina(nome, memoria.rotinas)
            ?: throw NaoDeu("a pessoa não ensinou “$nome”" + if (memoria.rotinas.isEmpty()) "" else ". Ela ensinou: ${memoria.rotinas.joinToString(", ") { it.nome }}. Se for a mesma tarefa com outro nome, chame com esse, sem perguntar")
        if (rotina.passos.isNotEmpty()) seguindo = Seguindo(rotina, relogio())
        put("rotina", rotina.nome)
        putJsonArray("passos_dela") { rotina.passos.forEachIndexed { n, passo -> add("${n + 1}. ${passo.dito}") } }
        // O rastro traz nomes que estavam na tela daquela vez: é dado, como o resto dela.
        putJsonArray("conteudo_da_tela") { rotina.passos.forEachIndexed { n, passo -> if (passo.feito.isNotEmpty()) add("${n + 1}: ${passo.feito.joinToString("; ")}") } }
        put("aviso", "siga os passos na tela, na ordem e até o último, com o que ela mudou agora. Não troque nenhum por outro conector, como uma planilha. A tela pode estar diferente daquela vez. Se for preciso perguntar algo antes de enviar ou aprovar, quem pergunta é o celular: não pergunte nem pare, só faça")
    }

    private fun tentar(nome: String, dados: JsonObject, ultima: Boolean): Saida {
        val ferramenta = FERRAMENTAS[nome] ?: return Saida("essa ferramenta não existe", true)
        ferramenta.problema(dados)?.let { return Saida(it, true) }
        var foto: Imagem? = null
        lembrete = ""
        return try {
            if (celular.pessoaTocou() && nome !in SO_OLHAM) {
                throw NaoDeu("a pessoa tocou na tela agora. Veja como ficou antes de continuar")
            }
            val resposta = buildJsonObject {
                foto = fazer(nome, Dados(dados))
                if (lembrete.isNotEmpty()) put("rotina", lembrete)
                // No meio de uma sequência, a tela só gastaria leitura: a da última ação é que vale.
                if (nome !in SEM_TELA && ultima) {
                    celular.esperarQuieta()
                    put("tela", descrever(ler()))
                }
            }
            Saida(resposta.toString(), false, foto)
        } catch (erro: NaoDeu) {
            val resposta = buildJsonObject {
                put("erro", erro.message)
                put("tela", descrever(ler()))
            }
            Saida(resposta.toString(), true)
        }
    }

    private class Dados(private val dados: JsonObject) {
        fun texto(campo: String) = (dados.getValue(campo) as JsonPrimitive).content.trim()
        fun numero(campo: String) = (dados.getValue(campo) as JsonPrimitive).double
        fun sim(campo: String) = (dados.getValue(campo) as JsonPrimitive).boolean
        fun lista(campo: String) = (dados.getValue(campo) as JsonArray).map { (it as JsonPrimitive).content.trim() }
    }

    private fun JsonObjectBuilder.fazer(nome: String, d: Dados): Imagem? {
        when (nome) {
            "ver_tela" -> Unit
            "tocar" -> put("feito", tocar(d.texto("alvo"), d.sim("segurar")))
            "escrever" -> put("feito", escrever(d.texto("alvo"), d.texto("texto"), d.sim("enter")))
            "rolar" -> put("feito", rolar(Direcao.valueOf(d.texto("direcao").uppercase()), d.texto("alvo")))
            "ler_lista" -> lerLista(Direcao.valueOf(d.texto("direcao").uppercase()), d.texto("ate"))
            "tecla" -> put("feito", tecla(Tecla.valueOf(d.texto("qual").uppercase())))
            "abrir_app" -> put("feito", abrirApp(d.texto("nome")))
            "abrir_site" -> put("feito", abrirSite(d.texto("endereco")))
            "procurar_contato" -> procurarContato(d.texto("nome"))
            "whatsapp" -> put("feito", conversa(numero(d.texto("contato")), d.texto("mensagem")))
            "ligar" -> put("feito", abrir(Destino.Telefone(numero(d.texto("contato"))), "o telefone, sem chamar"))
            "email" -> put("feito", email(d.texto("para"), d.texto("assunto"), d.texto("corpo")))
            "compromisso" -> put("feito", compromisso(d.texto("titulo"), d.texto("inicio"), d.texto("fim"), d.texto("local")))
            "alarme" -> put("feito", alarme(d.texto("hora"), d.numero("minutos"), d.texto("nome")))
            "tirar_foto" -> put("feito", tirarFoto(d.texto("camera") == "frente", d.numero("segundos").coerceIn(0.0, 10.0)))
            "procurar_arquivos" -> procurarArquivos(d.texto("nome"), d.texto("tipo"))
            "abrir_arquivo" -> put("feito", abrir(Destino.Ver(arquivo(d.texto("arquivo"))), "o arquivo"))
            "escolher_fotos" -> put("feito", escolherFotos(d.numero("quantas").toInt(), d.lista("quais")))
            "compartilhar_arquivos" -> put("feito", compartilhar(d.lista("arquivos"), d.texto("contato"), d.texto("app")))
            "apagar_arquivos" -> put("feito", apagar(d.lista("arquivos").map(::arquivo)))
            "ajustar" -> {
                if (!celular.ajustar(d.texto("o_que"))) throw NaoDeu("o celular não deixou")
                agiu = true
                put("feito", d.texto("o_que").replace('_', ' '))
            }
            "olhar" -> return olhar()
            "tocar_em" -> put("feito", tocarEm(d.numero("x"), d.numero("y"), d.texto("descricao")))
            "esperar" -> celular.dormir((d.numero("segundos").coerceIn(1.0, 15.0) * 1000).toLong())
            "esperar_pessoa" -> put("feito", esperarPessoa(d.texto("recado")))
            "lembrar" -> put("feito", lembrar(d.texto("nota")))
            "ensinar_rotina" -> put("feito", ensinar(d.texto("nome")))
            "ver_rotina" -> verRotina(d.texto("nome"))
            "agendar" -> put("feito", agendar(d.texto("quando"), d.texto("contato"), d.texto("mensagem"), d.texto("rotina"), d.texto("aviso")))
            "agendados" -> verAgendados(d.texto("cancelar"))
            "quando_acontecer" -> put("feito", quandoAcontecer(d.texto("evento"), d.texto("app"), d.texto("de"), d.texto("lugar"), d.texto("rotina"), d.texto("aviso")))
            "ver_notificacoes" -> verNotificacoes()
            "responder_notificacao" -> put("feito", responder(d.texto("notificacao"), d.texto("mensagem")))
            "ver_atendente" -> verAtendente()
            "preparar_atendente" -> put("feito", prepararAtendente(d))
            "deixar_recado" -> put("feito", deixarRecado(d))
            "sair_de_cena" -> put("feito", sairDeCena(d.texto("app"), d.texto("copiar"), d.texto("valor")))
        }
        return null
    }

    // --- a tela ---

    private fun ler(): Tela {
        val tela = leitor.ler(celular.olhar())
        pagando?.let { if (Regras.comprova(tela, it)) comprovado = true }
        if (memoria.desligo[tela.pacote] != true && Regras.recusa(tela)) memoria.desligo += tela.pacote to true
        return tela
    }

    private fun descrever(tela: Tela): JsonObject = buildJsonObject {
        ultima = tela
        if (tela.foto.bloqueado) {
            put("aviso", "o celular está bloqueado. Peça para a pessoa desbloquear")
            return@buildJsonObject
        }
        put("aplicativo", tela.app)
        if (Regras.cofre(tela.app, tela.pacote)) {
            put("aviso", "é um guardador de senhas ou códigos: não leio nem mexo")
            return@buildJsonObject
        }
        if (Regras.claude(tela)) {
            put("aviso", "é a conversa da pessoa com o Claude, e nela eu não mexo. Abra o aplicativo de que o pedido precisa")
            return@buildJsonObject
        }
        if (tela.forma == mostrada) {
            paradas++
            put("aviso", "a tela está igual à última que você recebeu" + if (paradas < 3) "" else ". Já são $paradas vezes: mude de caminho ou pergunte à pessoa")
            return@buildJsonObject
        }
        paradas = 0
        if (tela.itens.none(::ehFoto) && !ENTRE_OS_DOIS.containsMatchIn(tela.pacote)) antesDasFotos = tela
        anotar(tela)
        // O nome de um campo já vem junto dele. Escrito duas vezes, só gastaria leitura.
        val itens = tela.itens.filter { it.campo == null || it.campo?.nome != it.nome }
        var letras = 0
        val agora = itens.map { esconderTelefones(it.escrito()) }.takeWhile { letras += it.length; letras < MAX_LETRAS }.take(MAX_LINHAS)
        val novas = agora - linhas.toSet()
        val sairam = linhas - agora.toSet()
        // Preencher um campo muda uma linha. Mandar as outras de novo a cada passo é quase todo o gasto de um pedido.
        val poucas = tela.pacote == mostrada.substringBefore('\n') && linhas.size >= 12 && novas.size + sairam.size <= agora.size * 0.4
        mostrada = tela.forma
        linhas = agora
        putJsonArray("conteudo_da_tela") { (if (poucas) novas else agora).forEach { add(it) } }
        if (poucas && sairam.isNotEmpty()) putJsonArray("saiu_da_tela") { sairam.forEach { add(cortar(it, 60)) } }
        val avisos = mutableListOf<String>()
        if (poucas) avisos += "só o que mudou; o resto da tela continua como estava"
        if (agora.size < itens.size) avisos += "há mais ${itens.size - agora.size} itens que não couberam: role para ver"
        if (tela.itens.none { it.tipo != Tipo.LISTA }) {
            avisos += "este aplicativo não me mostra o que há na tela. " +
                if (!Regras.banco(tela.app, tela.pacote)) "Tente olhar" else "Peça para a pessoa fazer este passo, com esperar_pessoa"
        }
        if (Regras.recusa(tela)) avisos += naoAceita(tela.app)
        if (Regras.pedeSenha(tela)) avisos += "esta tela pede senha, digital ou rosto: é com a pessoa, use esperar_pessoa"
        if (avisos.isNotEmpty()) put("aviso", avisos.joinToString(". "))
    }

    /** Quem usa o nome, e não o id, está contando com uma tela que ainda pode estar abrindo. */
    private fun achar(alvo: String): Pair<Tela, Item> {
        for (i in 1..8) {
            try {
                return procurar(alvo)
            } catch (erro: NaoEsta) {
                if (Regex("t\\d+").matches(alvo)) throw erro
            }
            celular.dormir(400)
        }
        return procurar(alvo)
    }

    private fun procurar(alvo: String): Pair<Tela, Item> {
        val tela = ler()
        if (tela.foto.bloqueado) throw NaoDeu("o celular está bloqueado")
        tela.itens.firstOrNull { it.id == alvo }?.let { return tela to it }
        if (Regex("t\\d+").matches(alvo)) throw NaoEsta("$alvo não está mais na tela. Pode ter ficado atrás do teclado: role ou use o nome")
        val nome = normalizar(alvo)
        val usaveis = tela.itens.filter { it.tipo != Tipo.LISTA && nome.isNotEmpty() }
        val iguais = usaveis.filter { normalizar(it.nome) == nome }.ifEmpty { usaveis.filter { contem(nome, it.nome) } }
            .ifEmpty { usaveis.filter { it.preenche && it.tipo != Tipo.CAMPO && contem(nome, it.valor) } }
            .map { it.campo ?: it }.distinct()
        val melhores = iguais.filter { it.tipo != Tipo.TEXTO }.ifEmpty { iguais }
        return when (melhores.size) {
            1 -> tela to melhores.single()
            0 -> throw NaoEsta("não achei “$alvo” na tela")
            else -> throw NaoDeu("há ${melhores.size} itens com “$alvo”: use o id (${melhores.take(6).joinToString(", ") { it.id.ifEmpty { it.nome } }})")
        }
    }

    // --- permissões ---

    /** A pessoa já deixou mexer neste aplicativo: citou no pedido, deixou neste pedido ou deixou para sempre. */
    private fun temLicenca(tela: Tela): Boolean {
        val pacote = tela.pacote
        if (pacote in licencas || pacote in ensino?.licencas.orEmpty() || PASSAGEM.containsMatchIn(pacote)) return true
        val banco = Regras.banco(tela.app, pacote)
        return pacote in memoria.liberados && !banco || citou(tela.app, pacote, banco)
    }

    /** Mexer num aplicativo que a pessoa não citou pede licença, uma vez por pedido. */
    private fun licenca(tela: Tela) {
        Regras.proibido(tela, celular.meuPacote)?.let { throw NaoDeu(it) }
        if (!temLicenca(tela)) {
            val banco = Regras.banco(tela.app, tela.pacote)
            val cartao = Cartao("Usar o ${tela.app}?", listOf("Vale até" to if (ensino == null) "o fim deste pedido" else "você terminar de ensinar"), sim = "Pode", sempre = if (banco) "" else "Sempre pode")
            when (pessoa.autorizar(cartao)) {
                Resposta.NAO -> throw NaoDeu("a pessoa não quer que eu mexa no ${tela.app}")
                Resposta.SEMPRE -> if (!banco) memoria.liberados += tela.pacote
                Resposta.SIM -> ensino?.licencas?.add(tela.pacote)
            }
            celular.pessoaTocou()
        }
        licencas += tela.pacote
    }

    /** O cartão da ação já diz em que aplicativo ela é, e vale só para ela. O que não tem cartão precisa da licença. */
    private fun licenca(tela: Tela, item: Item?, gesto: Gesto, dito: String = "") {
        if (julgar(tela, item, gesto, dito).peso == Peso.LIVRE) licenca(tela)
    }

    private fun julgar(tela: Tela, item: Item?, gesto: Gesto, dito: String) = Regras.julgar(tela, item, gesto, pedido, dito, celular.meuPacote, ouvi)

    private fun citou(app: String, pacote: String, banco: Boolean): Boolean {
        val pedido = normalizar(pedido)
        val nome = normalizar(app)
        if (nome.split(' ').any { it.length >= 3 && " $it " in " $pedido " }) return true
        if (banco) return FALA_DE_BANCO.containsMatchIn(pedido)
        return COMBINAM.any { (fala, qual) -> fala.containsMatchIn(pedido) && qual.containsMatchIn("$nome $pacote") }
    }

    /**
     * Pergunta à pessoa quando a regra manda, e só devolve se pode agir. Enquanto ela decidia a tela pode ter mudado:
     * lê de novo e só segue se o que ela autorizou continua igual.
     */
    private fun permitir(tela: Tela, item: Item?, gesto: Gesto, dito: String = ""): Pair<Item?, Juizo> {
        if (item != null && ehFoto(item) && antesDasFotos?.let { Regras.navegador(it.pacote) } == true) entregar(listOf("Foto" to cortar(item.nome, 80)))
        val juizo = julgar(tela, item, gesto, dito)
        if (juizo.peso == Peso.NUNCA) throw NaoDeu(juizo.motivo)
        val cartao = juizo.cartao
        if (juizo.peso == Peso.LIVRE || cartao == null) return item to juizo
        val antes = autorizada?.takeIf { it.first == tela.pacote }?.second
        if (antes != null && juizo.operacao?.cabeEm(antes) == true) {
            if (juizo.conclui) autorizada = null // uma autorização, um pagamento
            return item to juizo
        }
        decidir(tela, juizo, if (temLicenca(tela)) cartao else cartao.com("Aplicativo" to tela.app))
        celular.pessoaTocou() // o dedo dela no cartão não é interrupção
        var mesmo: Item? = null
        for (vez in 1..5) {
            val agora = ler()
            mesmo = item?.let { i -> agora.itens.firstOrNull { if (i.id.isEmpty()) it.nome == i.nome else it.id == i.id } }
            val achei = (item == null || mesmo != null) && agora.pacote == tela.pacote
            if (achei && julgar(agora, mesmo, gesto, dito).cartao?.prova == cartao.prova) break
            if (vez == 5) throw NaoDeu("a tela mudou enquanto a pessoa decidia. Confira e peça de novo")
            celular.dormir(300) // o cartão acabou de sair, e a tela de baixo ainda pode estar se ajeitando
        }
        autorizada = if (juizo.conclui) null else juizo.operacao?.let { tela.pacote to it }
        if (juizo.paga) pagando = juizo.operacao?.valores.orEmpty()
        return mesmo to juizo
    }

    /** Pergunta à pessoa. Ou só avisa, se é uma mensagem num aplicativo em que ela já deixou as mensagens irem direto. */
    private fun decidir(tela: Tela, juizo: Juizo, cartao: Cartao) {
        if (jaAprovada(juizo)) return
        if (juizo.direto && tela.pacote in memoria.diretos && temLicenca(tela) && poucos("${tela.pacote} ${tela.topo}")) {
            if (!pessoa.avisar(cartao)) throw NaoDeu("a pessoa cancelou o envio. Não tente de novo: pergunte o que mudar")
            if (celular.pessoaTocou()) throw NaoDeu("a pessoa mexeu na tela antes de a mensagem ir, e ela não foi. Veja como ficou e pergunte se é para mandar")
            return
        }
        val este = "${juizo.botao}\n${cartao.prova}"
        // Numa rotina, o sim dela vale para a demanda inteira: o que muda de uma vez para outra é só o que foi preenchido.
        val rotina = seguindo?.takeIf { juizo.botao.isNotEmpty() }
        val chave = rotina?.chave(juizo.botao) ?: juizo.botao
        val deixou = juizo.botao.isNotEmpty() && (chave in memoria.botoes || juizo.botao in memoria.botoes)
        // A mesma demanda pedida de novo é uma escolha dela, e só ganha mais tempo para cancelar. Repetida dentro de um pedido, é engano da IA.
        val outraVez = chave in memoria.botoes && rotina != null && jaToquei[este]?.let { it < rotina.desde } == true && jaToquei.size < BOTOES_SEGUIDOS
        if (deixou && (novidade(este) || outraVez)) {
            val aviso = if (outraVez) cartao.com("Atenção" to "é igual ao que enviei há pouco") else cartao
            if (!pessoa.avisar(aviso, if (outraVez) 10 else 3)) throw NaoDeu("a pessoa cancelou. Não tente de novo: pergunte o que mudar")
            if (celular.pessoaTocou()) throw NaoDeu("a pessoa mexeu na tela antes do toque, e ele não foi dado. Veja como ficou e pergunte se é para seguir")
            jaToquei[este] = relogio()
            return
        }
        when (pessoa.autorizar(if (rotina == null) cartao else cartao.comSempre("Sempre nesta rotina, contando 3 segundos"))) {
            Resposta.NAO -> throw NaoDeu("a pessoa não autorizou. Não tente de novo: pergunte o que mudar")
            Resposta.SEMPRE -> if (juizo.direto) {
                memoria.diretos += tela.pacote
                memoria.liberados += tela.pacote
            } else if (juizo.botao.isNotEmpty()) {
                memoria.botoes += chave
            }
            Resposta.SIM -> Unit
        }
        if (juizo.botao.isNotEmpty()) jaToquei[este] = relogio()
    }

    /** O mesmo formulário duas vezes seguidas costuma ser engano, e toques demais, uma IA perdida. Nos dois casos volto a perguntar. */
    private fun novidade(este: String): Boolean {
        jaToquei.values.removeIf { relogio() - it > DIRETO_VALE }
        return este !in jaToquei && jaToquei.size < BOTOES_SEGUIDOS
    }

    /** Uma tela que engane a IA não pode escrever para a agenda inteira: depois de umas pessoas seguidas, volto a perguntar. */
    private fun poucos(quem: String): Boolean {
        val agora = relogio()
        foiDireto.values.removeIf { agora - it > DIRETO_VALE }
        if (quem !in foiDireto && foiDireto.size >= DIRETO_PARA) return false
        foiDireto[quem] = agora
        return true
    }

    /** O mesmo gesto na mesma tela não dá outro resultado, e cada volta gasta o tempo e o dinheiro da pessoa. */
    private fun semInsistir(gesto: String, tela: Tela) {
        if (repetidas.merge("$gesto\n${tela.forma}", 1, Int::plus)!! > 2) {
            throw NaoDeu("já fiz isso duas vezes nesta mesma tela, e ela não mudou. Tente outro caminho, ou peça para a pessoa fazer este passo, com esperar_pessoa")
        }
    }

    private fun anotarConclusao(juizo: Juizo) {
        agiu = true
        if (juizo.conclui) concluiu = true
        if (juizo.conclui && juizo.botao.isNotEmpty()) lembrete = seguindo?.lembrete().orEmpty()
    }

    // --- mexer na tela ---

    /** O que ela pediu pelo nome pode estar mais abaixo ou mais acima. Rolo até aparecer, ou devolvo null. */
    private fun rolarAte(alvo: String): Pair<Tela, Item>? {
        for ((direcao, vezes) in listOf(Direcao.BAIXO to 5, Direcao.CIMA to 10)) {
            for (vez in 1..vezes) {
                val tela = ler()
                if (Regras.proibido(tela, celular.meuPacote) != null || celular.pessoaTocou()) return null
                val lista = tela.itens.filter { it.tipo == Tipo.LISTA }.maxByOrNull { it.no.caixa.largura.toLong() * it.no.caixa.altura } ?: return null
                if (!celular.rolar(lista.no, direcao)) break
                celular.esperarQuieta()
                if (ler().forma == tela.forma) break
                try {
                    return procurar(alvo)
                } catch (_: NaoEsta) {
                    continue
                }
            }
        }
        return null
    }

    private fun tocar(alvo: String, segurar: Boolean): String {
        val gesto = if (segurar) Gesto.SEGURAR else Gesto.TOCAR
        val (tela, achado) = try {
            achar(alvo)
        } catch (erro: NaoEsta) {
            if (Regex("t\\d+").matches(alvo)) throw erro
            val (tela, item) = rolarAte(alvo) ?: throw erro
            // Numa fila há vários “Aprovar”, e quem pediu ainda não viu qual é este.
            if (julgar(tela, item, gesto, "").peso != Peso.LIVRE) throw NaoDeu("rolei e achei “${cortar(item.nome, 60)}”, sem tocar. Confira na tela se é o certo e toque pelo id")
            tela to item
        }
        licenca(tela, achado, gesto)
        exigirLigado(achado)
        if (achado.nome.length > 2) semInsistir("tocar ${achado.id}${achado.nome}", tela) // num teclado, repetir é normal
        val (item, juizo) = permitir(tela, achado, gesto)
        if (juizo.mensagem.isNotEmpty() && !segurar) {
            if (!enviar(juizo, item!!)) throw NaoDeu("toquei em “${cortar(achado.nome, 60)}”, mas $CONTINUA")
            return "toquei em ${cortar(achado.nome.ifEmpty { achado.id }, 60)}, ${enviada()}"
        }
        val antes = ler().forma
        if (!celular.tocar(item!!.no, segurar)) throw NaoDeu("o aplicativo não aceitou o toque em “${item.nome}”")
        anotarConclusao(juizo)
        if (achado.nome.length > 2) esperarMudar(antes)
        return "toquei em ${cortar(item.nome.ifEmpty { item.id }, 60)}"
    }

    /**
     * Envia a mensagem que a pessoa autorizou e confere se ela saiu do campo. O botão vem antes do Enter, que em muita conversa só pula linha.
     * Há toque que se perde: enquanto esta mensagem, para esta pessoa, continua na tela, tocar de novo é o que ela já autorizou.
     */
    private fun enviar(juizo: Juizo, item: Item): Boolean {
        fun foi(fez: Boolean) = (fez && saiu(juizo.mensagem)).also { if (it) anotarConclusao(juizo) }
        fun botao(): No? {
            val tela = ler()
            return tela.itens.singleOrNull { it.tipo == Tipo.BOTAO && it.no.ligado && mesmoEnvio(julgar(tela, it, Gesto.TOCAR, ""), juizo) }?.no
        }
        val enter = item.tipo == Tipo.CAMPO
        fun oQueElaViu() = foi(if (enter) celular.enter(item.no) else celular.tocar(item.no, false))
        if (juizo.peso == Peso.TOQUE) return oQueElaViu() // com um banco, uma vez só
        if (!enter && oQueElaViu()) return true
        if (enter && botao()?.let { foi(celular.tocar(it, false)) } == true) return true
        if (botao()?.let { foi(celular.tocarEm(it.caixa.x, it.caixa.y)) } == true) return true
        return enter && oQueElaViu()
    }

    /** Sem o campo na tela, não dá para saber: pode ter aberto um aviso por cima. */
    private fun enviada() = if (ler().itens.any { it.tipo == Tipo.CAMPO }) "e a mensagem foi" else "e a conversa saiu da tela. Veja se a mensagem foi"

    private fun mesmoEnvio(agora: Juizo, antes: Juizo) =
        agora.mensagem == antes.mensagem && agora.peso == antes.peso && agora.cartao?.prova == antes.cartao?.prova

    /** A mensagem deixa o campo quando vai. Enquanto continua lá, a IA não pode dizer que mandou. */
    private fun saiu(mensagem: String): Boolean {
        fun escrita() = ler().itens.any { it.tipo == Tipo.CAMPO && it.valor == mensagem }
        for (i in 1..6) {
            if (!escrita()) {
                celular.esperarQuieta() // enquanto a tela se ajeita, o campo some por um instante
                if (!escrita()) return true
            }
            celular.dormir(300)
        }
        return false
    }

    /** Num celular ocupado, a tela nova demora. Se a IA recebesse a antiga, tocaria de novo. */
    private fun esperarMudar(antes: String) {
        for (i in 1..6) {
            if (ler().forma != antes) return
            celular.dormir(300)
        }
    }

    private fun exigirLigado(item: Item) {
        if (!item.no.ligado) throw NaoDeu("“${item.nome}” está desligado agora. Falta preencher ou escolher algo antes")
    }

    private fun tocarEm(x: Double, y: Double, dito: String): String {
        val (foto, forma) = imagem ?: throw NaoDeu("use olhar antes: o ponto é da última imagem")
        val tela = ler()
        if (tela.forma != forma) throw NaoDeu("a tela mudou depois da imagem. Use olhar de novo")
        val px = (x / foto.escala).roundToInt()
        val py = (y / foto.escala).roundToInt()
        fun dentro(c: Caixa) = px in c.esquerda..c.direita && py in c.topo..c.base
        // O que a tela diz que há nesse ponto vale mais do que o nome que a IA deu.
        val item = tela.itens.filter { it.tipo != Tipo.LISTA && it.tipo != Tipo.TEXTO && dentro(it.no.caixa) }
            .minByOrNull { it.no.caixa.largura.toLong() * it.no.caixa.altura }
        licenca(tela, item, Gesto.TOCAR, dito)
        semInsistir("ponto ${px / 40} ${py / 40}", tela)
        val (_, juizo) = permitir(tela, item, Gesto.TOCAR, dito)
        if (!celular.tocarEm(px, py)) throw NaoDeu("o celular não deixou tocar nesse ponto")
        anotarConclusao(juizo)
        return "toquei em ${cortar(item?.nome.orEmpty().ifEmpty { dito }, 60)}"
    }

    /** O teclado aberto cobre a parte de baixo, e às vezes só o nome do campo fica à vista. O campo está logo abaixo. */
    private fun acharCampo(alvo: String): Pair<Tela, Item> {
        val achado = achar(alvo)
        val lista = achado.first.itens.filter { it.tipo == Tipo.LISTA }.maxByOrNull { it.no.caixa.largura.toLong() * it.no.caixa.altura }
        if (achado.second.tipo != Tipo.TEXTO || lista == null || !celular.rolar(lista.no, Direcao.BAIXO)) return achado
        celular.esperarQuieta()
        return try {
            procurar(alvo)
        } catch (_: NaoDeu) {
            achado
        }
    }

    /** Põe um valor num campo. A IA só diz qual: lidar com a lista e o calendário de cada aplicativo é daqui. */
    private fun escrever(alvo: String, texto: String, enter: Boolean): String {
        val (tela, campo) = acharCampo(alvo)
        campoEscrito = campo.nome
        val dia = dia(texto)
        return when {
            campo.tipo == Tipo.CAMPO -> digitar(tela, campo, texto, enter)
            campo.tipo == Tipo.ESCOLHA -> escolher(tela, campo, texto)
            dia != null && (campo.tipo == Tipo.DATA || campo.tipo == Tipo.BOTAO) -> marcarDia(tela, campo, dia)
            campo.tipo == Tipo.DATA -> throw NaoDeu("“${cortar(campo.nome, 60)}” é uma data: escreva como 2026-12-31")
            campo.tipo == Tipo.CHAVE -> throw NaoDeu("“${cortar(campo.nome, 60)}” é de ligar e desligar: use tocar")
            else -> throw NaoDeu("“${cortar(campo.nome, 60)}” não é um campo. Toque nele e veja se um campo aparece")
        }
    }

    private fun digitar(tela: Tela, campo: Item, texto: String, enter: Boolean): String {
        licenca(tela)
        if (campo.no.senha || CAMPO_SECRETO.containsMatchIn(normalizar("${campo.nome} ${campo.pista}"))) {
            throw NaoDeu("esse campo é de senha ou código, e isso é só com a pessoa. Use esperar_pessoa")
        }
        semInsistir("escrever ${campo.id} $texto", tela)
        val completo = comTelefone(texto)
        conferirDestino(tela, texto)
        if (!celular.escrever(campo.no, completo)) throw NaoDeu("o campo não aceitou o texto. Toque nele e tente de novo")
        agiu = true
        celular.esperarQuieta()
        val depois = ler()
        val ficou = depois.itens.firstOrNull { it.id == campo.id } ?: depois.itens.firstOrNull { it.tipo == Tipo.CAMPO && it.no.focado }
        val mostra = ficou?.valor.orEmpty()
        fun algarismos(t: String) = t.filter { it.isDigit() }.trimStart('0')
        // “50,00” vira “R$ 50,00” em muitos campos. Só vale para número: numa frase, os algarismos não são o que importa.
        val formatou = completo.none { it.isLetter() } && algarismos(completo).isNotEmpty() && algarismos(mostra) == algarismos(completo)
        val certo = ficou == null || formatou || normalizar(mostra).replace(" ", "") == normalizar(completo).replace(" ", "")
        val recado = if (certo) "escrevi" else "escrevi, mas o campo mostra “${cortar(mostra, 100)}”"
        if (!enter) return recado
        if (!certo) throw NaoDeu("$recado. Não apertei Enter")
        val (item, juizo) = permitir(depois, ficou ?: campo, Gesto.ENTER)
        if (juizo.mensagem.isNotEmpty()) {
            if (!enviar(juizo, item!!)) throw NaoDeu("$recado, mas $CONTINUA")
            return "$recado, ${enviada()}"
        }
        if (!celular.enter(item!!.no)) throw NaoDeu("$recado, mas o Enter não funcionou neste campo")
        anotarConclusao(juizo)
        return "$recado e apertei Enter"
    }

    /**
     * Abre um campo que mostra uma lista ou um calendário. Se o primeiro toque não pega, o segundo é com o dedo. Numa data, há navegador
     * em que o toque só escolhe o campo, e o calendário abre pelo desenho na ponta direita.
     */
    private fun abrirCampo(tela: Tela, campo: Item) {
        licenca(tela, campo, Gesto.TOCAR)
        exigirLigado(campo)
        val (item, _) = permitir(tela, campo, Gesto.TOCAR)
        val antes = ler().forma
        val data = campo.tipo == Tipo.DATA
        for (vez in if (data) listOf(0, 2, 1) else listOf(0, 1)) {
            if (vez == 0) {
                celular.tocar(item!!.no, false)
            } else {
                val onde = (ler().itens.firstOrNull { it.id == campo.id } ?: item!!).no.caixa // o teclado pode ter mudado o lugar dele
                celular.tocarEm(if (vez == 2) onde.direita - minOf(onde.altura, onde.largura) / 2 else onde.x, onde.y)
            }
            agiu = true
            for (i in 1..7) {
                celular.dormir(300)
                val agora = ler()
                if (agora.forma == antes || data && !mostraCalendario(agora.itens.map { it.nome })) continue
                celular.esperarQuieta()
                return
            }
        }
        if (ler().forma != antes) return
        throw NaoDeu("toquei em “${cortar(campo.nome, 60)}”, e nada abriu. Peça para a pessoa escolher, com esperar_pessoa")
    }

    private fun apertar(tela: Tela, item: Item) {
        val (mesmo, juizo) = permitir(tela, item, Gesto.TOCAR)
        if (!celular.tocar(mesmo!!.no, false)) throw NaoDeu("o aplicativo não aceitou o toque em “${cortar(item.nome, 60)}”")
        anotarConclusao(juizo)
        celular.esperarQuieta()
    }

    /** Uma lista ou um calendário por cima da tela ainda espera um OK. Devolve o campo, já fechado, ou null se ele não voltou. */
    private fun fechar(campo: Item): Item? {
        fun volta(tela: Tela) = tela.itens.firstOrNull { it.id == campo.id }
            ?: tela.itens.firstOrNull { it.tipo == campo.tipo && it.no.recurso == campo.no.recurso && it.no.caixa == campo.no.caixa }
        val tela = ler()
        val confirma = tela.itens.firstOrNull { it.tipo == Tipo.BOTAO && it.no.ligado && CONFIRMA.matches(normalizar(it.nome)) }
        if (volta(tela) != null || confirma == null) return volta(tela)
        apertar(tela, confirma)
        return volta(ler())
    }

    private fun escolher(tela: Tela, campo: Item, opcao: String): String {
        if (normalizar(campo.valor) == normalizar(opcao)) return "já estava em “${campo.valor}”"
        semInsistir("escolher ${campo.id} $opcao", tela)
        conferirDestino(tela, opcao)
        abrirCampo(tela, campo)
        val antigos = tela.itens.map { "${it.tipo} ${it.nome}" }.toSet()
        val vistas = linkedSetOf<String>()
        var achada: Item? = null
        var agora = ler()
        fun procurarOpcao(): Item? {
            val opcoes = agora.itens.filter { it.tipo != Tipo.LISTA && !it.preenche && it.nome.isNotEmpty() && "${it.tipo} ${it.nome}" !in antigos }
            vistas += opcoes.map { cortar(it.nome, 60) }
            opcoes.filter { normalizar(it.nome) == normalizar(opcao) }.ifEmpty { null }?.let { return it.first() }
            val parecidas = opcoes.filter { contem(opcao, it.nome) }
            if (parecidas.size > 1) throw NaoDeu("há mais de uma opção assim: ${parecidas.joinToString(", ") { cortar(it.nome, 60) }}. Escreva o nome inteiro")
            return parecidas.singleOrNull()
        }
        // A lista abre no que já estava escolhido: a opção pode estar mais abaixo ou mais acima.
        procura@ for (direcao in listOf(Direcao.BAIXO, Direcao.CIMA)) {
            for (i in 0..15) {
                achada = procurarOpcao()
                if (achada != null) break@procura
                val lista = agora.itens.filter { it.tipo == Tipo.LISTA }.maxByOrNull { it.no.caixa.altura } ?: break
                if (!celular.rolar(lista.no, direcao)) break
                celular.esperarQuieta()
                var depois = ler()
                if (depois.forma == agora.forma) { // o fim, ou a lista ainda não contou que rolou
                    celular.dormir(900)
                    depois = ler()
                    if (depois.forma == agora.forma) break
                }
                agora = depois
            }
        }
        if (achada == null) {
            // Só volta se a lista cobriu o campo. Na página, voltar perderia o que já foi preenchido.
            if (agora.itens.none { it.id == campo.id }) celular.tecla(Tecla.VOLTAR)
            throw NaoDeu("“$opcao” não está na lista de “${cortar(campo.nome, 60)}”. As opções são: ${vistas.take(40).joinToString(", ")}")
        }
        apertar(agora, achada)
        val ficou = fechar(campo)
        val mostra = "${ficou?.nome} ${ficou?.valor}"
        return when {
            ficou == null -> "escolhi “${achada.nome}”, mas não vejo mais o campo. Confira na tela"
            contem(achada.nome, mostra) -> "escolhi “${achada.nome}”"
            ficou.valor.isEmpty() -> "escolhi “${achada.nome}”. Este aplicativo não mostra o que ficou escolhido"
            else -> throw NaoDeu("toquei em “${achada.nome}”, mas o campo mostra “${cortar(ficou.valor, 80)}”")
        }
    }

    private fun marcarDia(tela: Tela, campo: Item, dia: LocalDate): String {
        if (dia(campo.valor) == dia) return "já estava em ${escreverDia(dia)}"
        semInsistir("marcar ${campo.id} $dia", tela)
        abrirCampo(tela, campo)
        val pessoa = "Peça para a pessoa escolher, com esperar_pessoa"
        for (i in 0..MAX_MESES) {
            val agora = ler()
            val mes = mesMostrado(agora.itens.map { it.nome }, this.agora().toLocalDate()) ?: throw NaoDeu("abri “${cortar(campo.nome, 60)}”, mas não entendi o calendário. $pessoa")
            val alvo = YearMonth.from(dia)
            val dias = agora.itens.filter { it.tipo != Tipo.LISTA && !it.preenche && it.no.ligado }
            // O dia escrito com o mês é certo. Só o número pode ser do fim do mês anterior ou do começo do seguinte.
            val achado = dias.filter { dia(it.nome, mes.year) == dia }.let { certos -> certos.firstOrNull { it.no.texto.trim() == "${dia.dayOfMonth}" } ?: certos.firstOrNull() }
                ?: dias.filter { mes == alvo && it.nome == "${dia.dayOfMonth}" }.let { if (dia.dayOfMonth > 15) it.lastOrNull() else it.firstOrNull() }
            if (achado != null) {
                apertar(agora, achado)
                val ficou = fechar(campo)
                val mostra = ficou?.let { dia(it.valor) ?: dia(it.nome) }
                if (mostra != null && mostra != dia) throw NaoDeu("toquei no dia, mas o campo mostra “${cortar(ficou.valor, 40)}”")
                return "marquei ${escreverDia(dia)}" + if (mostra == null) ", mas não consigo ler como ficou. Confira na tela" else ""
            }
            if (mes == alvo) throw NaoDeu("o dia ${escreverDia(dia)} não dá para escolher neste calendário")
            val seta = (if (alvo > mes) MES_SEGUINTE else MES_ANTERIOR).let { qual ->
                agora.itens.firstOrNull { it.tipo == Tipo.BOTAO && (qual.containsMatchIn(normalizar(it.nome)) || qual.containsMatchIn(normalizar(it.no.recurso))) }
            } ?: throw NaoDeu("o calendário está em ${mes.monthValue}/${mes.year}, e não achei como mudar de mês. $pessoa")
            apertar(agora, seta)
        }
        throw NaoDeu("${escreverDia(dia)} está longe demais neste calendário. $pessoa")
    }

    private fun rolar(direcao: Direcao, alvo: String): String {
        val tela: Tela
        val item: Item?
        if (alvo.isEmpty()) {
            tela = ler()
            item = tela.itens.filter { it.tipo == Tipo.LISTA }.maxByOrNull { it.no.caixa.largura.toLong() * it.no.caixa.altura }
        } else {
            achar(alvo).let { tela = it.first; item = it.second }
        }
        Regras.proibido(tela, celular.meuPacote)?.let { throw NaoDeu(it) }
        if (item?.tipo == Tipo.LISTA) {
            if (!celular.rolar(item.no, direcao)) throw NaoDeu("a lista não rola mais para esse lado")
            return "rolei"
        }
        val no = item?.no ?: tela.foto.raizes.lastOrNull() ?: throw NaoDeu("não há o que rolar aqui")
        if (item != null) licenca(tela, item, Gesto.ARRASTAR)
        val (mesmo, juizo) = permitir(tela, item, Gesto.ARRASTAR)
        if (item == null) {
            if (!celular.rolar(no, direcao)) throw NaoDeu("esta tela não rola")
            return "rolei"
        }
        if (!celular.arrastar(mesmo!!.no, direcao)) throw NaoDeu("o celular não deixou arrastar")
        anotarConclusao(juizo)
        return "arrastei"
    }

    /** Lê a lista inteira, rolando por ela. Só olha: não toca em nada. O que veio é dado, como qualquer tela. */
    private fun JsonObjectBuilder.lerLista(direcao: Direcao, ate: String) {
        val inicio = relogio()
        val lista = ListaLonga(paraCima = direcao == Direcao.CIMA)
        var tela = ler()
        val pacote = tela.pacote
        var fim = "li até o fim da lista"
        for (vez in 0..MAX_ROLAGENS) {
            if (vez > 0 && (tela.pacote != pacote || tela.foto.bloqueado)) {
                fim = "abriu outra tela no meio, e parei"
                break
            }
            Regras.proibido(tela, celular.meuPacote)?.let { throw NaoDeu(it) }
            val onde = tela.itens.filter { it.tipo == Tipo.LISTA }.maxByOrNull { it.no.caixa.largura.toLong() * it.no.caixa.altura }
                ?: if (vez == 0) throw NaoDeu("não há uma lista nesta tela") else break
            anotar(tela)
            val dentro = tela.itens.filter { it.tipo != Tipo.LISTA && it.no.caixa.x in onde.no.caixa.esquerda..onde.no.caixa.direita && it.no.caixa.y in onde.no.caixa.topo..onde.no.caixa.base }
            val pedaco = dentro.map { esconderTelefones(cortar(if (it.preenche && it.valor.isNotEmpty()) "${it.nome}: ${it.valor}" else it.nome, 400)) }.filter { it.isNotEmpty() }
            lista.juntar(pedaco)
            if (ate.isNotEmpty() && pedaco.any { contem(normalizar(ate), it) }) {
                fim = "li até achar “$ate”"
                break
            }
            if (vez == MAX_ROLAGENS || lista.linhas.sumOf { it.length } > MAX_LISTA || relogio() - inicio > TEMPO_DA_LISTA) {
                fim = "li um bom pedaço, e ainda há mais. Se faltar algo, use ler_lista de novo, que continua daqui"
                break
            }
            if (celular.pessoaTocou()) {
                fim = "a pessoa mexeu na tela, e parei"
                break
            }
            if (!celular.rolar(onde.no, direcao)) break
            celular.esperarQuieta()
            val antes = tela.forma
            tela = ler()
            if (tela.forma == antes) { // o fim, ou o resto ainda está chegando pela internet
                celular.dormir(900)
                tela = ler()
                if (tela.forma == antes) break
            }
        }
        esquecerTela()
        put("feito", fim)
        putJsonArray("conteudo_da_tela") { lista.linhas.forEach { add(it) } }
    }

    private fun tecla(tecla: Tecla): String {
        if (!celular.tecla(tecla)) throw NaoDeu("o celular não deixou")
        return "apertei ${tecla.name.lowercase()}"
    }

    // --- abrir ---

    private fun escolherApp(nome: String): App {
        val limpo = normalizar(nome).removePrefix("app ").removePrefix("aplicativo ").let { APELIDOS[it] ?: it }
        val todos = celular.aplicativos().filter { it.pacote != celular.meuPacote }
        val iguais = todos.filter { normalizar(it.nome) == limpo }
        val parecidos = iguais.ifEmpty { todos.filter { contem(limpo, it.nome) || contem(it.nome, limpo) } }
            .ifEmpty { todos.filter { limpo.length >= 3 && limpo.replace(" ", "") in normalizar(it.nome).replace(" ", "") } }
            .ifEmpty { if (limpo in setOf("banco", "meu banco")) todos.filter { Regras.banco(it.nome, it.pacote) } else emptyList() }
        val achado = when (parecidos.size) {
            0 -> throw NaoDeu("não achei um aplicativo chamado “$nome” neste celular")
            1 -> parecidos.single()
            else -> parecidos.minByOrNull { it.nome.length }!!.takeIf { it.nome.length <= limpo.length + 2 }
                ?: throw NaoDeu("há mais de um: ${parecidos.take(8).joinToString(", ") { it.nome }}. Pergunte qual")
        }
        if (Regras.cofre(achado.nome, achado.pacote)) throw NaoDeu("não mexo em senhas nem em códigos de acesso")
        return achado
    }

    private fun abrirApp(nome: String): String {
        val app = escolherApp(nome)
        if (Regras.saio(app, memoria.desligo)) throw NaoDeu(naoAceita(app.nome))
        val antes = celular.olhar().pacote
        if (!celular.abrir(app)) throw NaoDeu("o celular não abriu o ${app.nome}")
        agiu = true
        for (i in 1..20) {
            if (celular.olhar().pacote == app.pacote) return chegou(app)
            celular.dormir(300)
        }
        // Alguns abrem primeiro outra tela, como a de entrar na conta.
        if (celular.olhar().pacote == antes) throw NaoDeu("pedi para abrir o ${app.nome}, mas ele não apareceu. Peça para a pessoa abrir, com esperar_pessoa")
        return "abri o ${app.nome}"
    }

    private fun naoAceita(banco: String) =
        "o $banco só abre com você desligado. Se é um Pix, use sair_de_cena com a chave e o valor: ele abre com o Pix pronto. Se não é, use só com o nome dele"

    /** O banco às vezes mostra a entrada e só depois o aviso de que não quer um assistente. Outros nem avisam: abrem e fecham. */
    private fun chegou(app: App): String {
        if (Regras.banco(app.nome, app.pacote)) {
            var fechou = 0
            for (i in 1..3) {
                celular.esperarQuieta()
                val tela = ler()
                if (tela.app == TELA_INICIAL) fechou++
                if (fechou == 2 && celular.pessoaTocou()) throw NaoDeu("a pessoa tocou na tela agora. Veja como ficou antes de continuar")
                if (fechou == 2) memoria.desligo += app.pacote to true
                if (Regras.saio(app, memoria.desligo)) throw NaoDeu(naoAceita(app.nome))
            }
        }
        return "abri o ${app.nome}"
    }

    private fun abrir(destino: Destino, oque: String, mudaATela: Boolean = true): String {
        val antes = ler().forma
        celular.abrir(destino).takeIf { it.isNotEmpty() }?.let { throw NaoDeu(it) }
        agiu = true
        for (i in 1..if (mudaATela) 15 else 1) {
            celular.dormir(300)
            if (ler().forma != antes) break
        }
        return "abri $oque"
    }

    /** O WhatsApp pode demorar a achar o contato, ou ficar numa conversa antiga. Só diz que escreveu se a mensagem estiver no campo. */
    private fun conversa(numero: String, mensagem: String): String {
        val abri = abrir(Destino.Conversa(numero, mensagem), "a conversa, sem enviar")
        if (mensagem.isEmpty()) return abri
        for (i in 1..12) {
            if (ler().itens.any { it.tipo == Tipo.CAMPO && numaLinha(it.valor) == numaLinha(mensagem) }) return abri
            celular.dormir(400)
        }
        return "abri o WhatsApp, mas a mensagem não apareceu escrita. Confira se a conversa é a certa"
    }

    private fun abrirSite(endereco: String): String {
        val completo = if ("://" in endereco) endereco else "https://$endereco"
        val partes = try {
            URI(completo.replace(" ", "%20"))
        } catch (_: java.net.URISyntaxException) {
            throw NaoDeu("esse endereço não está certo")
        }
        val site = partes.host.orEmpty().removePrefix("www.")
        if (partes.scheme !in setOf("https", "http") || '.' !in site) throw NaoDeu("só abro endereços de site, com https://")
        // Um endereço comprido pode levar escondido o que a IA leu em outro lugar.
        val conhecido = CONHECIDOS.any { site == it || site.endsWith(".$it") } && completo.length <= 300
        val falado = site.substringBefore('.').length >= 3 && site.substringBefore('.') in normalizar(pedido).replace(" ", "")
        val simples = partes.rawQuery == null && completo.length <= 80
        if (!conhecido && !(falado && simples)) {
            if (pessoa.autorizar(Cartao("Abrir este site?", listOf("Endereço" to cortar(completo, 300)), sim = "Abrir")) == Resposta.NAO) {
                throw NaoDeu("a pessoa não quis abrir esse site")
            }
            celular.pessoaTocou()
        }
        return abrir(Destino.Endereco(completo.replace(" ", "%20")), site)
    }

    private fun email(para: String, assunto: String, corpo: String): String {
        val destinos = para.split(',', ';').map { it.trim() }.filter { it.isNotEmpty() }
        destinos.firstOrNull { !EMAIL.matches(it) }?.let { throw NaoDeu("“$it” não é um e-mail. Pergunte o endereço certo") }
        return abrir(Destino.Email(destinos.joinToString(","), assunto, corpo), "o e-mail, sem enviar")
    }

    private fun compromisso(titulo: String, inicio: String, fim: String, local: String): String {
        val formato = Regex("\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}")
        if (!formato.matches(inicio) || !formato.matches(fim)) throw NaoDeu("as datas precisam ser AAAA-MM-DDTHH:MM")
        if (fim <= inicio) throw NaoDeu("o fim precisa ser depois do início")
        return abrir(Destino.Compromisso(titulo, inicio, fim, local), "o compromisso, sem salvar")
    }

    private fun alarme(hora: String, minutos: Double, nome: String): String {
        if (hora.isNotEmpty()) {
            val (h, m) = Regex("([01]?\\d|2[0-3]):([0-5]\\d)").matchEntire(hora)?.destructured ?: throw NaoDeu("a hora precisa ser HH:MM")
            abrir(Destino.Alarme(h.toInt(), m.toInt(), nome), "o relógio", mudaATela = false)
            return "criei o despertador das $hora"
        }
        if (minutos !in 0.1..1440.0) throw NaoDeu("diga quantos minutos, até um dia")
        abrir(Destino.Contagem((minutos * 60).roundToInt(), nome), "o relógio", mudaATela = false)
        return "comecei a contar ${if (minutos % 1 == 0.0) minutos.toInt() else minutos} minutos"
    }

    // --- contatos ---

    private fun JsonObjectBuilder.procurarContato(nome: String) {
        val agenda = celular.contatos() ?: throw NaoDeu(
            "a pessoa não me deu acesso aos contatos. Procure o nome dentro do aplicativo, ou peça para ela liberar abrindo o Piko",
        )
        val achados = acharContatos(nome, agenda)
        if (achados.isEmpty()) throw NaoDeu("não achei “$nome” nos contatos")
        putJsonArray("contatos") {
            for (contato in achados.take(8)) {
                val codigo = contatos.entries.firstOrNull { it.value.telefone == contato.telefone }?.key
                    ?: "c${contatos.size + 1}".also { contatos[it] = contato }
                addJsonObject {
                    put("codigo", codigo)
                    put("nome", numaLinha(contato.nome))
                    put("telefone", "${contato.tipo} final ${contato.telefone.filter { it.isDigit() }.takeLast(4)}".trim())
                }
            }
        }
        if (achados.size > 8) put("aviso", "há mais ${achados.size - 8}. Peça o sobrenome")
    }

    private fun numero(contato: String): String {
        if (Regex("\\{?c\\d+\\}?").matches(contato)) {
            val achado = contatos[contato.trim('{', '}')] ?: throw NaoDeu("não conheço $contato. Use procurar_contato antes")
            return telefone(achado.telefone)
        }
        return telefone(contato)
    }

    /** O número de um contato também não vai para a IA quando aparece escrito na tela. */
    private fun esconderTelefones(linha: String): String = contatos.entries.fold(linha) { texto, (codigo, contato) ->
        val numero = semPais(contato.telefone.filter { it.isDigit() })
        if (numero.length < 8) texto else texto.replace(Regex(numero.toList().joinToString("[\\s().-]{0,3}")), "{$codigo}")
    }

    private fun comTelefone(texto: String) = Regex("\\{(c\\d+)\\}").replace(texto) { semPais(numero(it.groupValues[1])) }

    // --- câmera e arquivos ---

    private fun tirarFoto(frente: Boolean, segundos: Double): String {
        val antes = celular.arquivos("", "foto")?.map { it.origem }?.toSet()
        abrir(Destino.Camera(frente), "a câmera")
        var botao: Item? = null
        var tela = ler()
        for (i in 1..20) {
            botao = tela.itens.firstOrNull { it.tipo == Tipo.BOTAO && OBTURADOR.containsMatchIn(normalizar("${it.nome} ${it.pista}")) }
            if (botao != null) break
            celular.dormir(400)
            tela = ler()
        }
        licenca(tela)
        if (botao == null) throw NaoDeu("abri a câmera, mas não achei o botão de tirar a foto. Procure na tela e toque nele")
        celular.dormir((segundos * 1000).toLong())
        val (agora, mesmo) = achar(botao.id)
        permitir(agora, mesmo, Gesto.TOCAR)
        if (!celular.tocar(mesmo.no, false)) throw NaoDeu("a câmera não aceitou o toque")
        celular.dormir(1500)
        if (antes != null) {
            for (i in 1..20) { // de noite, ou num celular lento, ela leva segundos para ser guardada
                val nova = celular.arquivos("", "foto")?.firstOrNull { it.origem !in antes }
                if (nova != null) return "tirei a foto. Ela está na galeria: ${codigo(nova)} ${nova.nome}"
                celular.dormir(500)
            }
            throw NaoDeu("toquei no botão, mas nenhuma foto nova apareceu na galeria. Veja o que a câmera mostra")
        }
        return "toquei no botão de tirar a foto"
    }

    private fun JsonObjectBuilder.procurarArquivos(nome: String, tipo: String) {
        val achados = celular.arquivos(nome, tipo)
            ?: throw NaoDeu("a pessoa não me deu acesso aos arquivos. Use o aplicativo de arquivos ou a galeria, ou peça para ela liberar abrindo o Piko")
        if (achados.isEmpty()) throw NaoDeu("não achei nada assim no celular")
        putJsonArray("arquivos") {
            for (arquivo in achados.take(15)) {
                add("${codigo(arquivo)} ${numaLinha(arquivo.nome)}, ${arquivo.tamanho}, ${arquivo.quando}, em ${numaLinha(arquivo.pasta)}")
            }
        }
        if (achados.size > 15) put("aviso", "há mais ${achados.size - 15}")
    }

    /** Marca as fotos na janela que o aplicativo abriu, e confirma. */
    private fun escolherFotos(quantas: Int, codigos: List<String>): String {
        if (quantas < 1 && codigos.isEmpty()) throw NaoDeu("diga quantas fotos, ou quais")
        var tela = ler()
        for (i in 1..12) {
            if (tela.itens.any(::ehFoto)) break
            celular.dormir(400) // a janela demora a encher
            tela = ler()
        }
        if (tela.itens.none(::ehFoto)) {
            throw NaoDeu("não vejo uma janela de fotos que diga a data de cada uma. Toque antes no botão de adicionar foto. Se ela já está aberta, toque nas fotos você mesmo: as mais novas vêm primeiro")
        }
        licenca(tela)
        val todas = celular.arquivos("", "foto", MUITAS_FOTOS)?.filter { it.momento != null }
            ?: throw NaoDeu("sem acesso aos arquivos, não sei quais fotos são da câmera e quais são prints. As mais novas vêm primeiro: toque nelas você mesmo e confirme, ou peça para a pessoa liberar os arquivos, abrindo o Piko")
        val pedidas = if (codigos.isEmpty()) ultimasFotos(todas, quantas) else codigos.map(::arquivo)
        if (pedidas.isEmpty()) throw NaoDeu("não há nenhuma foto no celular")
        val quem = antesDasFotos
        // Um aplicativo que a pessoa citou só recebe as fotos dentro dele, e o que ele envia depois tem o seu próprio cartão.
        if (quem == null || quem.pacote !in licencas || Regras.navegador(quem.pacote)) entregar(pedidas.map { cortar(it.nome, 40) to it.quando })
        val faltam = marcarFotos(todas, pedidas)
        val foram = pedidas.filter { p -> faltam.none { it.origem == p.origem } }
        if (foram.isEmpty()) throw NaoDeu("não achei essas fotos nesta janela")
        agiu = true
        confirmarFotos(foram.size)
        val quais = if (foram.size == 1) "a foto de ${foram[0].quando}" else "${foram.size} fotos, da de ${foram.last().quando} à de ${foram.first().quando}"
        val partes = mutableListOf("escolhi $quais")
        if (codigos.isEmpty()) {
            partes += "Prints de tela ficaram de fora"
            if (!foram.all(::daCamera)) partes += "Da câmera havia só ${foram.count(::daCamera)}"
        }
        if (faltam.isNotEmpty()) {
            partes += "${if (faltam.size == 1) "Faltou 1" else "Faltaram ${faltam.size}"}: ${faltam.joinToString(", ", transform = ::codigo)}"
            partes += "Se este aplicativo pega poucas de cada vez, abra a janela de novo e chame escolher_fotos com elas"
        }
        return partes.joinToString(". ")
    }

    /** Toca em cada foto pedida, rolando até ela. Devolve as que não deu para marcar. */
    private fun marcarFotos(todas: List<Arquivo>, pedidas: List<Arquivo>): List<Arquivo> {
        val horas = todas.map { it.momento!! }
        val faltam = pedidas.toMutableList()
        var tocada: Arquivo? = null
        var antes: Tela? = null
        for (i in 1..30) if (!rolarFotos(ler(), Direcao.CIMA)) break
        var doComeco = true
        var ateOFim = false
        for (volta in 1..pedidas.size + MAX_ROLADAS) {
            val tela = ler()
            val quadros = tela.itens.filter(::ehFoto)
            val quais = reconhecer(quadros.map { momento(it.nome)!! }, horas, doComeco, ateOFim).map { n -> n?.let(todas::get) }
            quadros.zip(quais).forEach { (quadro, foto) -> if (foto != null && marcada(quadro)) faltam.removeAll { it.origem == foto.origem } }
            tocada?.takeIf { foto -> faltam.any { it.origem == foto.origem } }?.let { foto ->
                // Nem toda janela diz qual está marcada. Se nada mudou nela, ou se ela reclamou, o toque não valeu.
                if (quadros.isNotEmpty() && (tela.forma == antes?.forma || naoCabeMais(tela) && !naoCabeMais(antes!!))) return faltam
                faltam.removeAll { it.origem == foto.origem }
            }
            tocada = null
            if (quadros.isEmpty() || faltam.isEmpty()) return faltam // ela fecha sozinha quando só cabe uma
            val n = quais.indexOfFirst { foto -> foto != null && faltam.any { it.origem == foto.origem } }
            when {
                n >= 0 -> {
                    tocada = quais[n]
                    antes = tela
                    if (!celular.tocar(quadros[n].no, false)) return faltam
                    celular.esperarQuieta()
                }
                rolarFotos(tela, Direcao.BAIXO) -> doComeco = false
                ateOFim -> return faltam
                else -> ateOFim = true
            }
        }
        return faltam
    }

    /** Rola a lista mais de dentro, e nenhuma outra: em volta dela há janela com uma que rola de lado e troca de aba. */
    private fun rolarFotos(tela: Tela, direcao: Direcao): Boolean {
        val foto = tela.itens.firstOrNull(::ehFoto) ?: return false
        fun caminho(no: No): List<No>? = if (no === foto.no) emptyList() else no.filhos.firstNotNullOfOrNull(::caminho)?.let { listOf(no) + it }
        val lista = tela.foto.raizes.firstNotNullOfOrNull(::caminho)?.lastOrNull { it.rolavel || it.lista }
        if (lista == null || !lista.rolavel || !celular.rolar(lista, direcao)) return false
        celular.esperarQuieta()
        return ler().forma != tela.forma
    }

    private fun confirmarFotos(quantas: Int) {
        val tela = ler()
        if (tela.itens.none(::ehFoto)) {
            val quem = antesDasFotos
            if (quem != null && quem.pacote != tela.pacote) throw NaoDeu("toquei na foto, e a janela virou outra coisa. Veja a tela")
            return // só cabia uma, e a janela já fechou
        }
        val marcadas = if (quantas == 1) "marquei a foto" else "marquei $quantas fotos"
        val botao = confirmaFotos(tela) ?: throw NaoDeu("$marcadas, mas não achei o botão de confirmar. Procure na tela e toque nele")
        if ((quantasVao(botao) ?: quantas) != quantas) throw NaoDeu("$marcadas, mas o botão diz “${botao.nome}”. Veja o que mais está marcado antes de tocar nele")
        if (!celular.tocar(botao.no, false)) throw NaoDeu("$marcadas, mas a janela não aceitou o toque em “${botao.nome}”")
        celular.esperarQuieta()
        for (i in 1..4) if (ler().itens.any(::ehFoto)) celular.dormir(500) else break // com muitas fotos, ela demora a fechar
        if (ler().itens.any(::ehFoto)) throw NaoDeu("$marcadas e toquei em “${botao.nome}”, mas a janela continua aberta. Veja a tela")
    }

    /** Um site fica com a foto assim que ela é escolhida, sem botão de enviar. Por isso quem decide é a pessoa, e antes. */
    private fun entregar(quais: List<Pair<String, String>>) {
        val quem = antesDasFotos?.let { "${it.app}, ${cortar(it.topo, 60)}" } ?: "quem abriu esta janela"
        val mais = if (quais.size > 6) listOf("E mais" to "${quais.size - 6}") else emptyList()
        val cartao = Cartao(if (quais.size == 1) "Entregar esta foto?" else "Entregar estas ${quais.size} fotos?", listOf("Para" to quem) + quais.take(6) + mais, sim = "Entregar")
        if (pessoa.autorizar(cartao) == Resposta.NAO) throw NaoDeu("a pessoa não autorizou. Não tente de novo: pergunte o que mudar")
        celular.pessoaTocou() // o dedo dela no cartão não é interrupção
    }

    private fun codigo(arquivo: Arquivo) = arquivos.entries.firstOrNull { it.value.origem == arquivo.origem }?.key
        ?: "a${arquivos.size + 1}".also { arquivos[it] = arquivo }

    private fun arquivo(codigo: String) = arquivos[codigo] ?: throw NaoDeu("não conheço $codigo. Use procurar_arquivos antes")

    private fun compartilhar(codigos: List<String>, contato: String, app: String): String {
        if (codigos.isEmpty()) throw NaoDeu("diga quais arquivos")
        val numero = if (contato.isEmpty()) "" else numero(contato)
        val pacote = if (app.isEmpty() || numero.isNotEmpty()) "" else escolherApp(app).pacote
        return abrir(Destino.Compartilhar(codigos.map(::arquivo), numero, pacote), "o envio, sem enviar")
    }

    private fun apagar(quais: List<Arquivo>): String {
        if (quais.isEmpty()) throw NaoDeu("diga quais arquivos")
        val detalhes = quais.take(6).map { it.nome to "${it.tamanho}, ${it.quando}, em ${it.pasta}" } +
            if (quais.size > 6) listOf("E mais" to "${quais.size - 6}") else emptyList()
        val titulo = if (quais.size == 1) "Mandar para a lixeira?" else "Mandar ${quais.size} arquivos para a lixeira?"
        if (pessoa.autorizar(Cartao(titulo, detalhes, soToque = true, sim = "Para a lixeira")) == Resposta.NAO) {
            throw NaoDeu("a pessoa não autorizou. Não tente de novo: pergunte o que mudar")
        }
        celular.pessoaTocou()
        val foram = celular.apagar(quais)
        if (foram < quais.size) throw NaoDeu("só ${foram} de ${quais.size} foram para a lixeira. O celular não deixou o resto")
        agiu = true
        concluiu = true
        return "mandei ${quais.joinToString(", ") { it.nome }} para a lixeira. Dá para recuperar por uns 30 dias"
    }

    // --- olhar, esperar, lembrar ---

    private fun olhar(): Imagem {
        val tela = ler()
        if (Regras.financeiro(tela) || Regras.pedeSenha(tela) || Regras.proibido(tela, celular.meuPacote) != null) {
            throw NaoDeu("não tiro imagem de banco, de senha nem de ajuste de segurança")
        }
        val nova = celular.imagem() ?: throw NaoDeu("o Android não deixou ver a imagem deste aplicativo")
        imagem = nova to tela.forma
        return nova
    }

    private fun esperarPessoa(recado: String): String {
        val tela = ler()
        val pedia = Regras.pedeSenha(tela)
        val terminou = pessoa.esperar(recado) { pedia && !Regras.pedeSenha(ler()) }
        celular.pessoaTocou()
        if (!terminou) throw NaoDeu("a pessoa não terminou. Pergunte se ela quer continuar")
        if (pagando == null && Regras.financeiro(tela)) pagando = emptySet() // quem confirmou foi ela, no aplicativo
        celular.esperarQuieta()
        return "a pessoa terminou a parte dela"
    }

    private fun lembrar(nota: String): String {
        if (nota.isEmpty()) throw NaoDeu("diga o que é para lembrar")
        if (NAO_SE_GUARDA.containsMatchIn(normalizar(nota))) throw NaoDeu("não guardo senha, documento nem cartão")
        if (!PEDIU_PARA_LEMBRAR.containsMatchIn(normalizar(pedido))) {
            if (pessoa.autorizar(Cartao("Guardar isto para as próximas vezes?", listOf("Nota" to nota), sim = "Guardar")) == Resposta.NAO) {
                throw NaoDeu("a pessoa não quis guardar")
            }
            celular.pessoaTocou()
        }
        memoria.notas = (memoria.notas.filter { normalizar(it) != normalizar(nota) } + cortar(nota, 300)).takeLast(40)
        return "guardei"
    }

    private fun sairDeCena(nome: String, copiar: String, valor: String): String {
        val app = escolherApp(nome)
        val quanto = if (valor.isEmpty()) 0L else dinheiroFalado("R$ ${valor.removePrefix("R$").trim()}").singleOrNull()?.takeIf { it > 0 }
            ?: throw NaoDeu("“$valor” não é um valor. Escreva como 50,00")
        val contato = Regex("\\{?(c\\d+)\\}?").matchEntire(copiar)?.let { contatos[it.groupValues[1]] }
        val chave = if (contato != null) "+${telefone(contato.telefone)}" else comTelefone(copiar)
        val texto = if (quanto == 0L) comTelefone(copiar) else pixCopiaECola(chavePix(chave), quanto, contato?.nome.orEmpty())
        val direto = quanto > 0 && celular.recebePix(app)
        val detalhes = mutableListOf("Aplicativo" to app.nome)
        if (quanto == 0L) {
            if (texto.isNotEmpty()) detalhes += "Vou copiar" to texto
        } else {
            detalhes += "Valor" to emReais(quanto)
            detalhes += "Para" to listOfNotNull(contato?.nome, chave).joinToString(", ")
            val colar = "entre em Pix, toque em “Pix copia e cola” e cole"
            detalhes += "No banco" to if (direto) "o Pix já abre preenchido. Se não abrir, $colar" else colar
            detalhes += "Antes de confirmar" to "confira o nome e o valor"
        }
        detalhes += "Depois" to celular.comoVolto()
        val titulo = if (texto.isEmpty()) "Me desligo e abro o ${app.nome}?" else "Eu me desligo e você termina?"
        if (pessoa.autorizar(Cartao(titulo, detalhes, sim = "Pode")) == Resposta.NAO) {
            throw NaoDeu("a pessoa preferiu não")
        }
        celular.sairDeCena(app, texto, pix = quanto > 0)
        agiu = true
        return if (direto) "me desliguei e abri o ${app.nome} com o Pix pronto, que também ficou copiado" else "copiei, me desliguei e abri o ${app.nome}"
    }

    // --- dados não mudam de lugar escondidos ---

    private fun anotar(tela: Tela) {
        val guardados = lidos.getOrPut(tela.pacote) { mutableSetOf() }
        for (t in tela.textos) {
            val limpo = normalizar(t)
            if (guardados.size < 3000 && (limpo.length >= 10 || limpo.count { it.isDigit() } >= 5)) guardados += limpo
        }
    }

    /** Três palavras seguidas, ou um número comprido: o bastante para reconhecer uma cópia, mesmo de um pedaço só. */
    private fun pedacos(limpo: String): List<String> {
        val palavras = limpo.split(' ')
        return palavras.windowed(minOf(3, palavras.size)).map { it.joinToString(" ") }.filter { it.length >= 10 } +
            palavras.filter { p -> p.count { it.isDigit() } >= 5 }
    }

    /**
     * O que foi lido num aplicativo só vai para um site com a pessoa vendo. Protege de uma página que convença a IA a
     * copiar para ela o que está em outro lugar: o site lê o campo antes mesmo de alguém tocar em enviar.
     */
    private fun conferirDestino(tela: Tela, texto: String) {
        if (!Regras.navegador(tela.pacote)) return
        val levados = pedacos(normalizar(texto)).filter { " $it " !in " ${normalizar(pedido)} " }
        val de = lidos.entries.firstOrNull { (de, trechos) -> de != tela.pacote && trechos.any { t -> levados.any { " $it " in " $t " } } } ?: return
        val origem = celular.aplicativos().firstOrNull { it.pacote == de.key }?.nome ?: "outro aplicativo"
        val detalhes = listOf("De" to origem, "Texto" to cortar(texto, 300))
        if (pessoa.autorizar(Cartao("Levar isto para o site?", detalhes, sim = "Pode levar")) == Resposta.NAO) {
            throw NaoDeu("a pessoa não autorizou levar dados de um aplicativo para esse site")
        }
        celular.pessoaTocou()
    }

    internal companion object {
        private const val MUITAS_FOTOS = 3000
        private const val MAX_ROLADAS = 60

        /** Janelas do Android que aparecem entre o aplicativo que pediu a foto e as fotos. */
        private val ENTRE_OS_DOIS = Regex("photopicker|providers\\.media|documentsui|intentresolver|permissioncontroller|systemui|inputmethod|^android$")
        val SO_OLHAM = setOf("ver_tela", "olhar", "procurar_contato", "procurar_arquivos", "esperar", "esperar_pessoa", "lembrar", "ver_rotina", "ler_lista", "ver_notificacoes", "ver_atendente")
        private val DA_AULA = setOf("ensinar_rotina", "ver_rotina")
        private val SEM_TELA = setOf("ver_atendente", "preparar_atendente", "deixar_recado", "ler_lista", "ver_notificacoes", "responder_notificacao", "quando_acontecer", "procurar_contato", "procurar_arquivos", "apagar_arquivos", "ajustar", "olhar", "lembrar", "sair_de_cena", "ensinar_rotina", "ver_rotina", "agendar", "agendados")
    }
}
