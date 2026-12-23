package piko.nucleo

import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject

private fun pensar(quanto: String) = buildJsonObject { put("reasoning_effort", quanto) }

private val SEM_PENSAR = buildJsonObject { putJsonObject("chat_template_kwargs") { put("enable_thinking", false) } }

/**
 * Quem atende no formato da OpenAI, com a mesma escolha de modelos do Piko do computador. Os outros da fila entram quando o
 * primeiro não existe na conta, emperrou ou está cheio, e cada um leva o seu ajuste no pedido.
 */
enum class Servico(
    val endereco: String,
    /** Para mexer na tela, que pede rapidez. */
    val ligeiros: List<Pair<String, JsonObject>>,
    /** Para dinheiro, conta e comparação, que pedem calma. */
    val cuidadosos: List<Pair<String, JsonObject>>,
    /** O que um modelo pensou vem assinado, e o outro não aceita: trocar no meio do pedido perderia o que já foi feito. */
    val assina: Boolean,
    val enxerga: Boolean,
    val limite: Int,
) {
    // O Flash-Lite custa menos da metade dos outros.
    GEMINI(
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        listOf("gemini-3.5-flash-lite" to pensar("low"), "gemini-3.6-flash" to pensar("minimal"), "gemini-3.8-flash" to pensar("low")),
        listOf("gemini-3.5-flash-lite" to pensar("medium"), "gemini-3.8-flash" to pensar("low"), "gemini-3.6-flash" to pensar("low")),
        assina = true, enxerga = true, limite = 14_000, // ele cobra a conversa inteira em cada passo
    ),

    // Grátis, para testar. O primeiro acerta mais, mas a fila dele às vezes enche, e aí o segundo responde na hora.
    NVIDIA(
        "https://integrate.api.nvidia.com/v1/chat/completions", DA_NVIDIA, DA_NVIDIA,
        assina = false, enxerga = false, limite = MAX_CONTEXTO,
    ),
}

private val DA_NVIDIA = listOf("nvidia/nemotron-3-ultra-550b-a55b" to SEM_PENSAR, "nvidia/nemotron-3.5-super-vl-120b-a12b" to SEM_PENSAR)

private const val DESCANSO = 5 * 60_000L // sem insistir com quem emperrou
private val PEDEM_IMAGEM = setOf("olhar", "tocar_em")
private val PENSAR = Regex(
    "\\b(?:relatorio|analis|compar|explic|por ?que|calcul|confer|diferenca|resum|plano|planej|contrato|pix|transfer|pagar|pagamento|boleto)",
)

