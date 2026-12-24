package piko.nucleo

/** Uma tela de um aplicativo que chegou à frente, ou que saiu dela. É só isso que o Android conta, sem mostrar a tela. */
data class Passagem(val quando: Long, val pacote: String, val tela: String, val chegou: Boolean)

/** O voltar-sozinho.cmd inteiro numa linha, para colar no computador. Ela baixa o arquivo e o abre. */
const val LINHA_DO_CABO =
    "cmd /c \"cd /d %TEMP% && curl -fLo piko.cmd https://raw.githubusercontent.com/gabrielmabu/piko/celular-v0.5.0/celular/voltar-sozinho.cmd && piko.cmd\""

private const val POUCO = 8_000L
private const val MUITO = 60_000L

/**
 * A pessoa já deixou o banco? Na tela inicial e no Claude, bastam uns segundos: quem abre o Claude quer o Piko de volta. Em outro
 * aplicativo leva um minuto, porque ela pode ter ido só copiar a chave. Com o celular bloqueado não há ninguém na frente, e a
 * resposta é não.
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
        inicio(tela.first) -> agora - desde >= POUCO
        else -> !temBanco() && agora - semBanco >= (if (tela.first == CLAUDE_DO_CELULAR) POUCO else MUITO) // com a tela dividida, o banco pode estar ao lado
    }
}
