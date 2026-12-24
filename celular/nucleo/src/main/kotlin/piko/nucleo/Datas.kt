package piko.nucleo

import java.time.DateTimeException
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.YearMonth
import java.time.temporal.ChronoUnit
import kotlin.math.abs

private val MESES = listOf(
    "janeiro|january|jan", "fevereiro|february|fev|feb", "marco|march|mar", "abril|april|abr|apr", "maio|may|mai", "junho|june|jun",
    "julho|july|jul", "agosto|august|ago|aug", "setembro|september|sept|set|sep", "outubro|october|out|oct",
    "novembro|november|nov", "dezembro|december|dez|dec",
).map { it.split('|') }
private val MES = MESES.flatten().joinToString("|")
private val AO_CONTRARIO = Regex("\\b(\\d{4})[ /](\\d{1,2})[ /](\\d{1,2})\\b") // 2026-12-31
private val COM_BARRAS = Regex("\\b(\\d{1,2})[ /](\\d{1,2})[ /](\\d{4}|\\d{2})\\b")
private val POR_EXTENSO = Regex("\\b(\\d{1,2})o? (?:de )?($MES)\\b(?: (?:de )?(\\d{4})\\b)?")
private val EM_INGLES = Regex("\\b($MES) (\\d{1,2})\\b(?: (\\d{4})\\b)?")
private val MES_E_ANO = Regex("^($MES) (?:de )?(\\d{4})$")

private val HORA = Regex("\\b(\\d{1,2}):(\\d{2})(?::(\\d{2}))?(?:[\\s\\u00a0\\u202f]*([ap])\\.?[\\s\\u00a0]?m\\b\\.?)?", RegexOption.IGNORE_CASE)

private fun mes(nome: String) = MESES.indexOfFirst { nome in it } + 1

private fun data(ano: Int, mes: Int, dia: Int) = try {
    LocalDate.of(if (ano < 100) 2000 + ano else ano, mes, dia)
} catch (_: DateTimeException) {
    null
}

/** O dia escrito num texto, de qualquer jeito que um campo ou calendário mostre. Sem o ano, vale o `ano` dado. */
fun dia(texto: String, ano: Int? = null): LocalDate? {
    val limpo = normalizar(texto)
    AO_CONTRARIO.find(limpo)?.destructured?.let { (a, m, d) -> return data(a.toInt(), m.toInt(), d.toInt()) }
    COM_BARRAS.find(limpo)?.destructured?.let { (d, m, a) -> return data(a.toInt(), m.toInt(), d.toInt()) }
    POR_EXTENSO.find(limpo)?.destructured?.let { (d, m, a) -> return data(a.toIntOrNull() ?: ano ?: return null, mes(m), d.toInt()) }
    EM_INGLES.find(limpo)?.destructured?.let { (m, d, a) -> return data(a.toIntOrNull() ?: ano ?: return null, mes(m), d.toInt()) }
    return null
}

/** O dia e a hora escritos no nome de uma foto. Sem os segundos no texto, eles ficam em zero. */
fun momento(texto: String): LocalDateTime? {
    val achada = HORA.find(texto) ?: return null
    val (h, m, s, turno) = achada.destructured
    val hora = if (turno.isEmpty()) h.toInt() else h.toInt() % 12 + if (turno.lowercase() == "p") 12 else 0
    return try {
        dia(texto.removeRange(achada.range))?.atTime(hora, m.toInt(), s.toIntOrNull() ?: 0)
    } catch (_: DateTimeException) {
        null
    }
}

/** O mês que um calendário aberto mostra: está no título, ou no nome dos próprios dias. */
fun mesMostrado(nomes: List<String>, hoje: LocalDate = LocalDate.now()): YearMonth? =
    nomes.firstNotNullOfOrNull { nome -> MES_E_ANO.find(normalizar(nome))?.destructured?.let { (m, a) -> YearMonth.of(a.toInt(), mes(m)) } }
        ?: nomes.mapNotNull { dia(it) }.maisVisto()
        // Sem o ano em lugar nenhum, é o mais perto de hoje.
        ?: nomes.mapNotNull { nome -> (-1..1).mapNotNull { dia(nome, hoje.year + it) }.minByOrNull { abs(ChronoUnit.DAYS.between(hoje, it)) } }.maisVisto()

private fun List<LocalDate>.maisVisto() = groupingBy(YearMonth::from).eachCount().maxByOrNull { it.value }?.key

/** Um calendário aberto mostra quase um mês de dias. Uma página com algumas datas, não. */
fun mostraCalendario(nomes: List<String>): Boolean = nomes.count { nome -> nome.trim().toIntOrNull()?.let { it in 1..31 } ?: (dia(nome, 2000) != null) } >= 15

fun escreverDia(dia: LocalDate): String = "%02d/%02d/%04d".format(dia.dayOfMonth, dia.monthValue, dia.year)
