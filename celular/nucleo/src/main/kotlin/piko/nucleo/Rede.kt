package piko.nucleo

import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URI

class Recusado(texto: String, val codigo: Int) : RuntimeException(texto)

/** O modelo pediu para esperar: limite por minuto do plano grátis ou servidor cheio. */
class Ocupado(texto: String, val segundos: Double) : RuntimeException(texto)

/** A resposta não veio a tempo. Pedir de novo não muda nada na tela: quem age é o celular, depois dela. */
class Demorou : RuntimeException("o modelo demorou demais para responder")

class SemRede : RuntimeException("não consegui falar com o modelo. Confira a internet")

private val MOTIVOS = mapOf(
    400 to "o modelo recusou o pedido",
    401 to "a chave não foi aceita",
    402 to "acabou o crédito dessa chave. Recarregue na página de cobrança dela",
    403 to "a chave não foi aceita ou não tem acesso a esse modelo",
    404 to "não achei esse modelo",
    429 to "o limite de uso do modelo acabou por agora",
    503 to "o modelo está sobrecarregado agora",
    529 to "o modelo está sobrecarregado agora",
)
private val MENSAGEM = Regex("\"(?:message|detail)\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.){1,200})")
private val PEDIU_ESPERA = Regex("retry in ([\\d.]+)s|\"retryDelay\"\\s*:\\s*\"([\\d.]+)s")
private val AQUI = setOf("localhost", "127.0.0.1", "10.0.2.2") // o próprio aparelho, ou o computador do emulador

/** Lê uma página pequena, ou devolve null se não deu. */
fun baixar(url: String): String? = try {
    val linha = URI(url).toURL().openConnection() as HttpURLConnection
    linha.connectTimeout = 10_000
    linha.readTimeout = 10_000
    linha.setRequestProperty("user-agent", "piko")
    if (linha.responseCode == 200) linha.inputStream.use { it.readBytes() }.decodeToString() else null
} catch (_: IOException) {
    null
}

/** Manda e recebe JSON. Outra linha de execução pode cortar a espera no meio. */
class Rede(private val dormir: (Long) -> Unit = Thread::sleep) {
    @Volatile
    private var aberta: HttpURLConnection? = null

    @Volatile
    var cortada = false
        private set

    fun preparar() {
        cortada = false
    }

    fun cortar() {
        cortada = true
        aberta?.disconnect()
    }

    /** Espera o que o servidor pediu, sem prender a pessoa que cancelar. */
    fun esperar(segundos: Double) {
        var falta = (segundos * 1000).toLong()
        while (falta > 0 && !cortada) {
            dormir(minOf(falta, 200))
            falta -= 200
        }
    }

    /** Pergunta de novo se a linha caiu. Só para perguntas à IA: repetir não faz nada no celular. */
    fun insistir(url: String, cabecalhos: Map<String, String>, corpo: JsonObject, prazo: Int): JsonObject {
        repeat(2) {
            try {
                return pedir(url, cabecalhos, corpo, prazo)
            } catch (caiu: SemRede) {
                if (!cortada) esperar(1.0 + it)
                if (cortada) throw caiu
            }
        }
        return pedir(url, cabecalhos, corpo, prazo)
    }

    fun pedir(url: String, cabecalhos: Map<String, String>, corpo: JsonObject, prazo: Int): JsonObject {
        val endereco = URI(url)
        if (endereco.scheme != "https" && endereco.host !in AQUI) throw SemRede()
        val linha = endereco.toURL().openConnection() as HttpURLConnection
        aberta = linha
        try {
            linha.requestMethod = "POST"
            linha.connectTimeout = 10_000
            linha.readTimeout = prazo
            linha.doOutput = true
            linha.setRequestProperty("content-type", "application/json")
            linha.setRequestProperty("user-agent", "piko")
            cabecalhos.forEach { (nome, valor) -> linha.setRequestProperty(nome, valor) }
            linha.outputStream.use { it.write(corpo.toString().toByteArray()) }
            val codigo = linha.responseCode
            if (codigo < 300) return Json.parseToJsonElement(linha.inputStream.use { it.readBytes() }.decodeToString()).jsonObject
            throw recusa(codigo, linha.errorStream?.use { it.readBytes() }?.decodeToString().orEmpty(), linha.getHeaderField("retry-after"))
        } catch (_: SocketTimeoutException) {
            throw Demorou()
        } catch (_: IOException) {
            throw SemRede()
        } catch (_: SerializationException) {
            throw SemRede()
        } finally {
            aberta = null
        }
    }

    private fun recusa(codigo: Int, detalhe: String, espera: String?): RuntimeException {
        val complemento = MENSAGEM.find(detalhe)?.let { " (${it.groupValues[1]})" }.orEmpty()
        val texto = (MOTIVOS[codigo] ?: "o modelo respondeu com erro $codigo") + complemento
        if (codigo !in setOf(429, 500, 502, 503, 504, 529)) return Recusado(texto, codigo)
        val pedida = espera?.toDoubleOrNull() ?: PEDIU_ESPERA.find(detalhe)?.let { m -> m.groupValues.drop(1).first { it.isNotEmpty() }.toDoubleOrNull() }
        return Ocupado(texto, pedida?.plus(0.5) ?: if (codigo == 429) 10.0 else 3.0)
    }
}
