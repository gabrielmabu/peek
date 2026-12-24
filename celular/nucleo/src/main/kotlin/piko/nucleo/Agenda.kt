package piko.nucleo

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.put
import java.time.Duration
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.time.format.DateTimeParseException
import java.util.Locale

/**
 * Algo que a pessoa deixou marcado. Numa mensagem, `para`, `numero` e `texto` são exatamente o que ela leu no cartão, e é só isso que o
 * sim dela vale, uma vez. Numa rotina, `texto` é o nome dela; se um cliente pediu, `para` é ele, e `numero`, a quantidade. Num aviso, é o que dizer.
 */
class Agendado(val id: Int, val quando: LocalDateTime, val tipo: Tipo, val texto: String, val para: String = "", val numero: String = "") {
    enum class Tipo { MENSAGEM, ROTINA, AVISO }

    /** Uma linha para a lista e para a IA. O número não aparece. */
    fun resumo() = when (tipo) {
        Tipo.MENSAGEM -> "Mensagem para $para: $texto"
        Tipo.ROTINA -> "Fazer “$texto”" + if (para.isEmpty()) "" else " para $para: $numero"
        Tipo.AVISO -> "Avisar: $texto"
    }
}

private val PORTUGUES = Locale.forLanguageTag("pt-BR")
private val COM_DIA = DateTimeFormatter.ofPattern("EEEE, dd/MM", PORTUGUES)
private val HORA = DateTimeFormatter.ofPattern("HH:mm")

/** Quanto depois da hora ainda faz sentido mandar: o celular pode ter ficado bloqueado a noite toda. */
private val ATRASO: Duration = Duration.ofHours(12)
private const val MAIS_LONGE = 366L
internal const val MAX_AGENDADOS = 30

fun escreverAgendados(lista: List<Agendado>): String = buildJsonArray {
    for (a in lista) addJsonObject {
        put("id", a.id)
        put("quando", a.quando.toString())
        put("tipo", a.tipo.name)
        put("texto", a.texto)
        put("para", a.para)
        put("numero", a.numero)
    }
}.toString()

fun lerAgendados(texto: String): List<Agendado> = try {
    (Json.parseToJsonElement(texto) as? JsonArray).orEmpty().filterIsInstance<JsonObject>().mapNotNull { lido ->
        fun campo(qual: String) = (lido[qual] as? JsonPrimitive)?.content.orEmpty()
        val tipo = Agendado.Tipo.entries.firstOrNull { it.name == campo("tipo") } ?: return@mapNotNull null
        Agendado(campo("id").toIntOrNull() ?: return@mapNotNull null, LocalDateTime.parse(campo("quando")), tipo, campo("texto"), campo("para"), campo("numero"))
    }
} catch (_: IllegalArgumentException) {
    emptyList()
} catch (_: DateTimeParseException) {
    emptyList()
}

/** “amanhã, sexta-feira, 25/12, às 08:00”. */
fun quandoFalado(quando: LocalDateTime, agora: LocalDateTime): String {
    val perto = when (quando.toLocalDate()) {
        agora.toLocalDate() -> return "hoje às ${quando.format(HORA)}"
        agora.toLocalDate().plusDays(1) -> "amanhã, "
        else -> ""
    }
    val ano = if (quando.year == agora.year || perto.isNotEmpty()) "" else "/${quando.year}"
    return "$perto${quando.format(COM_DIA)}$ano, às ${quando.format(HORA)}"
}

/** Já é hora, e ainda não passou demais. */
fun chegouAHora(a: Agendado, agora: LocalDateTime) = !agora.isBefore(a.quando) && !passouDaHora(a, agora)

fun passouDaHora(a: Agendado, agora: LocalDateTime) = agora.isAfter(a.quando.plus(ATRASO))

/** O dia e a hora que a IA escreveu, ou o motivo de não servir. */
internal fun lerQuando(texto: String, agora: LocalDateTime): LocalDateTime {
    val quando = try {
        LocalDateTime.parse(texto)
    } catch (_: DateTimeParseException) {
        throw NaoDeu("a hora precisa ser AAAA-MM-DDTHH:MM")
    }
    if (!quando.isAfter(agora)) throw NaoDeu("${quandoFalado(quando, agora)} já passou. Pergunte para quando é")
    if (quando.toLocalDate().isAfter(LocalDate.from(agora).plusDays(MAIS_LONGE))) throw NaoDeu("só agendo até um ano para a frente")
    return quando
}

/** Pagar e apagar pedem o dedo da pessoa na hora: não dá para deixar marcado. */
private val NA_HORA_NAO = Regex(
    "\\b(?:pix|pag(?:a|ar|ue|amento)|transfer\\w*|transfir\\w*|deposit\\w*|compr(?:a|ar|e)|boletos?|apag\\w*|exclu\\w*|delet\\w*|banco|nubank)\\b",
)

fun naoSeAgenda(rotina: Rotina) = (rotina.passos.flatMap { it.feito + it.dito } + rotina.nome).any { NA_HORA_NAO.containsMatchIn(normalizar(it)) }
