package piko.nucleo

import java.text.Normalizer

private val ACENTOS = Regex("\\p{M}+")
private val SEPARADORES = Regex("[^\\p{L}\\p{N}_\\$%/]+")
private val BRANCOS = Regex("[\\s\\u00A0\\u200B-\\u200F\\u202A-\\u202F\\u2060-\\u2064\\uFEFF]+")
private val FIM_DE_FRASE = Regex("(?<=[.!?…])\\s+")

/** "  Valor Unitário (R$): " vira "valor unitario r$". */
fun normalizar(texto: String?): String {
    val semAcento = Normalizer.normalize(texto.orEmpty(), Normalizer.Form.NFKD).replace(ACENTOS, "")
    return semAcento.lowercase().replace(SEPARADORES, " ").trim()
}

/** O trecho aparece no texto como palavras inteiras? */
fun contem(trecho: String, texto: String): Boolean {
    val procurado = normalizar(trecho)
    return procurado.isNotEmpty() && " $procurado " in " ${normalizar(texto)} "
}

/** Como o nome soa. A transcrição não sabe se é Vitor ou Victor, Luis ou Luiz. */
internal fun som(nome: String) = listOf(
    "ph" to "f", "th" to "t", "ct" to "t", "ck" to "c", "k" to "c", "y" to "i", "w" to "v", "z\\b" to "s", "([a-z])\\1" to "$1", "\\bh" to "",
).fold(normalizar(nome)) { texto, (de, para) -> texto.replace(Regex(de), para) }

/** Tudo numa linha só. Uma quebra de linha escondida num texto poderia se passar por outro item da tela. */
fun numaLinha(texto: CharSequence?): String = texto?.toString().orEmpty().replace(BRANCOS, " ").trim()

fun cortar(texto: String, limite: Int): String = if (texto.length <= limite) texto else texto.take(limite - 1) + "…"

fun separarFrases(texto: String): List<String> = texto.split(FIM_DE_FRASE).map { it.trim() }.filter { it.isNotEmpty() }

private val FALA_DE_CODIGO = Regex(
    "(?i)c[oó]d(?:igo)?\\b(?! (?:de barras|de rastreio|d[oe] (?:produto|cliente|pedido|item|postagem)))" +
        "|\\btoken\\b|\\bsenha\\b|\\bpin\\b|\\botp\\b|\\bcode\\b|verifica(?:ção|cao|tion)|autentica",
)
private val CODIGO = Regex("(?<![\\w.,/:$-])(?:[A-Z]-)?(?:\\d{3}[ -]\\d{3}|\\d{4,8})(?![\\w/:]|[.,]\\d|-\\d)")

/** Código de confirmação abre a conta de alguém. Ele aparece em SMS e notificação, e a IA não precisa dele. */
fun esconderCodigos(texto: String): String =
    if (FALA_DE_CODIGO.containsMatchIn(texto)) texto.replace(CODIGO, "••••") else texto
