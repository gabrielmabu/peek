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
}

/**
 * Recebe o que a pessoa falou ou escreveu e escolhe o caminho: parar, comando pronto, recado no meio do trabalho ou IA. Quando quem pensa
 * é o Claude do plano dela, `levar` entrega o pedido a ele e devolve o que dizer; sem isso, devolve null.
 */
class Conversa(
    private val celular: Aparelho,
    pessoa: Pessoa,
    private val memoria: Memoria,
    private val presenca: Presenca,
    private val relator: Relator = Relator(),
    private val levar: (pedido: String) -> String? = { null },
    parado: Long = 45_000,
    private val criarCerebro: () -> Cerebro?,
) {
    private val ouvida = object : Pessoa by pessoa {
        override fun autorizar(cartao: Cartao, segundos: Long) =
            pessoa.autorizar(cartao, minOf(segundos, conector.resta())).also { relator.perguntou(cartao, it) }

        override fun esperar(recado: String, segundos: Long, pronto: () -> Boolean) = pessoa.esperar(recado, minOf(segundos, conector.resta()), pronto)
    }
    private val ferramentas = Ferramentas(celular, ouvida, memoria)
    private var agente: Agente? = null

    /** Por onde o Claude da pessoa usa o celular. */
    val conector: Conector = Conector(
        this, ferramentas, memoria, ouvida, presenca, relator, parado = parado,
        ocupar = { if (trabalhando) false else true.also { trabalhando = true } },
        liberar = { sobra ->
            trabalhando = false
            presenca.terminou(false)
            ouvir(sobra) // ela falou quando ele já tinha acabado
        },
    )

    init {
        ferramentas.aoFazer = { nome, dados, saida, ms -> relator.fez(nome, dados, saida, ms, ferramentas.vista()) }
    }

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
                presenca.comecou()
                relator.comecou(texto)
                thread(name = "piko") {
                    val resposta = try {
                        atender(texto)
                    } finally {
                        relator.acabou(ferramentas.vista())
                        trabalhando = false
                    }
                    presenca.terminou(pergunta(resposta))
                }
            }
            else -> {
                relator.ouviu(texto)
                if (mandouParar(texto)) parar() else if (conector.aberto) conector.ouvir(texto) else agente?.acrescentar(texto)
            }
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

    private fun atender(texto: String): String = try {
        val pronto = interpretar(texto, celular.aplicativos())
        if (pronto != null) fazer(texto, pronto) else pensar(texto)
    } catch (erro: Exception) {
        dizer("Não consegui: ${erro.message ?: "algo deu errado"}.")
    }

    private fun fazer(pedido: String, pronto: Rapido): String {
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

    private fun pensar(pedido: String): String {
        val quem = quemPensa() ?: return dizer(levar(pedido) ?: "Falta a chave da inteligência artificial. Abra o Piko e cole a sua.")
        presenca.passo("Pensando")
        return quem.conversar(pedido)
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
