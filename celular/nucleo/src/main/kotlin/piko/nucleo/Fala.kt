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

// Conforme a voz e a distância, o reconhecimento escreve o meu nome de um destes jeitos.
private val CHAMADO = Regex(
    "^(?:(?:ei|oi|ola|o|e|ai|hey|ok|okay|alo|fala|escuta) )?" +
        "(?:piko|pico|piku|picu|pikko|picco|pique|pica|piquo|kiko|quico|quiko|ico|iko|epico)(?: |$)",
)

// “O Piko abriu o banco” é assunto, e “ô Piko, abre o banco” é comigo. O reconhecimento às vezes escreve os dois sem acento.
private val PEDIDO = Regex(
    "^(?:me|abr[ae]|mand[ae]|envi[ae]|avis[ae]|lig[ae]|ligue|deslig[ae]|desligue|tir[ae]|toca|toque|coloca|coloque|poe|bot[ae]|procur[ae]|pesquis[ae]|" +
        "busca|busque|ach[ae]|mostr[ae]|le|leia|escrev[ae]|respond[ae]|marca|marque|cri[ae]|apag[ae]|apague|aument[ae]|abaix[ae]|diminu[ai]|faz|faca|pag[ae]|" +
        "pague|fech[ae]|volt[ae]|par[ae]|cancel[ae]|lembr[ae]|anot[ae]|pode|quero|preciso|vou|aprende|que horas|que dia|qual|quem|quanto|quando|onde|como)(?: |$)",
)

// Às vezes ele escreve no lugar do meu nome uma palavra de todo dia. Ela só vale com uma ordem logo depois: “bico, tira uma foto”.
private const val ORDEM =
    "(?:(?:me )?(?:abre|manda|envia|avisa|liga|desliga|tira|toca|coloca|bota|procura|pesquisa|busca|mostra|escreve|responde|apaga|aumenta|abaixa|" +
        "diminui|fecha|cancela|lembra|anota)|que horas|que dia|quanto (?:esta|e|custa))(?: |$)"
private val QUASE = Regex("^(?:bico|fico|rico|tico|picos|igo|(?:tem|em|hein) (?:pico|bico|fico|picos|kiko|tico))(?= $ORDEM)")
private val MANDA = Regex("^$ORDEM")
private val ESPACO = Regex("\\s+")

/**
 * Alguém falou, sem tocar em mim. Só é comigo se a frase começa pelo meu nome, ou por um dos `apelidos`: o que o reconhecimento escreve
 * quando esta pessoa me chama. Enquanto a frase não `acabou`, uma ou duas palavras ainda podem mudar, e o meu nome ainda pode aparecer
 * antes de uma ordem: às vezes ele só vem nas opções do fim.
 */
fun chamado(texto: String, acabou: Boolean, apelidos: Set<String> = emptySet()): Chamado {
    val limpo = normalizar(texto)
    val palavras = texto.trim().split(ESPACO)
    val nome = (CHAMADO.find(limpo) ?: QUASE.find(limpo))?.value?.trim() ?: apelidos.filter { "$limpo ".startsWith("$it ") }.maxByOrNull { it.length }
    val pedido = nome?.let { limpo.removePrefix(it).trim() }
    val assunto = palavras[0].lowercase() == "o" && if (pedido.isNullOrEmpty()) !acabou else !PEDIDO.containsMatchIn(pedido)
    if (nome == null || assunto) return if (acabou || palavras.size > 2 && !MANDA.containsMatchIn(limpo)) Chamado.Outro else Chamado.Talvez
    return Chamado.Comigo(palavras.drop(nome.split(' ').size).joinToString(" "))
}

sealed interface Chamado {
    data object Talvez : Chamado

    data object Outro : Chamado

    data class Comigo(val pedido: String) : Chamado
}

/**
 * Já ouvi o meu nome, e entendi o pedido até `antes`. Agora o texto mudou e o nome não está mais lá: o reconhecimento trocou essa palavra ou
 * a engoliu. O pedido começa onde começava.
 */
fun semONome(texto: String, antes: String): String {
    if (normalizar(antes).endsWith(" ${normalizar(texto)}")) return antes // engoliu também o começo do pedido
    val palavras = texto.trim().split(ESPACO)
    val primeira = normalizar(antes).substringBefore(' ')
    val onde = if (primeira.isEmpty()) 0 else palavras.take(3).indexOfFirst { normalizar(it) == primeira }
    return palavras.drop(maxOf(onde, 0)).joinToString(" ")
}

/** Como pedir algo ao Piko, conforme o que está ligado. */
fun comoPedir(boneco: Boolean, plano: Boolean, peloNome: Boolean): String {
    val nome = "diga “Piko” e o pedido, de uma vez"
    val ligue = "mostre o boneco ou ligue “Chamar pelo nome”"
    return when {
        boneco -> "Toque no boneco para falar. Segure para escrever ou desligar. Arraste para mudar de lugar." + if (peloNome) " Ou $nome." else ""
        plano -> "Peça assim na conversa com o Claude. Para falar direto comigo, ${if (peloNome) nome else ligue}."
        else -> "Para falar comigo, ${if (peloNome) nome else ligue}."
    }
}

/** O que a pessoa diz para eu saber como a voz dela chega ao reconhecimento. */
val PARA_APRENDER = listOf("Piko, que horas são?", "Piko, abre o WhatsApp", "Piko, liga a lanterna")

// Uma destas no lugar do meu nome me faria atender a toda hora.
private val DE_TODO_DIA = setOf("fico", "fica", "tipo", "isso", "aqui", "entao", "olha", "agora", "bom", "bem", "sim", "nao", "que", "pra", "para", "com", "uma")

/**
 * A pessoa disse esta `frase`, uma das PARA_APRENDER, e estes são os textos que o reconhecimento foi dando. O que ele escreveu no lugar do
 * meu nome? Null se o começo não veio.
 */
fun nomeOuvido(textos: List<String>, frase: String): String? {
    val pedido = normalizar(frase).split(' ')[1]
    return textos.asReversed().firstNotNullOfOrNull { texto ->
        val palavras = normalizar(texto).split(' ')
        palavras.take(maxOf(palavras.indexOf(pedido), 0)).joinToString(" ").takeIf { it.isNotEmpty() && it.length <= 20 }
    }
}

/** Dá para atender por este nome, sem atender quem não falou comigo? */
fun serveDeApelido(nome: String) = nome.length > 2 && nome !in DE_TODO_DIA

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
