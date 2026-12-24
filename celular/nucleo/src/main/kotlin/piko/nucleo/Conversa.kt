package piko.nucleo

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlin.concurrent.thread

/** O que a pessoa vê e ouve enquanto o Piko trabalha. Chamado de outra linha de execução. */
interface Presenca {
    fun comecou()

    fun passo(texto: String)

    fun dizer(frase: String)

    /** Fala, e deixa a pergunta à vista até a pessoa responder: o trabalho está parado esperando por ela. */
    fun perguntar(frase: String)

    /** Acabou. Com `esperaResposta`, ele fez uma pergunta e o microfone deve abrir de novo. */
    fun terminou(esperaResposta: Boolean)

    /** A pessoa está ensinando `nome`, e estes são os passos até aqui. Vazio quando a aula acabou. */
    fun aprendendo(nome: String, passos: List<String>) = Unit

    /** Ela dita os passos ao Claude: aqui fica só a lista, sem perguntar nada nem abrir o microfone. */
    fun anotando() = Unit

    /** Outro aplicativo está com o microfone aberto, como o Claude no modo de voz. */
    fun outroOuve() = false
}

/**
 * Recebe o que a pessoa falou ou escreveu e escolhe o caminho: parar, comando pronto, recado no meio do trabalho ou IA. Quando quem pensa
 * é o Claude do plano dela, `levar` entrega o pedido a ele: devolve vazio se ele vai fazer, ou o que dizer a ela. Sem o plano, devolve null.
 */
