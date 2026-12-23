package piko.nucleo

/** Uma tela de um aplicativo que chegou à frente, ou que saiu dela. É só isso que o Android conta, sem mostrar a tela. */
data class Passagem(val quando: Long, val pacote: String, val tela: String, val chegou: Boolean)

private const val NO_INICIO = 8_000L
private const val EM_OUTRO = 60_000L

/**
 * A pessoa já deixou o banco? Na tela inicial, bastam uns segundos. Em outro aplicativo leva um minuto, porque ela pode ter ido
 * só copiar a chave. Com o celular bloqueado não há ninguém na frente, e a resposta é não.
 */
fun deixouOBanco(passagens: List<Passagem>, agora: Long, banco: (String) -> Boolean, inicio: (String) -> Boolean): Boolean {
    val frente = LinkedHashMap<Pair<String, String>, Long>() // cada tela e desde quando; a última é a que chegou por último
    fun temBanco() = frente.keys.any { banco(it.first) }
    var semBanco = passagens.firstOrNull()?.quando ?: return false
    for (p in passagens) {
        val tinha = temBanco()
        val desde = frente.remove(p.pacote to p.tela)
        if (p.chegou) frente[p.pacote to p.tela] = desde ?: p.quando
        if (tinha || temBanco()) semBanco = p.quando
    }
    val (tela, desde) = frente.entries.lastOrNull() ?: return false
    return when {
        banco(tela.first) -> false
        inicio(tela.first) -> agora - desde >= NO_INICIO
        else -> !temBanco() && agora - semBanco >= EM_OUTRO // com a tela dividida, o banco pode estar ao lado
    }
}
