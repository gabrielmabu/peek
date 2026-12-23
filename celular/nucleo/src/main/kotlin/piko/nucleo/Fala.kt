package piko.nucleo

private val SIM = setOf("sim", "pode", "pode sim", "sim pode", "pode salvar", "sim pode salvar", "confirma", "confirmo")

// Para enviar por voz, um “sim” solto não basta: pode ser de outra conversa na sala.
private val SIM_ENVIAR = setOf(
    "pode enviar", "sim pode enviar", "sim envia", "envia", "pode mandar", "sim pode mandar", "manda", "sim manda",
)
private val NAO = setOf("nao", "nao pode", "nao envia", "nao manda", "nao salva", "cancela", "cancelar", "espera", "para", "pare")
private val PARAR = setOf("para", "pare", "parar", "chega", "silencio", "cancela", "cancelar", "deixa pra la", "esquece")
private val NOME = Regex("^(?:piko|pico|piku)\\b ?| ?\\b(?:piko|pico|piku)$")

private fun semNome(texto: String) = normalizar(texto).replace(NOME, "")

private fun Cartao.envia() = "enviar" in normalizar(titulo)

/** O que dizer para autorizar este cartão. */
val Cartao.senhaFalada get() = if (envia()) "pode enviar" else "sim"

/** Sim ou não curto e exato. Qualquer outra coisa não autoriza nada, e cartão de dinheiro só aceita o dedo. */
fun respostaFalada(texto: String, cartao: Cartao): Boolean? {
    val limpo = semNome(texto)
    if (limpo in NAO) return false
    return if (!cartao.soToque && limpo in (if (cartao.envia()) SIM_ENVIAR else SIM)) true else null
}

/** “Não, é às 9”: recusa o cartão, e o resto é recado para a IA. */
fun corrige(texto: String) = semNome(texto).let { it.startsWith("nao ") && it !in NAO }

fun mandouParar(texto: String) = semNome(texto) in PARAR

/** Como o nome soa. A transcrição não sabe se é Vitor ou Victor, Luis ou Luiz. */
private fun som(nome: String) = listOf(
    "ph" to "f", "th" to "t", "ct" to "t", "ck" to "c", "k" to "c", "y" to "i", "w" to "v", "z\\b" to "s", "([a-z])\\1" to "$1", "\\bh" to "",
).fold(normalizar(nome)) { texto, (de, para) -> texto.replace(Regex(de), para) }

/** Quem combina com o nome falado, com o mais parecido primeiro. */
fun acharContatos(nome: String, agenda: List<Contato>): List<Contato> {
    for (jeito in listOf<(String) -> String>({ normalizar(it) }, ::som)) {
        val procurado = jeito(nome)
        val achados = agenda.filter { c -> procurado.isNotEmpty() && jeito(c.nome).split(' ').let { dele -> procurado.split(' ').all { p -> dele.any { it.startsWith(p) } } } }
        if (achados.isNotEmpty()) {
            return achados.distinctBy { it.telefone.filter(Char::isDigit).takeLast(8) }
                .sortedBy { c -> jeito(c.nome).let { if (it == procurado) 0 else if ("$it ".startsWith("$procurado ")) 1 else 2 } }
        }
    }
    return emptyList()
}

/** O cartão em voz alta: o título e o que importa conferir de ouvido. */
fun Cartao.falado(): String {
    val importa = detalhes.filter { (rotulo, _) -> rotulo in setOf("Para", "Valor", "Mensagem", "Aplicativo", "Endereço", "Texto") }
        .filterNot { (rotulo, _) -> rotulo == "Aplicativo" && detalhes.size > 2 }.take(3)
    return (listOf(titulo) + importa.map { (rotulo, valor) -> "$rotulo: ${cortar(valor, 160)}." } + avisos).joinToString(" ")
}
