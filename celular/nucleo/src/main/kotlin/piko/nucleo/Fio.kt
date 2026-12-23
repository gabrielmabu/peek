package piko.nucleo

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import java.security.MessageDigest
import java.util.concurrent.Executors
import kotlin.concurrent.thread

private const val ESPERA = 50 // segundos que uma busca fica aberta na ponte
private const val PRAZO_DA_BUSCA = 75_000 // no plano grátis, a ponte dorme e leva até um minuto para acordar
private const val PRAZO_DA_ENTREGA = 20_000

/** Como está o caminho até a ponte. */
enum class Linha { DESLIGADA, PROCURANDO, LIGADA, SEM_PONTE }

/** A chave que a pessoa cola no Claude sai do segredo do celular, e com ela ninguém descobre o segredo. A ponte faz a mesma conta. */
fun chaveDoClaude(segredo: String): String =
    MessageDigest.getInstance("SHA-256").digest("claude:$segredo".toByteArray()).joinToString("") { "%02x".format(it) }.take(32)

/**
 * O fio entre o celular e a ponte. Um celular não tem endereço na internet: é ele que pergunta à ponte se o Claude pediu algo. Uma linha de
 * execução busca, outra faz, um pedido por vez e na ordem. O que se perde no ar vai de novo, e nada roda duas vezes.
 *
 * `atender` faz o pedido, sabendo quantos segundos ainda há; `perdido` avisa que ninguém recebeu, ou não espera mais, uma resposta.
 */
class Fio(
    private val ponte: String,
    private val segredo: String,
    private val atender: (corpo: JsonObject, segundos: Double) -> JsonObject,
    private val perdido: () -> Unit = {},
    private val aoMudar: (Linha, claudeVeio: Boolean) -> Unit = { _, _ -> },
    private val pausas: List<Long> = listOf(1000, 2000, 5000, 10_000, 30_000),
) {
    private val fila = Executors.newSingleThreadExecutor { Thread(it, "conector").apply { isDaemon = true } }
    private val emMaos = linkedSetOf<String>() // peguei, e ainda não devolvi
    private val conhecidos = ArrayDeque<String>() // os últimos que peguei
    private var claudeVeio = false
    private var linha = Linha.DESLIGADA

    @Volatile
    private var vez = 0 // cada busca sabe se ainda é a que vale
    private var rede: Rede? = null

    @Synchronized
    fun ligar() {
        if (linha != Linha.DESLIGADA) return
        val minha = ++vez
        val nova = Rede().also { rede = it }
        mudar(Linha.PROCURANDO)
        thread(name = "fio", isDaemon = true) { buscar(minha, nova) }
    }

    /** Para de buscar. O pedido que já está rodando termina e é entregue; os que estavam na fila voltam sem fazer. */
    @Synchronized
    fun desligar() {
        if (linha == Linha.DESLIGADA) return
        vez++
        rede?.let { r -> thread(name = "fio-corta", isDaemon = true) { r.cortar() } } // desligar uma linha conta como usar a rede
        mudar(Linha.DESLIGADA)
    }

    private fun mudar(nova: Linha, veio: Boolean = claudeVeio) {
        if (nova == linha && veio == claudeVeio) return
        linha = nova
        claudeVeio = veio
        aoMudar(nova, veio)
    }

    private fun buscar(minha: Int, rede: Rede) {
        var falhas = 0
        var achei = false // antes de esperar por um pedido, confere que a ponte está lá
        while (vez == minha) {
            try {
                val veio = trocar(rede, if (achei) ESPERA else 0, PRAZO_DA_BUSCA)
                achei = true
                falhas = 0
                synchronized(this) {
                    if (vez != minha) return
                    mudar(Linha.LIGADA, claudeVeio || veio["claude"]?.jsonPrimitive?.boolean == true)
                    receber(minha, veio)
                }
            } catch (_: RuntimeException) {
                achei = false
                synchronized(this) { if (vez == minha) mudar(if (falhas > 1) Linha.SEM_PONTE else Linha.PROCURANDO) }
                pausar(pausas[minOf(falhas++, pausas.lastIndex)]) { vez == minha }
            }
        }
    }

    private fun receber(minha: Int, veio: JsonObject) {
        for (pedido in (veio["pedidos"] as? JsonArray).orEmpty().map { it.jsonObject }) {
            val numero = pedido.getValue("numero").jsonPrimitive.content
            if (numero in conhecidos) continue
            conhecidos += numero
            if (conhecidos.size > 100) conhecidos.removeFirst()
            emMaos += numero
            val ate = agora() + (pedido.getValue("segundos").jsonPrimitive.double * 1000).toLong()
            fila.execute { fazer(minha, numero, pedido.getValue("corpo").jsonObject, ate) }
        }
        largar((veio["sumiram"] as? JsonArray).orEmpty().map { it.jsonPrimitive.content })
    }

    /** O Claude não espera mais por estes. */
    private fun largar(numeros: List<String>) {
        if (emMaos.removeAll(numeros.toSet())) perdido()
    }

    private fun fazer(minha: Int, numero: String, corpo: JsonObject, ate: Long) {
        if (!espera(numero)) return
        val resposta = atender(corpo, if (vez == minha) (ate - agora()) / 1000.0 else 0.0)
        val linha = Rede()
        var falhas = 0
        while (espera(numero) && agora() < ate) {
            try {
                val veio = trocar(linha, 0, PRAZO_DA_ENTREGA, numero to resposta)
                synchronized(this) {
                    emMaos -= numero
                    if ((veio["sumiram"] as? JsonArray).orEmpty().contains(JsonPrimitive(numero))) perdido()
                }
                return
            } catch (_: RuntimeException) {
                pausar(pausas[minOf(falhas++, pausas.lastIndex)]) { agora() < ate }
            }
        }
        synchronized(this) { largar(listOf(numero)) }
    }

    @Synchronized
    private fun espera(numero: String) = numero in emMaos

    private fun trocar(rede: Rede, espera: Int, prazo: Int, pronta: Pair<String, JsonObject>? = null): JsonObject {
        val corpo = synchronized(this) {
            buildJsonObject {
                put("espera", espera)
                put("claude", claudeVeio)
                putJsonArray("tenho") { emMaos.forEach { add(it) } }
                putJsonArray("respostas") { pronta?.let { (numero, resposta) -> addJsonObject { put("numero", numero); put("corpo", resposta) } } }
            }
        }
        return rede.pedir("$ponte/celular", mapOf("authorization" to "Bearer $segredo"), corpo, prazo)
    }

    private fun agora() = System.nanoTime() / 1_000_000

    private fun pausar(ms: Long, ainda: () -> Boolean) {
        val ate = agora() + ms
        while (agora() < ate && ainda()) Thread.sleep(minOf(100, ms))
    }
}
