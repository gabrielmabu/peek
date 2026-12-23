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

/** Sim ou não curto e exato. Qualquer outra coisa não autoriza nada, e cartão de dinheiro só aceita o dedo. */
fun respostaFalada(texto: String, cartao: Cartao): Boolean? {
    val limpo = semNome(texto)
    if (limpo in NAO) return false
    val aceita = if ("enviar" in normalizar(cartao.titulo)) SIM_ENVIAR else SIM
    return if (!cartao.soToque && limpo in aceita) true else null
}

fun mandouParar(texto: String) = semNome(texto) in PARAR

/** O cartão em voz alta: o título e o que importa conferir de ouvido. */
fun Cartao.falado(): String {
    val importa = detalhes.filter { (rotulo, _) -> rotulo in setOf("Para", "Valor", "Mensagem", "Aplicativo", "Endereço", "Texto") }
        .filterNot { (rotulo, _) -> rotulo == "Aplicativo" && detalhes.size > 2 }.take(3)
    return (listOf(titulo) + importa.map { (rotulo, valor) -> "$rotulo: ${cortar(valor, 160)}." } + avisos).joinToString(" ")
}
