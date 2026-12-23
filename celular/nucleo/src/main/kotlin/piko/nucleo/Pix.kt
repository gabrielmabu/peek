package piko.nucleo

/*
 * O “Pix copia e cola” que qualquer banco lê: a chave e o valor num texto só, no formato do Banco Central (BR Code).
 * Quem confere o nome e confirma é a pessoa, dentro do banco dela.
 */

private val ALEATORIA = Regex("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
private val CPF = Regex("\\d{3}\\.\\d{3}\\.\\d{3}-?\\d{2}")
private val ENDERECO = Regex("[^@\\s]+@[^@\\s]+\\.[^@\\s]+")

/** Os dois últimos números de um CPF ou CNPJ são uma conta feita com os outros. */
private fun confere(numero: String): Boolean {
    if (numero.toSet().size == 1) return false
    val pesos = if (numero.length == 11) (11 downTo 2).toList() else listOf(6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
    fun digito(quantos: Int): Int {
        val resto = (0 until quantos).sumOf { numero[it].digitToInt() * pesos[it + pesos.size - quantos] } % 11
        return if (resto < 2) 0 else 11 - resto
    }
    val corpo = numero.length - 2
    return digito(corpo) == numero[corpo].digitToInt() && digito(corpo + 1) == numero[corpo + 1].digitToInt()
}

/** A chave Pix do jeito que o banco registra. Um número que tanto pode ser CPF quanto telefone não é adivinhado. */
fun chavePix(escrita: String): String {
    val limpa = escrita.trim().lowercase()
    if (ALEATORIA.matches(limpa) || ENDERECO.matches(limpa)) return limpa
    val numero = limpa.filter { it.isDigit() }
    if (limpa.startsWith("+")) return "+$numero"
    if (numero.length != limpa.count { it.isLetterOrDigit() }) throw NaoDeu("“$escrita” não parece uma chave Pix")
    val pontuado = CPF.matches(limpa)
    val celular = numero.length == 11 && numero[2] == '9' && !pontuado
    return when {
        numero.length == 11 && confere(numero) -> if (celular) throw NaoDeu("“$escrita” pode ser CPF ou telefone. Pergunte qual é") else numero
        numero.length == 14 && confere(numero) -> numero
        celular || numero.length == 10 -> "+55$numero"
        numero.length in 12..13 && numero.startsWith("55") -> "+$numero"
        else -> throw NaoDeu("“$escrita” não parece uma chave Pix")
    }
}

private fun campo(codigo: String, valor: String) = codigo + valor.length.toString().padStart(2, '0') + valor

private fun simples(texto: String, limite: Int) = normalizar(texto).uppercase().filter { it in 'A'..'Z' || it in '0'..'9' || it == ' ' }.take(limite).trim()

/** O número de conferência do fim (CRC-16). */
internal fun conferencia(texto: String): String {
    var soma = 0xFFFF
    for (letra in texto) {
        soma = soma xor (letra.code shl 8)
        repeat(8) { soma = (if (soma and 0x8000 != 0) (soma shl 1) xor 0x1021 else soma shl 1) and 0xFFFF }
    }
    return soma.toString(16).uppercase().padStart(4, '0')
}

fun pixCopiaECola(chave: String, centavos: Long, nome: String = ""): String {
    val valor = "${centavos / 100}.${(centavos % 100).toString().padStart(2, '0')}"
    val texto = campo("00", "01") + campo("26", campo("00", "br.gov.bcb.pix") + campo("01", chave)) + campo("52", "0000") + campo("53", "986") +
        campo("54", valor) + campo("58", "BR") + campo("59", simples(nome, 25).ifEmpty { "PIX" }) + campo("60", "BRASIL") +
        campo("62", campo("05", "***")) + "6304"
    return texto + conferencia(texto)
}