class Conversa(
    private val celular: Aparelho,
    pessoa: Pessoa,
    private val memoria: Memoria,
    private val presenca: Presenca,
    private val relator: Relator = Relator(),
    private val levar: (pedido: String) -> String? = { null },
    parado: Long = 45_000,
    chegada: Long = 120_000,
    bloqueado: () -> Boolean = { false },
    private val criarCerebro: () -> Cerebro?,
) {
    private val ouvida = object : Pessoa by pessoa {
        override fun autorizar(cartao: Cartao, segundos: Long) =
            pessoa.autorizar(cartao, minOf(segundos, conector.resta())).also { relator.perguntou(cartao, it) }

        override fun avisar(cartao: Cartao, segundos: Long) = pessoa.avisar(cartao, segundos).also { relator.avisou(cartao, it) }

        override fun esperar(recado: String, segundos: Long, pronto: () -> Boolean) = pessoa.esperar(recado, minOf(segundos, conector.resta()), pronto)
    }
    private val ferramentas = Ferramentas(celular, ouvida, memoria)
    private var agente: Agente? = null

    /** Por onde o Claude da pessoa usa o celular. */
    val conector: Conector = Conector(
        this, ferramentas, memoria, ouvida, presenca, relator, parado = parado, chegada = chegada,
        ocupar = { if (trabalhando) false else true.also { trabalhando = true } },
        liberar = { sobra ->
            trabalhando = false
            presenca.terminou(false)
            ouvir(sobra) // ela falou quando ele já tinha acabado
        },
        bloqueado = bloqueado,
    )

    init {
        ferramentas.aoEnsinar = { ferramentas.ensino.let { presenca.aprendendo(it?.nome.orEmpty(), it?.lista.orEmpty()) } }
        ferramentas.aoFazer = { nome, dados, saida, ms -> relator.fez(nome, dados, saida, ms, ferramentas.vista()) }
    }

    private var depois: Ordem? = null // dita no meio de um passo, vale quando ele acabar

    @Volatile
    var trabalhando = false
        private set

    @Synchronized
    fun ouvir(falado: String) {
        val texto = ouvirPix(falado)
        when {
            texto.isBlank() -> Unit
            !trabalhando -> {
                trabalhando = true
                conector.falaLa = false
                presenca.comecou()
                relator.comecou(texto)
                thread(name = "piko") {
                    var resposta: String? = ""
                    try {
                        resposta = atender(texto)
                    } finally {
                        if (resposta != null) {
                            if (!pergunta(resposta)) ferramentas.terminou()
                            relator.acabou(ferramentas.vista())
                            trabalhando = false
                        }
                    }
                    resposta?.let { presenca.terminou(pergunta(it) || it.isNotEmpty() && ferramentas.ensino != null) }
                }
            }
            else -> {
                relator.ouviu(texto)
                val ordem = if (ferramentas.ensino == null) null else ordemDaAula(texto)
                when {
                    ordem != null && (conector.perguntando || conector.anotando) -> conector.ouvir(texto)
                    ordem != null && ordem != Ordem.CANCELA -> depois = ordem
                    mandouParar(texto) -> parar()
                    conector.aberto -> conector.ouvir(texto)
                    else -> {
                        ferramentas.ensino?.ouviu(texto)
                        agente?.acrescentar(texto)
                    }
                }
            }
        }
    }

    /** Chegou a hora de uma mensagem agendada. Devolve false se estou no meio de outra coisa. `fim` recebe o que foi dito. */
    @Synchronized
    fun mandarAgendada(qual: Agendado, fim: (String) -> Unit): Boolean {
        if (trabalhando) return false
        trabalhando = true
        conector.falaLa = false
        presenca.comecou()
        relator.comecou("Agendado: ${qual.resumo()}")
        thread(name = "agendada") {
            val fala = try {
                ferramentas.mandarAgendada(qual)
            } catch (erro: RuntimeException) {
                "Não mandei a mensagem agendada para ${qual.para}: ${erro.message ?: "algo deu errado"}."
            }
            dizer(fala)
            relator.acabou(ferramentas.vista())
            trabalhando = false
            fim(fala)
            presenca.terminou(false)
        }
        return true
    }

    /** O pedido que acabou fez algo na tela? */
    val agiu get() = ferramentas.agiu

    /** Algo rápido na tela que não é um pedido dela. Devolve null se estou no meio de outra coisa. */
    fun <T> naVez(faz: () -> T): T? {
        synchronized(this) {
            if (trabalhando) return null
            trabalhando = true
        }
        return try {
            faz()
        } finally {
            trabalhando = false
        }
    }

    fun parar() {
        agente?.cancelar()
        conector.parar()
    }

    /** A pessoa trocou a chave ou a IA: a próxima conversa começa do zero. */
    fun trocarCerebro() {
        parar()
        agente = null
    }

    /** Devolve o que foi dito, ou null se passou o pedido ao Claude: aí quem fecha é o conector. */
    private fun atender(texto: String): String? = try {
        depois = null
        val ordem = if (ferramentas.ensino == null) null else ordemDaAula(texto)
        val rotina = querEnsinar(texto)
        when {
            ordem != null -> cumprir(ordem)
            rotina != null -> {
                ferramentas.ensinar(rotina)
                dizer(PRIMEIRO_PASSO)
            }
            else -> {
                ferramentas.ensino?.ouviu(texto)
                val pronto = interpretar(texto, celular.aplicativos())
                (if (pronto != null) fazer(texto, pronto) else pensar(texto))?.let(::fecharPasso)
            }
        }
    } catch (erro: Exception) {
        dizer("Não consegui: ${erro.message ?: "algo deu errado"}.")
    }

    /** Na aula, o que foi feito vira passo, e quem pede o próximo sou eu. */
    private fun fecharPasso(resposta: String): String {
        val aula = ferramentas.ensino ?: return resposta
        val virou = aula.fechar(pergunta(resposta) && resposta.isNotEmpty())
        ferramentas.aoEnsinar()
        depois?.let { return cumprir(it) }
        return if (virou && resposta.isNotEmpty()) dizer(E_AGORA) else resposta
    }

    private fun cumprir(ordem: Ordem): String = when (ordem) {
        Ordem.APAGA -> dizer(apagarPasso(ferramentas))
        else -> dizer(ferramentas.pararDeEnsinar(guardando = ordem == Ordem.ACABOU))
    }

    private fun fazer(pedido: String, pronto: Rapido): String? {
        if (pronto.ferramenta.isEmpty()) return dizer(pronto.fala)
        PASSOS[pronto.ferramenta]?.let(presenca::passo)
        if (pronto.ferramenta == "abrir_app" && ferramentas.darLugar((pronto.dados.getValue("nome") as JsonPrimitive).content)) {
            relator.disse("Me desliguei para o banco abrir.") // em voz alta não: a voz se desliga comigo
            return ""
        }
        ferramentas.novoPedido(pedido)
        val saida = ferramentas.usar(pronto.ferramenta, pronto.dados)
        if (!saida.erro) return dizer(pronto.fala)
        val motivo = Json.parseToJsonElement(saida.texto).jsonObject["erro"]?.jsonPrimitive?.content ?: saida.texto
        // Não deu do jeito simples: com a IA talvez dê. Se foi a pessoa que não quis, acabou.
        return if ("a pessoa não" in motivo || quemPensa() == null) dizer("Não deu: $motivo.") else pensar(pedido)
    }

    private fun quemPensa(): Agente? = agente ?: criarCerebro()?.let { Agente(it, ferramentas, memoria, ::falar, presenca::passo) }?.also { agente = it }

    private fun pensar(pedido: String): String? {
        val quem = quemPensa() ?: return passarAdiante(pedido)
        presenca.passo("Pensando")
        return quem.conversar(pedido)
    }

    /** O conector abre antes, para o Claude já encontrar o pedido quando chegar. */
    private fun passarAdiante(pedido: String): String? {
        presenca.passo("Chamando o Claude")
        conector.esperar(pedido)
        val fala = try {
            if (conector.jaVem()) "" else levar(pedido) ?: "Falta a chave da inteligência artificial. Abra o Piko e cole a sua."
        } catch (erro: RuntimeException) {
            "Não consegui chamar o Claude: ${erro.message ?: "algo deu errado"}."
        }
        return if (fala.isEmpty() || !conector.deixar()) null else dizer(fala)
    }

    private fun falar(frase: String) {
        relator.disse(frase)
        presenca.dizer(frase)
    }

    private fun dizer(texto: String): String {
        if (texto.isNotEmpty()) falar(texto)
        return texto
    }
}

/** Tira o último passo da aula e devolve o que dizer. */
internal fun apagarPasso(ferramentas: Ferramentas): String {
    val era = ferramentas.ensino?.apagarUltimo()
    ferramentas.aoEnsinar()
    return if (era == null) "Ainda não há passo para apagar. $E_AGORA" else "Apaguei: ${era.trimEnd('.')}. $E_AGORA"
}
