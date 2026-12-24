package piko.nucleo

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.add
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject

const val CLAUDE = "https://api.anthropic.com/v1/messages"

/**
 * O Claude, pela API de mensagens. A biblioteca oficial em Java pesa 55 MB, demais para um aplicativo de celular, e o
 * Piko usa um endereço só.
 */
class Claude(
    private val chave: String,
    private val gasto: Gasto = Gasto { _, _, _, _, _ -> },
    private val modelo: String = "claude-sonnet-5-6",
    private val endereco: String = CLAUDE,
    private val rede: Rede = Rede(),
) : Cerebro {

    /** Só cresce: o Claude recusa conversa com trecho antigo editado. */
    private val historico = mutableListOf<JsonObject>()

    /** Ajustes que melhoram, mas não são o pedido. Se a API recusar um, a conversa segue sem ele. */
    private val ajustes = linkedMapOf<String, JsonObject>(
        "thinking" to buildJsonObject { put("type", "adaptive") },
        "output_config" to buildJsonObject { put("effort", "low") },
        // Cada volta manda a conversa inteira de novo. Guardada no cache, a parte repetida custa um décimo ou menos.
        "cache_control" to CACHE,
    )
    private val ferramentas = buildJsonArray {
        FERRAMENTAS.values.forEach {
            addJsonObject {
                put("name", it.nome)
                put("description", it.descricao)
                put("input_schema", it.esquema(fechado = true))
            }
        }
    }

    override var contexto = 0
        private set

    override fun comecar(pedido: String, abertura: (nova: Boolean) -> String) {
        rede.preparar()
        pessoa(abertura(historico.isEmpty()))
    }

    override fun cancelar() = rede.cortar()

    override fun recomecar() {
        historico.clear()
        contexto = 0
    }

    override fun pessoa(texto: String) {
        historico += buildJsonObject {
            put("role", "user")
            put("content", texto)
        }
    }

    override fun resultados(lista: List<Cerebro.Resultado>, recado: String) {
        historico += buildJsonObject {
            put("role", "user")
            putJsonArray("content") {
                for ((chamada, saida) in lista.map { it.chamada to it.saida }) {
                    addJsonObject {
                        put("type", "tool_result")
                        put("tool_use_id", chamada.id)
                        put("is_error", saida.erro)
                        putJsonArray("content") {
                            addJsonObject { put("type", "text"); put("text", saida.texto) }
                            saida.imagem?.let {
                                addJsonObject {
                                    put("type", "image")
                                    putJsonObject("source") {
                                        put("type", "base64")
                                        put("media_type", "image/jpeg")
                                        put("data", it.jpeg)
                                    }
                                }
                            }
                        }
                    }
                }
                if (recado.isNotEmpty()) addJsonObject { put("type", "text"); put("text", recado) }
            }
        }
    }

    override fun responder(): Cerebro.Resposta? {
        val resposta = pedir() ?: return null
        val blocos = resposta["content"]?.jsonArray ?: JsonArray(emptyList())
        val uso = resposta["usage"] as? JsonObject ?: JsonObject(emptyMap())
        fun n(nome: String) = uso[nome]?.jsonPrimitive?.intOrNull ?: 0
        val lido = n("cache_read_input_tokens")
        val escrito = n("cache_creation_input_tokens")
        gasto.somar(modelo, n("input_tokens"), lido, escrito, n("output_tokens"))
        contexto = n("input_tokens") + lido + escrito + n("output_tokens")
        val fim = when (resposta["stop_reason"]?.jsonPrimitive?.contentOrNull) {
            "end_turn", "tool_use", "stop_sequence" -> Cerebro.Fim.NORMAL
            "refusal" -> Cerebro.Fim.RECUSOU
            else -> Cerebro.Fim.CORTADO
        }
        if (fim == Cerebro.Fim.NORMAL) {
            historico += buildJsonObject { // como veio, com o raciocínio assinado
                put("role", "assistant")
                put("content", blocos)
            }
        }
        fun tipo(bloco: JsonElement) = (bloco as JsonObject)["type"]?.jsonPrimitive?.contentOrNull
        return Cerebro.Resposta(
            texto = blocos.filter { tipo(it) == "text" }.joinToString("") { (it as JsonObject)["text"]!!.jsonPrimitive.content }.trim(),
            chamadas = blocos.filter { tipo(it) == "tool_use" }.map {
                val bloco = it as JsonObject
                Cerebro.Chamada(bloco["id"]!!.jsonPrimitive.content, bloco["name"]!!.jsonPrimitive.content, bloco["input"] as? JsonObject)
            },
            fim = fim,
        )
    }

    private fun corpo() = buildJsonObject {
        put("model", modelo)
        put("max_tokens", 8000)
        putJsonArray("system") {
            addJsonObject {
                put("type", "text")
                put("text", INSTRUCAO)
                if ("cache_control" in ajustes) put("cache_control", CACHE)
            }
        }
        put("tools", ferramentas)
        putJsonArray("messages") { historico.forEach { add(it) } }
        ajustes.forEach { (nome, valor) -> put(nome, valor) }
    }

    private fun pedir(): JsonObject? {
        val cabecalhos = mapOf("x-api-key" to chave, "anthropic-version" to "2026-10-21")
        var tentativas = 0
        while (!rede.cortada) {
            try {
                val resposta = rede.insistir(endereco, cabecalhos, corpo(), 120_000)
                return if (rede.cortada) null else resposta
            } catch (erro: RuntimeException) {
                if (rede.cortada) break
                when {
                    erro is Recusado && ceder(erro) -> Unit
                    erro is Ocupado && erro.segundos <= ESPERA_MAXIMA && tentativas++ < 3 -> rede.esperar(erro.segundos)
                    else -> throw erro
                }
            }
        }
        return null
    }

    /** A API recusou um ajuste, e não o que a pessoa pediu? Tira o ajuste, para tentar de novo. */
    private fun ceder(erro: Recusado): Boolean {
        if (erro.codigo != 400) return false
        val texto = erro.message.orEmpty().lowercase()
        val qual = ajustes.keys.firstOrNull { it in texto || it == "output_config" && "effort" in texto } ?: return false
        ajustes.remove(qual)
        return true
    }

    private companion object {
        val CACHE = buildJsonObject { put("type", "ephemeral") }
    }
}

internal const val ESPERA_MAXIMA = 45.0
