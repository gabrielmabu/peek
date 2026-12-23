package piko.nucleo

/** Um retângulo da tela, em pixels. */
data class Caixa(val esquerda: Int, val topo: Int, val direita: Int, val base: Int) {
    val x get() = (esquerda + direita) / 2
    val y get() = (topo + base) / 2
    val largura get() = direita - esquerda
    val altura get() = base - topo
}

/** Um pedaço da tela, do jeito que o Android conta. `origem` é o objeto dele, para agir depois. */
class No(
    val texto: String = "",
    val descricao: String = "",
    val dica: String = "",
    val recurso: String = "",
    val caixa: Caixa = Caixa(0, 0, 1, 1),
    val clicavel: Boolean = false,
    val editavel: Boolean = false,
    val marcavel: Boolean = false,
    val marcado: Boolean = false,
    val rolavel: Boolean = false,
    val senha: Boolean = false,
    val ligado: Boolean = true,
    val visivel: Boolean = true,
    val selecionado: Boolean = false,
    val focado: Boolean = false,
    val filhos: List<No> = emptyList(),
    val origem: Any? = null,
)

/** O que está na frente da pessoa agora: um aplicativo, e as caixas de diálogo dele. */
class Foto(
    val pacote: String,
    val app: String,
    val raizes: List<No>,
    val altura: Int = 2400,
    val teclado: Boolean = false,
    val bloqueado: Boolean = false,
)

enum class Tipo(val nome: String) { BOTAO("botão"), CAMPO("campo"), CHAVE("chave"), LISTA("lista"), TEXTO("") }

/**
 * Algo que a IA pode ler ou usar. `pista` é o nome interno que o programador deu, quando não há outro.
 * `partes` vem quando o nome é a soma de vários textos: uma conversa da lista, um contato, uma compra do extrato.
 */
class Item(
    val tipo: Tipo, val nome: String, val no: No, val valor: String = "", val pista: String = "", val partes: List<String> = emptyList(),
) {
    var id = ""

    fun escrito(): String {
        if (tipo == Tipo.TEXTO) return cortar(nome, 400)
        val partes = mutableListOf(id, tipo.nome)
        partes += if (nome.isNotEmpty()) cortar(nome, 200) else "(sem nome${if (pista.isEmpty()) "" else ": $pista"})"
        when {
            no.senha -> partes += "(senha: só a pessoa digita)"
            tipo == Tipo.CAMPO -> partes += if (valor.isEmpty()) "(vazio)" else "= ${cortar(valor, 300)}"
            tipo == Tipo.CHAVE -> partes += if (valor == "sim") "(ligado)" else "(desligado)"
        }
        if (no.selecionado && tipo == Tipo.BOTAO) partes += "(selecionado)"
        if (!no.ligado) partes += "(não dá para usar agora)"
        return partes.joinToString(" ")
    }
}

class Tela(val foto: Foto, val itens: List<Item>) {
    val pacote get() = foto.pacote
    val app get() = foto.app

    /** Tudo o que está escrito, na ordem da tela. */
    val textos: List<String> = itens.flatMap { listOf(it.nome, if (it.tipo == Tipo.CAMPO) it.valor else "") }
        .filter { it.isNotEmpty() }
    val normal: String = normalizar(textos.joinToString(" | "))

    /** O que muda quando a tela muda. */
    val forma: String = pacote + itens.joinToString("\n") { "${it.tipo} ${it.nome} ${it.valor} ${it.no.ligado}" }

    /** O que está escrito no alto: nome da conversa, título da página. */
    val topo: String = run {
        val nomes = itens.filter {
            (it.tipo == Tipo.TEXTO || it.tipo == Tipo.BOTAO) && it.nome.length > 1 && !SO_NAVEGA.matches(normalizar(it.nome))
        }
        val barra = nomes.filter { it.no.caixa.base < foto.altura * 0.16 }.maxByOrNull { it.no.caixa.largura }
        val item = barra ?: nomes.filter { it.no.caixa.topo < foto.altura * 0.35 }.minByOrNull { it.no.caixa.topo }
        // Numa conversa, o nome vem junto de “online” e “digitando…”, que mudam sozinhos.
        item?.partes?.firstOrNull() ?: item?.nome.orEmpty()
    }

    private companion object {
        val SO_NAVEGA = Regex(
            "|voltar|navegar para cima|back|navigate up|(abrir )?menu.*|fechar|close|pesquisar.*|buscar.*|search.*|ajuda|" +
                "mais opcoes|more options|video ?chamada|video call|(ligacao|chamada)( de voz)?|voice call|camera|foto.*",
        )
    }
}

/** Transforma o que o Android conta em uma lista curta, com nomes que não mudam de uma leitura para outra. */
class Leitor {
    private val conhecidos = mutableMapOf<String, String>()
    private var proximo = 1

    fun ler(foto: Foto): Tela {
        val itens = mutableListOf<Item>()
        foto.raizes.forEach { percorrer(it, itens, "") }
        val vezes = mutableMapOf<String, Int>()
        for (item in itens) {
            if (item.tipo == Tipo.TEXTO) continue
            val cara = "${foto.pacote} ${item.tipo} ${item.no.recurso} ${normalizar(item.nome)}"
            val n = vezes.merge(cara, 1, Int::plus)
            item.id = conhecidos.getOrPut("$cara #$n") { "t${proximo++}" }
        }
        return Tela(foto, itens)
    }

