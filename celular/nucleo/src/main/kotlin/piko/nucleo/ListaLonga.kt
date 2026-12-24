package piko.nucleo

/**
 * Junta os pedaços de uma lista que rola. Dois pedaços seguidos repetem algumas linhas: a emenda é a maior repetição entre o fim de um e o
 * começo do outro. Assim, duas mensagens iguais seguidas continuam sendo duas.
 */
class ListaLonga(private val paraCima: Boolean = false) {
    private val juntas = ArrayDeque<String>()
    private var anterior = emptyList<String>()

    val linhas: List<String> get() = juntas

    /** Devolve quantas linhas são novas. */
    fun juntar(pedaco: List<String>): Int {
        val novas = if (paraCima) pedaco.dropLast(emenda(pedaco, anterior)) else pedaco.drop(emenda(anterior, pedaco))
        // Sem emenda, uma linha do meio pode ter mudado, como “há 2 min”: o que já estava à vista não entra de novo.
        val entram = if (novas.size < pedaco.size) novas else novas - anterior.toSet()
        if (paraCima) juntas.addAll(0, entram) else juntas.addAll(entram)
        anterior = pedaco
        return entram.size
    }

    private fun emenda(antes: List<String>, depois: List<String>): Int =
        (minOf(antes.size, depois.size) downTo 1).firstOrNull { antes.subList(antes.size - it, antes.size) == depois.subList(0, it) } ?: 0
}
