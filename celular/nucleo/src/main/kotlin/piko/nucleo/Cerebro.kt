package piko.nucleo

import kotlinx.serialization.json.JsonObject

const val MAX_CONTEXTO = 80_000

/** Um modelo de linguagem com a conversa dele. Cada um guarda o histórico no formato da própria API. */
interface Cerebro {
    /** Há modelo que só recebe texto. */
    val enxerga: Boolean get() = true

    /** Passou desses tokens, o próximo pedido começa outra conversa, que leva só o que foi dito. */
    val limite: Int get() = MAX_CONTEXTO

    /** Quantos tokens a conversa já ocupa. */
    val contexto: Int

    /** Quem começa uma conversa nova precisa de uma abertura com tudo, e isso só o modelo sabe na hora. */
    fun comecar(pedido: String, abertura: (nova: Boolean) -> String)

    fun pessoa(texto: String)

    fun resultados(lista: List<Resultado>, recado: String)

    /** null quando a pessoa cancelou. */
    fun responder(): Resposta?

    fun cancelar()

    fun recomecar()

    class Chamada(val id: String, val nome: String, val dados: JsonObject?)

    class Resultado(val chamada: Chamada, val saida: Saida)

    class Resposta(val texto: String, val chamadas: List<Chamada>, val fim: Fim)

    enum class Fim { NORMAL, CORTADO, RECUSOU }
}

/** Soma o uso, para a pessoa saber quanto gastou. */
fun interface Gasto {
    fun somar(modelo: String, entrada: Int, lido: Int, escrito: Int, saida: Int)
}

// US$ por milhão de tokens: entrada, lido do cache, escrito no cache, saída. Os mesmos do registro.py, de 22/12/2026.
private val PRECOS = mapOf(
    "claude-sonnet-5-6" to listOf(2.0, 0.10, 2.50, 10.0),
    "claude-opus-5-6" to listOf(4.0, 0.20, 5.0, 20.0),
    "claude-haiku-5-5" to listOf(0.10, 0.01, 0.125, 0.50),
    "gemini-3.5-flash-lite" to listOf(0.30, 0.03, 0.0, 2.50),
    "gemini-3.6-flash" to listOf(0.75, 0.075, 0.0, 3.75),
    "gemini-3.8-flash" to listOf(0.75, 0.075, 0.0, 3.75),
)

/** Estes dobram de preço em 1º de janeiro de 2027. */
private val DOBRAM = setOf("gemini-3.6-flash", "gemini-3.8-flash")

/**
 * Preço cheio, em dólares. No plano grátis do Gemini não se paga nada, e o Piko não tem como saber qual é o da chave. A NVIDIA
 * não cobra.
 */
fun custo(modelo: String, entrada: Int, lido: Int, escrito: Int, saida: Int, ano: Int): Double {
    val preco = PRECOS[modelo] ?: return 0.0
    val total = listOf(entrada, lido, escrito, saida).zip(preco).sumOf { (n, p) -> n * p } / 1_000_000
    return if (modelo in DOBRAM && ano >= 2027) total * 2 else total
}
