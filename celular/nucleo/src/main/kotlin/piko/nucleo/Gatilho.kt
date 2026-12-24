package piko.nucleo

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.put
import java.time.LocalDateTime

class Lugar(val latitude: Double, val longitude: Double)

/**
 * Começa sozinho quando chega uma notificação, ou quando a pessoa chega a um lugar ou sai dele. `faz` é uma rotina que ela ensinou ou, com
 * `avisa`, só o que dizer. O que a notificação traz escrito não entra: ela só aperta o botão que a pessoa deixou pronto.
 */
class Gatilho(
    val id: Int, val quando: Quando, val faz: String, val avisa: Boolean, val app: App = App("", ""), val de: String = "",
    val nome: String = "", val lugar: Lugar = Lugar(0.0, 0.0), val ultimo: Long = 0,
) {
    enum class Quando { NOTIFICACAO, CHEGAR, SAIR }

    fun condicao() = when (quando) {
        Quando.NOTIFICACAO -> "Quando chegar notificação do ${app.nome}" + if (de.isEmpty()) "" else " com “$de” no título"
        Quando.CHEGAR -> "Quando você chegar em “$nome”"
        Quando.SAIR -> "Quando você sair de “$nome”"
    }

    fun resumo() = "${condicao()}: ${if (avisa) "avisar “$faz”" else "fazer “$faz”"}"

    fun disparado(agora: Long) = Gatilho(id, quando, faz, avisa, app, de, nome, lugar, agora)
}

/** Um grupo animado não pode fazer a mesma rotina começar cem vezes. */
private const val DESCANSO = 600_000L
internal const val MAX_GATILHOS = 20

fun escreverGatilhos(lista: List<Gatilho>): String = buildJsonArray {
    for (g in lista) addJsonObject {
        put("id", g.id)
        put("quando", g.quando.name)
        put("faz", g.faz)
        put("avisa", g.avisa)
        put("app", g.app.nome)
        put("pacote", g.app.pacote)
        put("de", g.de)
        put("nome", g.nome)
        put("latitude", g.lugar.latitude)
        put("longitude", g.lugar.longitude)
        put("ultimo", g.ultimo)
    }
}.toString()

fun lerGatilhos(texto: String): List<Gatilho> = try {
    (Json.parseToJsonElement(texto) as? JsonArray).orEmpty().filterIsInstance<JsonObject>().mapNotNull { lido ->
        fun campo(qual: String) = (lido[qual] as? JsonPrimitive)?.content.orEmpty()
        val quando = Gatilho.Quando.entries.firstOrNull { it.name == campo("quando") } ?: return@mapNotNull null
        val lugar = Lugar(campo("latitude").toDoubleOrNull() ?: 0.0, campo("longitude").toDoubleOrNull() ?: 0.0)
        Gatilho(
            campo("id").toIntOrNull() ?: return@mapNotNull null, quando, campo("faz"), campo("avisa") == "true", App(campo("app"), campo("pacote")),
            campo("de"), campo("nome"), lugar, campo("ultimo").toLongOrNull() ?: 0,
        )
    }
} catch (_: IllegalArgumentException) {
    emptyList()
}

/** Quais começam com esta notificação. */
fun disparam(gatilhos: List<Gatilho>, pacote: String, titulo: String, agora: Long) = gatilhos.filter { g ->
    g.quando == Gatilho.Quando.NOTIFICACAO && g.app.pacote == pacote && descansou(g, agora) && (g.de.isEmpty() || contem(g.de, titulo))
}

fun descansou(g: Gatilho, agora: Long) = agora - g.ultimo >= DESCANSO || agora < g.ultimo

/** Vira algo agendado para já: com o celular bloqueado ou ocupado, espera a vez, como o resto. Devolve false se já não dá para fazer. */
fun disparar(g: Gatilho, memoria: Memoria, ms: Long, agora: LocalDateTime): Boolean {
    memoria.gatilhos = memoria.gatilhos.map { if (it.id == g.id) it.disparado(ms) else it }
    if (memoria.agendados.size >= MAX_AGENDADOS) return false
    val tipo = if (g.avisa) Agendado.Tipo.AVISO else Agendado.Tipo.ROTINA
    if (memoria.agendados.any { it.tipo == tipo && it.texto == g.faz && !it.quando.isAfter(agora) }) return false // a de antes ainda espera
    // A pessoa pode ter ensinado de novo com o mesmo nome, e agora mexer com dinheiro.
    if (!g.avisa && memoria.rotinas.firstOrNull { it.nome == g.faz }?.let(::naoSeAgenda) != false) return false
    memoria.agendados += Agendado((memoria.agendados.maxOfOrNull { it.id } ?: 0) + 1, agora, tipo, g.faz)
    return true
}
