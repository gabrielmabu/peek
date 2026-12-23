package piko.nucleo

/** Um retângulo da tela, em pixels. */
data class Caixa(val esquerda: Int, val topo: Int, val direita: Int, val base: Int) {
    val x get() = (esquerda + direita) / 2
    val y get() = (topo + base) / 2
    val largura get() = direita - esquerda
    val altura get() = base - topo
}

/** O que aparece quando se toca num campo que não recebe letras. */
enum class Abre { NADA, OPCOES, CALENDARIO }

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
    val abre: Abre = Abre.NADA,
    /** Uma lista, mesmo quando cabe inteira e não rola. */
    val lista: Boolean = false,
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

enum class Tipo(val nome: String) {
    BOTAO("botão"), CAMPO("campo"), ESCOLHA("lista suspensa"), DATA("data"), CHAVE("chave"), LISTA("lista"), TEXTO("")
}

/**
 * Algo que a IA pode ler ou usar. `pista` é o nome interno que o programador deu, quando não há outro.
 * `partes` vem quando o nome é a soma de vários textos: uma conversa da lista, um contato, uma compra do extrato.
 */
class Item(
    val tipo: Tipo, val nome: String, val no: No, val valor: String = "", val pista: String = "", val partes: List<String> = emptyList(),
    /** Está dentro de uma lista, e anda quando ela rola. */
    val naLista: Boolean = false,
) {
    var id = ""

    /** O que reconhece este item em outro dia. O `id` só vale nesta conversa. */
    var marca = ""

    /** O campo que este texto nomeia: quem escreve em “Cliente” quer o campo, e não a palavra. */
    var campo: Item? = null

    /** Dá para pôr um valor nele. */
    val preenche get() = tipo == Tipo.CAMPO || tipo == Tipo.ESCOLHA || tipo == Tipo.DATA

    fun escrito(): String {
        if (tipo == Tipo.TEXTO) return cortar(nome, 400)
        val partes = mutableListOf(id, tipo.nome)
        partes += if (nome.isNotEmpty()) cortar(nome, 200) else "(sem nome${if (pista.isEmpty()) "" else ": $pista"})"
        when {
            no.senha -> partes += "(senha: só a pessoa digita)"
            preenche && valor.isNotEmpty() -> partes += "= ${cortar(valor, 300)}"
            tipo == Tipo.CAMPO || tipo == Tipo.DATA -> partes += "(vazio)"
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
    val textos: List<String> = itens.flatMap { listOf(it.nome, if (it.preenche) it.valor else "") }
        .filter { it.isNotEmpty() }
    val normal: String = normalizar(textos.joinToString(" | "))

    /** O que muda quando a tela muda. */
    val forma: String = "$pacote\n" + itens.joinToString("\n") { "${it.tipo} ${it.nome} ${it.valor} ${it.no.ligado}" }

    /** O que está escrito no alto: nome da conversa, título da página. */
    val topo: String

    /** Não achei a barra do alto, e `topo` saiu do meio da página. Numa conversa, isso pode ser uma mensagem, e não um nome. */
    val topoIncerto: Boolean

    init {
        val nomes = itens.filter {
            (it.tipo == Tipo.TEXTO || it.tipo == Tipo.BOTAO) && it.nome.length > 1 && !SO_NAVEGA.matches(normalizar(it.nome))
        }
        fun nome(item: Item?) = item?.partes?.firstOrNull() ?: item?.nome // o nome vem junto de “online”, que muda sozinho
        val fixos = nomes.filter { !it.naLista } // a lista passa por baixo do título
        val certo = titulo { it.recurso.substringAfterLast('/') in TITULOS }
            ?: itens.firstOrNull { it.tipo == Tipo.BOTAO && VOLTA.containsMatchIn(normalizar(it.nome)) && it.no.caixa.base < foto.altura * 0.2 }
                ?.no?.let { volta -> titulo { it.caixa.esquerda > volta.caixa.esquerda && mesmaLinha(it, volta) } }
            ?: nome(fixos.filter { it.no.caixa.base < foto.altura * 0.16 }.maxByOrNull { it.no.caixa.largura })
        fun primeiro(de: List<Item>) = nome(de.filter { it.no.caixa.topo < foto.altura * 0.35 }.minByOrNull { it.no.caixa.topo })
        topo = certo ?: primeiro(fixos) ?: primeiro(nomes).orEmpty()
        topoIncerto = certo == null
    }

    /** O primeiro texto que serve, da esquerda para a direita. Vale o que está escrito, mesmo dentro de um botão com outro nome. */
    private fun titulo(serve: (No) -> Boolean): String? {
        val achados = mutableListOf<No>()
        fun juntar(no: No) {
            if (!no.visivel || no.rolavel || no.lista) return
            val texto = numaLinha(no.texto)
            if (!no.editavel && texto.length > 1 && serve(no) && !SO_NAVEGA.matches(normalizar(texto))) achados += no
            no.filhos.forEach(::juntar)
        }
        foto.raizes.forEach { raiz -> raiz.filhos.forEach(::juntar) }
        return achados.minWithOrNull(compareBy({ it.caixa.esquerda }, { it.caixa.topo }))?.let { numaLinha(it.texto) }
    }

    private companion object {
        val VOLTA = Regex("^(?:voltar|navegar para cima|back|navigate up)\\b")
        val SO_NAVEGA = Regex(
            "|voltar|navegar para cima|back|navigate up|(abrir )?menu.*|fechar|close|pesquisar.*|buscar.*|search.*|ajuda|" +
                "mais opcoes|more options|personalizar e controlar.*|customize and control.*|\\d+ guias? abertas?.*|\\d+ open tabs?.*|video ?chamada|video call|(ligacao|chamada)( de voz)?|voice call|camera|foto.*|" +
                "inicio|home|abrir a pagina inicial|compartilhar|nova guia|trocar ou fechar guias|ver \\d+ guias?|atualizar|" +
                "(sua|a) conexao.*",
        )

        /** Onde o WhatsApp escreve com quem é a conversa. */
        val TITULOS = setOf("conversation_contact_name")
    }
}

private fun mesmaLinha(a: No, b: No): Boolean {
    val juntos = minOf(a.caixa.base, b.caixa.base) - maxOf(a.caixa.topo, b.caixa.topo)
    return juntos * 2 > minOf(a.caixa.altura, b.caixa.altura)
}

// “há 8 min”, “21 h”, “18:41”, “online”: numa lista de conversas, isto muda sozinho, e a linha continua a mesma.
private val RELOGIO = Regex("(?i)\\b(?:h[áa] )?\\d+ ?(?:s|seg|segundos?|min|minutos?|h|horas?)\\b|\\b\\d{1,2}:\\d{2}\\b|\\b(?:agora|online)\\b")

/** Transforma o que o Android conta em uma lista curta, com nomes que não mudam de uma leitura para outra. */
class Leitor {
    private val conhecidos = mutableMapOf<String, String>()
    private var antes = emptyMap<String, String>() // na última leitura, a linha sem as horas -> a marca dela
    private var proximo = 1

    fun ler(foto: Foto): Tela {
        val itens = mutableListOf<Item>()
        foto.raizes.forEach { percorrer(it, itens, Vizinhos(), false) }
        val usaveis = itens.filter { it.tipo != Tipo.TEXTO }
        val vezes = mutableMapOf<String, Int>()
        fun cara(item: Item, nome: String) = "${foto.pacote} ${item.tipo} ${item.no.recurso} $nome"
        for (item in usaveis) item.marca = cara(item, normalizar(item.nome)).let { "$it #${vezes.merge(it, 1, Int::plus)}" }
        val marcas = usaveis.mapTo(mutableSetOf()) { it.marca }
        val semHora = usaveis.groupBy { cara(it, normalizar(it.nome.replace(RELOGIO, ""))) }.filterValues { it.size == 1 }.mapValues { it.value.single() }
        // Só mudou a hora? É a mesma linha, com o mesmo id: a IA ainda vai tocar nela pelo que viu há pouco.
        for ((linha, item) in semHora) {
            val velha = antes[linha] ?: continue
            if (item.marca !in conhecidos && velha !in marcas) conhecidos.remove(velha)?.let { conhecidos[item.marca] = it }
        }
        for (item in usaveis) item.id = conhecidos.getOrPut(item.marca) { "t${proximo++}" }
        antes = semHora.mapValues { it.value.marca }
        return Tela(foto, itens)
    }

    fun esquecer() {
        conhecidos.clear()
        antes = emptyMap()
    }

    /** O que está escrito em volta de quem não traz nome: na mesma linha, ou no único irmão que tem texto. */
    private class Vizinhos(val naLinha: String = "", val unico: String = "")

    private fun percorrer(no: No, saida: MutableList<Item>, perto: Vizinhos, naLista: Boolean) {
        if (!no.visivel || no.caixa.largura <= 0 || no.caixa.altura <= 0) {
            no.filhos.forEach { percorrer(it, saida, Vizinhos(), naLista) }
            return
        }
        val proprio = nomeProprio(no)
        val chave = if (no.clicavel && !no.editavel && !no.marcavel) umaChave(no) else null
        fun por(tipo: Tipo, nome: String, valor: String = "", partes: List<String> = emptyList()) {
            saida += Item(tipo, nome, no, valor, pista(no.recurso), partes, naLista)
        }
        when {
            no.editavel || no.senha || no.abre != Abre.NADA -> {
                val tipo = if (no.editavel || no.senha) Tipo.CAMPO else if (no.abre == Abre.CALENDARIO) Tipo.DATA else Tipo.ESCOLHA
                val escrito = if (tipo == Tipo.CAMPO) numaLinha(no.texto) else proprio.ifEmpty { textosDentro(no) }
                val rotulo = rotulo(no, escrito, saida)
                val emVolta = perto.naLinha.ifEmpty { rotulo?.nome.orEmpty() }.ifEmpty { perto.unico }
                val descricao = if (tipo == Tipo.CAMPO) numaLinha(no.descricao) else ""
                val nome = listOf(numaLinha(no.dica), descricao, emVolta, if (tipo == Tipo.CAMPO) "" else escrito).firstOrNull { it.isNotEmpty() }.orEmpty()
                // O navegador às vezes devolve o nome do campo no lugar do valor, ou depois dele: “50, Quantidade”. E o WhatsApp diz que há
                // “Mensagem” escrito no campo vazio, que se chama “Escrever mensagem”.
                val vazio = escrito == nome || escrito == emVolta || (no.dica.isEmpty() && escrito.none(Char::isDigit) && contem(escrito, descricao))
                val valor = if (no.senha || vazio) "" else esconderCodigos(escrito.removeSuffix(", $nome"))
                por(tipo, nome, valor)
                rotulo?.campo = saida.last()
                return
            }
            no.marcavel -> {
                val nome = proprio.ifEmpty { textosDentro(no) }.ifEmpty { perto.naLinha }.ifEmpty { perto.unico }
                return por(Tipo.CHAVE, nome, if (no.marcado) "sim" else "nao")
            }
            chave != null -> return por(Tipo.CHAVE, proprio.ifEmpty { textosDentro(no) }, if (chave.marcado) "sim" else "nao")
            no.clicavel -> {
                val textos = if (proprio.isEmpty()) partesDentro(no) else listOf(proprio)
                val nome = esconderCodigos(textos.joinToString(", "))
                val dentro = no.filhos.any(::temAcao)
                // Um fundo que só segura toques não é botão. O que há dentro dele aparece sozinho.
                if (nome.isNotEmpty() || !dentro) por(Tipo.BOTAO, nome, partes = if (textos.size > 1) textos else emptyList())
                if (dentro) no.filhos.forEach { soAcoes(it, saida, nome, naLista) }
                return
            }
        }
        if (no.rolavel) por(Tipo.LISTA, "")
        if (proprio.isNotEmpty() && saida.lastOrNull()?.nome != proprio) por(Tipo.TEXTO, esconderCodigos(proprio))
        for (filho in no.filhos) {
            val semNome = filho.marcavel || filho.editavel || filho.abre != Abre.NADA
            percorrer(filho, saida, if (semNome) vizinhos(filho, no.filhos) else Vizinhos(), naLista || no.lista)
        }
    }

    /** O texto à esquerda ou logo acima de um campo. Dois campos lado a lado podem ter os dois nomes escritos antes deles. */
    private fun rotulo(campo: No, escrito: String, antes: List<Item>): Item? {
        val caixa = campo.caixa
        val textos = antes.asReversed().dropWhile { it.preenche && mesmaLinha(it.no, campo) }.takeWhile { it.tipo == Tipo.TEXTO }.filterNot { fundo(it.no, campo) }
        return textos.firstOrNull { it.nome == escrito } ?: textos.firstOrNull { mesmaLinha(it.no, campo) && it.no.caixa.esquerda < caixa.esquerda } ?: textos.filter {
            val c = it.no.caixa
            caixa.topo - c.base in -caixa.altura..200 && c.esquerda < caixa.direita && c.direita > caixa.esquerda
        }.minByOrNull { caixa.topo - it.no.caixa.base }
    }

    /** O título de uma página ocupa a página inteira, e estaria “na mesma linha” de qualquer campo. */
    private fun fundo(texto: No, campo: No) = texto.caixa.altura > campo.caixa.altura * 3

    private fun vizinhos(no: No, irmaos: List<No>): Vizinhos {
        // Os botões ao lado do campo de uma conversa não são o nome dele. O que o programador lhe deu diz mais, e não muda.
        val soTexto = no.editavel && ":id/" in no.recurso && pista(no.recurso).isNotEmpty()
        val textos = irmaos.filter { it !== no && (no.marcavel || !fundo(it, no)) && !(soTexto && it.clicavel) }
            .map { it to textosDentro(it, comEle = true) }.filter { it.second.isNotEmpty() }
        val naLinha = textos.filter { mesmaLinha(it.first, no) }.joinToString(" ") { it.second }
        return Vizinhos(cortar(naLinha, 80), cortar(textos.singleOrNull()?.second.orEmpty(), 80))
    }

    /** Dentro de um botão, o texto já virou o nome dele. Faltam os outros botões. */
    private fun soAcoes(no: No, saida: MutableList<Item>, nome: String, naLista: Boolean) {
        if (age(no)) percorrer(no, saida, Vizinhos(nome), naLista) else no.filhos.forEach { soAcoes(it, saida, nome, naLista) }
    }

    private fun age(no: No) = no.clicavel || no.editavel || no.marcavel || no.senha || no.rolavel || no.abre != Abre.NADA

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

    private fun pista(recurso: String): String {
        val nome = recurso.substringAfterLast('/').replace(Regex("([a-z])([A-Z])"), "$1 $2").replace(Regex("[_\\-.]+"), " ")
        return if ("obfuscated" in nome || nome.length > 40) "" else nome.trim().lowercase()
    }
}
