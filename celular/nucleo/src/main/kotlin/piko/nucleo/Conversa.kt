package piko.nucleo

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlin.concurrent.thread

/** O que a pessoa vê e ouve enquanto o Piko trabalha. Chamado de outra linha de execução. */
interface Presenca {
    fun comecou()

    fun passo(texto: String)

    fun dizer(frase: String)

    /** Acabou. Com `esperaResposta`, ele fez uma pergunta e o microfone deve abrir de novo. */
    fun terminou(esperaResposta: Boolean)
}

/** Recebe o que a pessoa falou ou escreveu e escolhe o caminho: parar, comando pronto, recado no meio do trabalho ou IA. */
class Conversa(
    private val celular: Aparelho,
    pessoa: Pessoa,
    private val memoria: Memoria,
    private val presenca: Presenca,
    private val criarCerebro: () -> Cerebro?,
) {
    private val ferramentas = Ferramentas(celular, pessoa, memoria)
    private var agente: Agente? = null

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
                thread(name = "piko") {
                    val resposta = try {
                        atender(texto)
                    } finally {
                        trabalhando = false
                    }
                    presenca.terminou(pergunta(resposta))
                }
            }
            mandouParar(texto) -> parar()
            else -> agente?.acrescentar(texto)
        }
    }

    fun parar() {
        agente?.cancelar()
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
        ferramentas.novoPedido(pedido)
        val saida = ferramentas.usar(pronto.ferramenta, pronto.dados)
        if (!saida.erro) return dizer(pronto.fala)
        return dizer("Não deu: ${Json.parseToJsonElement(saida.texto).jsonObject["erro"]?.jsonPrimitive?.content ?: saida.texto}.")
    }

    private fun pensar(pedido: String): String {
        val quem = agente ?: criarCerebro()?.let { Agente(it, ferramentas, memoria, presenca::dizer, presenca::passo) }
            ?: return dizer("Falta a chave da inteligência artificial. Abra o Piko e cole a sua.")
        agente = quem
        presenca.passo("Pensando")
        return quem.conversar(pedido)
    }

    private fun dizer(texto: String): String {
        if (texto.isNotEmpty()) presenca.dizer(texto)
        return texto
    }
}