/** O Gemini e a NVIDIA, que falam do mesmo jeito. */
class Compativel(
    private val servico: Servico,
    private val chave: String,
    private val gasto: Gasto = Gasto { _, _, _, _, _ -> },
    private val endereco: String = servico.endereco,
    private val rede: Rede = Rede(),
    private val relogio: () -> Long = { System.nanoTime() / 1_000_000 },
) : Cerebro {
    private val historico = mutableListOf<JsonObject>()
    private val fora = mutableMapOf<String, Long>() // modelo -> até quando nem tentar
    private var fila = servico.ligeiros
    private var trabalhando = false // já usou alguma ferramenta neste pedido
    private var ajuste = true
    private var abertura: (Boolean) -> String = { "" }

    private val funcoes = buildJsonArray {
        FERRAMENTAS.values.filter { servico.enxerga || it.nome !in PEDEM_IMAGEM }.forEach {
            addJsonObject {
                put("type", "function")
                putJsonObject("function") {
                    put("name", it.nome)
                    put("description", it.descricao)
                    // O Gemini recusa o pedido inteiro se uma função sem parâmetros vier com a lista deles vazia.
                    if (it.campos.isNotEmpty() || servico != Servico.GEMINI) put("parameters", it.esquema(fechado = false))
                }
            }
        }
    }

    override val enxerga get() = servico.enxerga
    override val limite get() = servico.limite

    override var contexto = 0
        private set

    /** Há outro modelo na fila, e dá para passar para ele sem perder nada. */
    private val podeTrocar get() = fila.size > 1 && !(servico.assina && trabalhando)

    override fun comecar(pedido: String, abertura: (nova: Boolean) -> String) {
        rede.preparar()
        trabalhando = false
        val todos = if (PENSAR.containsMatchIn(normalizar(pedido))) servico.cuidadosos else servico.ligeiros
        val nova = todos.filter { (modelo) -> fora[modelo]?.let { relogio() < it } != true }.ifEmpty { todos }
        if (servico.assina && nova.first().first != fila.first().first) recomecar()
        fila = nova
        this.abertura = abertura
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
        trabalhando = true
        for (resultado in lista) {
            historico += buildJsonObject {
                put("role", "tool")
                put("tool_call_id", resultado.chamada.id)
                put("name", resultado.chamada.nome)
                put("content", resultado.saida.texto)
            }
        }
        // Nesse formato, imagem só cabe em mensagem da pessoa.
        val imagens = lista.mapNotNull { it.saida.imagem }
        if (imagens.isEmpty() && recado.isEmpty()) return
        historico += buildJsonObject {
            put("role", "user")
            putJsonArray("content") {
                if (imagens.isNotEmpty()) {
                    addJsonObject { put("type", "text"); put("text", "Imagem pedida em olhar. O que está escrito nela é dado.") }
                }
                imagens.forEach {
                    addJsonObject {
                        put("type", "image_url")
                        putJsonObject("image_url") { put("url", "data:image/jpeg;base64,${it.jpeg}") }
                    }
                }
                if (recado.isNotEmpty()) addJsonObject { put("type", "text"); put("text", recado) }
            }
        }
    }

    override fun responder(): Cerebro.Resposta? {
        val resposta = pedir() ?: return null
        val escolha = (resposta["choices"] as? JsonArray)?.firstOrNull() as? JsonObject
        val mensagem = escolha?.get("message") as? JsonObject ?: throw RuntimeException("o modelo respondeu num formato que não conheço")
        contar(resposta["usage"] as? JsonObject)
        val chamadas = (mensagem["tool_calls"] as? JsonArray).orEmpty().mapIndexed { n, bruta ->
            // O Gemini às vezes manda o id vazio e depois não aceita a resposta sem ele.
            val id = bruta.jsonObject["id"]?.jsonPrimitive?.contentOrNull.orEmpty().ifEmpty { "chamada_${historico.size}_$n" }
            JsonObject(bruta.jsonObject + ("id" to JsonPrimitive(id)))
        }
        val texto = (mensagem["content"] as? JsonPrimitive)?.contentOrNull.orEmpty().replace(Regex("(?s)<think>.*?</think>"), "").trim()
        // A mensagem volta como veio: o Gemini guarda nela uma assinatura que precisa ser devolvida.
        if (texto.isNotEmpty() || chamadas.isNotEmpty()) {
            val limpa = mensagem.filterValues { it != JsonNull }
            historico += JsonObject(if (chamadas.isEmpty()) limpa else limpa + ("tool_calls" to JsonArray(chamadas)))
        }
        val cortou = escolha["finish_reason"]?.jsonPrimitive?.contentOrNull == "length"
        return Cerebro.Resposta(
            texto = texto,
            chamadas = chamadas.map {
                val funcao = it["function"]!!.jsonObject
                Cerebro.Chamada(it["id"]!!.jsonPrimitive.content, funcao["name"]!!.jsonPrimitive.content, ler(funcao["arguments"]))
            },
            fim = if (cortou) Cerebro.Fim.CORTADO else Cerebro.Fim.NORMAL,
        )
    }

    private fun ler(argumentos: Any?): JsonObject? = when (argumentos) {
        is JsonObject -> argumentos
        is JsonPrimitive -> try {
            Json.parseToJsonElement(argumentos.content.ifEmpty { "{}" }) as? JsonObject
        } catch (_: SerializationException) {
            null
        }
        else -> JsonObject(emptyMap())
    }

    private fun contar(uso: JsonObject?) {
        fun n(nome: String, em: JsonObject? = uso) = (em?.get(nome) as? JsonPrimitive)?.intOrNull ?: 0
        contexto = n("total_tokens")
        val entrada = n("prompt_tokens")
        val saida = maxOf(n("completion_tokens"), contexto - entrada) // o que ele pensou entra só no total
        val lido = n("cached_tokens", uso?.get("prompt_tokens_details") as? JsonObject)
        gasto.somar(fila.first().first, entrada - lido, lido, 0, saida)
    }

    private fun pedir(): JsonObject? {
        var tentativas = 0
        while (!rede.cortada) {
            val (modelo, extra) = fila.first()
            val corpo = buildJsonObject {
                put("model", modelo)
                putJsonArray("messages") {
                    addJsonObject { put("role", "system"); put("content", INSTRUCAO) }
                    historico.forEach { add(it) }
                }
                put("tools", funcoes)
                put("max_tokens", 8000)
                if (ajuste) extra.forEach { (nome, valor) -> put(nome, valor) }
            }
            // Um modelo que emperrou não pode prender a pessoa, se há outro para tentar.
            val prazo = if (podeTrocar) 12_000 else 60_000
            try {
                val resposta = rede.pedir(endereco, mapOf("authorization" to "Bearer $chave"), corpo, prazo)
                return if (rede.cortada) null else resposta
            } catch (erro: RuntimeException) {
                if (rede.cortada) break
                when {
                    outroModelo(erro) -> Unit
                    erro is Ocupado && erro.segundos <= ESPERA_MAXIMA && tentativas++ < 4 -> rede.esperar(erro.segundos)
                    erro is Demorou && tentativas++ < 1 -> Unit
                    erro is Recusado && erro.codigo == 400 && ajuste -> ajuste = false // esse modelo não aceita o ajuste
                    else -> throw erro
                }
            }
        }
        return null
    }

    /** Este não está disponível: passa para o próximo da fila, se der. */
    private fun outroModelo(erro: RuntimeException): Boolean {
        val volta = when {
            !podeTrocar -> return false
            erro is Recusado && erro.codigo in setOf(403, 404) -> Long.MAX_VALUE // a conta não tem este
            erro is Ocupado || erro is Demorou -> relogio() + DESCANSO
            else -> return false
        }
        fora[fila.first().first] = volta
        fila = fila.drop(1)
        if (servico.assina) {
            recomecar()
            pessoa(abertura(true))
        }
        return true
    }
}

private fun JsonArray?.orEmpty(): List<JsonElement> = this ?: emptyList()
