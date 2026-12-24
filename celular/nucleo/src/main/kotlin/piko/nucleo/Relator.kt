package piko.nucleo

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale

private const val MAX_RELATO = 9000
private val NUMERO_COMPRIDO = Regex("\\d(?:[\\s.()/+-]{0,2}\\d){8,}") // telefone, documento, cartão

/** O registro serve para conferir e melhorar. O número inteiro de um documento não ajuda em nada nisso. */
internal fun discreto(texto: String) = NUMERO_COMPRIDO.replace(numaLinha(texto)) { "…" + it.value.filter(Char::isDigit).takeLast(4) }

/**
 * Escreve o que aconteceu em cada pedido: o que a pessoa disse, cada passo e o resultado, os cartões, a resposta, o tempo
 * e o gasto. É texto comum, para a pessoa ler e mandar para quem quiser. Do celular ele não sai sozinho.
 */
class Relator(
    private val gasto: Gasto = Gasto { _, _, _, _, _ -> },
    private val dolar: () -> Double = { DOLAR },
    private val agora: () -> LocalDateTime = LocalDateTime::now,
    private val relogio: () -> Long = { System.nanoTime() / 1_000_000 },
    private val guardar: (String) -> Unit = {},
) : Gasto {
    private val linhas = mutableListOf<String>()
    private var quando = ""
    private var inicio = 0L
    private var passos = 0
    private var telaEscrita = ""
    private var modelo = ""
    private var chamadas = 0
    private var lidos = 0
    private var repetidos = 0
    private var escritos = 0
    private var dolares = 0.0

    /** Sem o `pedido`: ele foi feito ao Claude, do outro lado do conector, e eu não o ouvi. */
    @Synchronized
    fun comecou(pedido: String = "") {
        linhas.clear()
        quando = agora().format(DateTimeFormatter.ofPattern("dd/MM HH:mm"))
        inicio = relogio()
        passos = 0
        telaEscrita = ""
        modelo = ""
        chamadas = 0
        lidos = 0
        repetidos = 0
        escritos = 0
        dolares = 0.0
        if (pedido.isEmpty()) linhas += "Pedido feito no Claude" else ouviu(pedido)
    }

    @Synchronized
    fun ouviu(texto: String) {
        linhas += "Você: ${discreto(texto)}"
    }

    /** A fala chega frase por frase. */
    @Synchronized
    fun disse(texto: String) {
        val continua = linhas.lastOrNull()?.startsWith("Piko: ") == true
        if (continua) linhas[linhas.lastIndex] += " ${discreto(texto)}" else linhas += "Piko: ${discreto(texto)}"
    }

    @Synchronized
    fun naoEnviei(porque: String) {
        linhas += "   No Claude: $porque"
    }

    @Synchronized
    fun perguntou(cartao: Cartao, resposta: Resposta) {
        linhas += "Cartão “${cartao.titulo}” ${detalhes(cartao)}. Resposta: ${resposta.name.lowercase()}"
    }

    @Synchronized
    fun avisou(cartao: Cartao, foi: Boolean) {
        linhas += "${if (foi) "Mandei sem perguntar" else "Ia mandar sem perguntar, e não fui"}. ${detalhes(cartao)}"
    }

    private fun detalhes(cartao: Cartao) = discreto(cartao.detalhes.joinToString(", ") { (nome, valor) -> "$nome: ${cortar(valor, 80)}" })

    /** `tela` é o que ele via. Só entra quando algo não deu certo: é aí que ela explica. */
    @Synchronized
    fun fez(nome: String, dados: JsonObject, saida: Saida, ms: Long, tela: List<String>) {
        val com = dados.values.joinToString(", ") { v ->
            (v as? JsonArray)?.joinToString(" ") { (it as JsonPrimitive).content } ?: (v as? JsonPrimitive)?.content.orEmpty().takeIf { it != "false" }.orEmpty()
        }.split(", ").filter { it.isNotEmpty() }.joinToString(", ")
        val resposta = runCatching { Json.parseToJsonElement(saida.texto).jsonObject }.getOrNull()
        fun campo(qual: String) = (resposta?.get(qual) as? JsonPrimitive)?.content
        val resultado = if (saida.erro) "NÃO DEU: ${campo("erro") ?: saida.texto}" else campo("feito") ?: "certo"
        linhas += "${++passos}. $nome ${discreto(cortar(com, 160))} → ${discreto(cortar(resultado, 300))} (${segundos(ms)})"
        if (saida.erro) escreverTela(tela)
    }

    private fun escreverTela(tela: List<String>) {
        val texto = discreto(cortar(tela.joinToString(" | "), 1800))
        if (texto.isEmpty() || texto == telaEscrita) return
        telaEscrita = texto
        linhas += "   Na tela: $texto"
    }

    @Synchronized
    override fun somar(modelo: String, entrada: Int, lido: Int, escrito: Int, saida: Int) {
        gasto.somar(modelo, entrada, lido, escrito, saida)
        this.modelo = modelo
        chamadas++
        lidos += entrada + lido + escrito
        repetidos += lido
        escritos += saida
        dolares += custo(modelo, entrada, lido, escrito, saida, agora().year)
    }

    /** `tela` é a que ficou: quando ele desiste ou pergunta, é ela que mostra por quê. */
    @Synchronized
    fun acabou(tela: List<String>) {
        if (passos > 0) escreverTela(tela)
        val cabeca = "$quando, ${segundos(relogio() - inicio)}"
        if (chamadas > 0) {
            linhas += "IA: $modelo, $chamadas ${if (chamadas == 1) "chamada" else "chamadas"}, $lidos lidos ($repetidos repetidos), $escritos escritos, " +
                gastoEmReais(dolares, dolar())
        }
        guardar("$cabeca\n${linhas.joinToString("\n")}".take(MAX_RELATO))
        linhas.clear()
    }

    private fun segundos(ms: Long) = "${"%.1f".format(Locale.ROOT, ms / 1000.0).replace('.', ',')} s"
}