    fun esquecer() = conhecidos.clear()

    /** `aoLado`: o texto que os irmãos mostram, para dar nome a uma chave ou campo que não tem. */
    private fun percorrer(no: No, saida: MutableList<Item>, aoLado: String) {
        if (!no.visivel || no.caixa.largura <= 0 || no.caixa.altura <= 0) {
            no.filhos.forEach { percorrer(it, saida, "") }
            return
        }
        val proprio = nomeProprio(no)
        val chave = if (no.clicavel && !no.editavel && !no.marcavel) umaChave(no) else null
        when {
            no.editavel || no.senha -> {
                val dica = numaLinha(no.dica)
                val escrito = numaLinha(no.texto).takeIf { it != dica }.orEmpty()
                val anterior = saida.lastOrNull()?.takeIf { it.tipo == Tipo.TEXTO && perto(it.no, no) }?.nome.orEmpty()
                val nome = listOf(dica, numaLinha(no.descricao), aoLado, anterior).firstOrNull { it.isNotEmpty() }.orEmpty()
                saida += Item(Tipo.CAMPO, nome, no, if (no.senha) "" else esconderCodigos(escrito), pista(no.recurso))
                return
            }
            no.marcavel -> {
                val nome = proprio.ifEmpty { textosDentro(no) }.ifEmpty { aoLado }
                saida += Item(Tipo.CHAVE, nome, no, if (no.marcado) "sim" else "nao", pista(no.recurso))
                return
            }
            chave != null -> {
                val nome = proprio.ifEmpty { textosDentro(no) }
                saida += Item(Tipo.CHAVE, nome, no, if (chave.marcado) "sim" else "nao", pista(no.recurso))
                return
            }
            no.clicavel -> {
                val textos = if (proprio.isEmpty()) partesDentro(no) else listOf(proprio)
                val nome = esconderCodigos(textos.joinToString(", "))
                val dentro = no.filhos.any(::temAcao)
                // Um fundo que só segura toques não é botão. O que há dentro dele aparece sozinho.
                if (nome.isNotEmpty() || !dentro) saida += Item(Tipo.BOTAO, nome, no, "", pista(no.recurso), if (textos.size > 1) textos else emptyList())
                if (dentro) no.filhos.forEach { soAcoes(it, saida, nome) }
                return
            }
        }
        if (no.rolavel) saida += Item(Tipo.LISTA, "", no, pista = pista(no.recurso))
        if (proprio.isNotEmpty() && saida.lastOrNull()?.nome != proprio) {
            saida += Item(Tipo.TEXTO, esconderCodigos(proprio), no)
        }
        for (filho in no.filhos) {
            val vizinhos = if (filho.marcavel || filho.editavel) {
                no.filhos.filter { it !== filho }.joinToString(" ") { textosDentro(it, comEle = true) }.trim()
            } else {
                ""
            }
            percorrer(filho, saida, cortar(vizinhos, 80))
        }
    }

    /** Dentro de um botão, o texto já virou o nome dele. Faltam os outros botões. */
    private fun soAcoes(no: No, saida: MutableList<Item>, nome: String) {
        if (age(no)) percorrer(no, saida, nome) else no.filhos.forEach { soAcoes(it, saida, nome) }
    }

    private fun age(no: No) = no.clicavel || no.editavel || no.marcavel || no.senha || no.rolavel

    private fun temAcao(no: No): Boolean = no.visivel && (age(no) || no.filhos.any(::temAcao))

    /** A linha inteira se toca e tem uma chave dentro, como nas Configurações: as duas são uma coisa só. */
    private fun umaChave(no: No): No? {
        val achadas = mutableListOf<No>()
        fun procurar(n: No) {
            if (n !== no && age(n)) achadas += n else n.filhos.forEach(::procurar)
        }
        no.filhos.forEach(::procurar)
        return achadas.singleOrNull()?.takeIf { it.marcavel && !it.clicavel }
    }

    private fun nomeProprio(no: No): String {
        val texto = numaLinha(no.texto)
        val descricao = numaLinha(no.descricao)
        return when {
            texto.isEmpty() -> descricao
            descricao.isEmpty() || contem(descricao, texto) -> texto
            contem(texto, descricao) -> descricao
            else -> "$texto ($descricao)"
        }
    }

    private fun textosDentro(no: No, comEle: Boolean = false) = partesDentro(no, comEle).joinToString(", ")

    private fun partesDentro(no: No, comEle: Boolean = false): List<String> {
        val achados = linkedSetOf<String>()
        fun juntar(n: No) {
            if (!n.visivel || (n !== no && age(n))) return
            if (n !== no || comEle) nomeProprio(n).takeIf { it.isNotEmpty() }?.let { achados += it }
            n.filhos.forEach(::juntar)
        }
        juntar(no)
        return achados.toList()
    }

    private fun perto(texto: No, campo: No) = campo.caixa.topo - texto.caixa.base in -campo.caixa.altura..200

    private fun pista(recurso: String): String {
        val nome = recurso.substringAfterLast('/').replace(Regex("([a-z])([A-Z])"), "$1 $2").replace(Regex("[_\\-.]+"), " ")
        return if ("obfuscated" in nome || nome.length > 40) "" else nome.trim().lowercase()
    }
}
