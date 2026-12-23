package piko.nucleo

import kotlin.math.roundToLong

private val UNIDADES = ("zero um dois tres quatro cinco seis sete oito nove dez onze doze treze quatorze quinze " +
    "dezesseis dezessete dezoito dezenove").split(" ").withIndex().associate { it.value to it.index } +
    mapOf("uma" to 1, "duas" to 2, "catorze" to 14)
private val DEZENAS = "vinte trinta quarenta cinquenta sessenta setenta oitenta noventa".split(" ")
private val CENTENAS = ("cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos " +
    "novecentos").split(" ")
private val POR_EXTENSO: Map<String, Int> = UNIDADES + mapOf("cem" to 100) +
    DEZENAS.withIndex().associate { it.value to (it.index + 2) * 10 } +
    CENTENAS.withIndex().associate { it.value to (it.index + 1) * 100 }

private val NA_TELA = Regex("(?:R\\$|US\\$|BRL|USD|€|\\$)\\s*(\\d[\\d.,]*)|(?<![\\d.,/])(\\d{1,3}(?:\\.\\d{3})*,\\d{2})(?![\\d.,%])")
private val PALAVRA = Regex("r\\$|\\d[\\d.,]*|[a-z]+")
private val MILHAR = Regex("\\d{1,3}(\\.\\d{3})+(,\\d+)?")
private val CHAVE = Regex("\\(?\\b\\d{2}\\)?[ -]?9?\\d{4}[ -]?\\d{4}\\b|\\b\\d{3}\\.\\d{3}\\.\\d{3}-\\d{2}\\b|\\b\\d{11,14}\\b") // telefone, CPF ou CNPJ
private val REAIS = setOf("real", "reais", "conto", "contos", "pila", "pilas", "pau", "paus")

/** "1.234,56" vira 1234.56. Ponto sozinho com três casas é milhar, do jeito brasileiro. */
private fun numero(escrito: String): Double {
    val n = escrito.trimEnd('.', ',')
    val limpo = if (',' in n || MILHAR.matches(n)) n.replace(".", "").replace(',', '.') else n
    return limpo.toDoubleOrNull() ?: 0.0
}

/** Os valores escritos num pedaço da tela, em centavos. */
fun valores(texto: String): List<Long> = NA_TELA.findAll(texto).map {
    (numero(it.groupValues[1].ifEmpty { it.groupValues[2] }) * 100).roundToLong()
}.toList()

fun emReais(centavos: Long): String {
    val milhar = (centavos / 100).toString().reversed().chunked(3).joinToString(".").reversed()
    return "R$ $milhar,${(centavos % 100).toString().padStart(2, '0')}"
}

/** Os valores que a pessoa falou, em centavos: "R$ 25,50", "vinte e cinco reais e cinquenta centavos", "50 pila". */
fun dinheiroFalado(texto: String): Set<Long> {
    val quantias = quantias(texto)
    val emDinheiro = quantias.filter { it.dinheiro }
    return (emDinheiro.ifEmpty { quantias }).map { it.centavos }.toSet()
}

private val PARECE_PIX = Regex("(?i)(?<=\\b(?:um|o|no|por|pelo|via|de|outro|faz|fazer|faça|manda|mandar|mande) )(?:piques?|pica|picos?|pics|picks?|pixe|pixel|pics)\\b")

/** A transcrição não conhece bem a palavra “Pix”, e escreve “pique” ou “pica”. Só troca quando a frase fala de dinheiro. */
fun ouvirPix(texto: String): String = if (dinheiroFalado(texto).isEmpty()) texto else PARECE_PIX.replace(texto, "Pix")

private class Quantia(val centavos: Long, val dinheiro: Boolean)

private fun quantias(texto: String): List<Quantia> {
    val semChave = texto.replace(CHAVE, " chave ")
    val semAcento = java.text.Normalizer.normalize(semChave, java.text.Normalizer.Form.NFKD).replace(Regex("\\p{M}+"), "")
    val palavras = PALAVRA.findAll(semAcento.lowercase()).map { it.value }.toList() + ""
    val achadas = mutableListOf<Quantia>()
    var total = 0.0
    var parte = 0.0
    var contando = false
    var cifrao = false
    var artigo = false // o "um" de "um Pix" não é R$ 1
    var ultimo = 0.0
    var inteiro: Double? = null // em "dois e cinquenta", já ouvi o dois
    var reais: Double? = null // já ouvi "25 reais", e pode vir "e 50 centavos"

    fun fechar(unidade: String) {
        val n = inteiro?.plus(parte / 100) ?: (total + parte)
        inteiro = null
        val antes = reais
        reais = null
        when {
            unidade.startsWith("centavo") -> achadas += Quantia((((antes ?: 0.0) + n / 100) * 100).roundToLong(), true)
            unidade in REAIS || cifrao -> {
                antes?.let { achadas += Quantia((it * 100).roundToLong(), true) }
                reais = n
            }
            antes != null && n < 100 -> achadas += Quantia(((antes + n / 100) * 100).roundToLong(), true)
            else -> {
                antes?.let { achadas += Quantia((it * 100).roundToLong(), true) }
                if (!artigo) achadas += Quantia((n * 100).roundToLong(), false)
            }
        }
        total = 0.0
        parte = 0.0
        contando = false
        cifrao = false
    }

    for ((n, p) in palavras.withIndex()) {
        val valor = if (p.firstOrNull()?.isDigit() == true) numero(p) else POR_EXTENSO[p]?.toDouble()
        when {
            p == "r$" -> {
                if (contando) fechar("")
                cifrao = true
            }
            valor != null -> {
                // "Vinte e dois" é um número só. Em "dois e vinte", que não desce, o segundo são os centavos.
                if (contando && (p[0].isDigit() && parte > 0 || valor >= ultimo)) {
                    if (palavras[n - 1] == "e" && valor < 100 && inteiro == null) {
                        inteiro = total + parte
                        total = 0.0
                        parte = 0.0
                    } else {
                        fechar("")
                    }
                }
                artigo = !contando && p in setOf("um", "uma")
                parte += valor
                ultimo = valor
                contando = true
            }
            p == "mil" -> {
                total += (if (parte > 0) parte else 1.0) * 1000
                parte = 0.0
                ultimo = 1000.0
                artigo = false
                contando = true
            }
            p == "e" -> Unit
            contando -> fechar(p)
            else -> {
                reais?.let { achadas += Quantia((it * 100).roundToLong(), true) }
                reais = null
            }
        }
    }
    reais?.let { achadas += Quantia((it * 100).roundToLong(), true) }
    return achadas
}
