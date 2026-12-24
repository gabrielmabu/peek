package piko.nucleo

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray

/** O que a pessoa disse, e o rastro curto do que foi feito. Quem anota é o código, e não a IA. */
class Passo(val dito: String, val feito: List<String> = emptyList())

/** Algo que a pessoa ensinou, passo a passo, e pode pedir de novo pelo nome. */
class Rotina(val nome: String, val passos: List<Passo>)

private const val MAX_ROTINAS = 40
private const val MAX_FEITO = 12
private const val PARADO = 600_000L

fun escreverRotinas(rotinas: List<Rotina>): String = buildJsonArray {
    for (rotina in rotinas) addJsonObject {
        put("nome", rotina.nome)
        putJsonArray("passos") {
            for (passo in rotina.passos) addJsonObject {
                put("dito", passo.dito)
                putJsonArray("feito") { passo.feito.forEach { add(it) } }
            }
        }
    }
}.toString()

fun lerRotinas(texto: String): List<Rotina> = try {
    (Json.parseToJsonElement(texto) as? JsonArray).orEmpty().filterIsInstance<JsonObject>().map { lida ->
        fun escrito(de: JsonObject, campo: String) = (de[campo] as? JsonPrimitive)?.content.orEmpty()
        val passos = (lida["passos"] as? JsonArray).orEmpty().filterIsInstance<JsonObject>()
            .map { p -> Passo(escrito(p, "dito"), (p["feito"] as? JsonArray).orEmpty().map { (it as JsonPrimitive).content }) }
        Rotina(escrito(lida, "nome"), passos)
    }
} catch (_: IllegalArgumentException) {
    emptyList()
}

/** A rotina com esse nome. Dá para dizer só uma parte dele, se não houver dúvida. */
fun acharRotina(nome: String, rotinas: List<Rotina>): Rotina? {
    val procurado = normalizar(nome)
    return rotinas.firstOrNull { normalizar(it.nome) == procurado } ?: rotinas.filter { contem(nome, it.nome) || contem(it.nome, nome) }.singleOrNull()
}

/**
 * A rotina que está sendo feita agora. `feito` é o que já rodou nela, para quem precisar continuar do meio. `lembrar` acompanha o botão
 * que manda ou aprova: é logo depois dele que uma IA costuma achar que acabou.
 */
class Seguindo(val rotina: Rotina, val desde: Long) {
    val feito = mutableListOf<String>()
    var ultima = desde

    /** O que reconhece esta rotina, neste lugar, entre os botões que a pessoa liberou. */
    fun chave(botao: String) = "${botao.substringBeforeLast('\n')}\n$DA_ROTINA${normalizar(rotina.nome)}"

    fun lembrete() = "este é um passo da rotina “${rotina.nome}”, que só acaba no último: “${rotina.passos.last().dito}”. Se ainda falta, continue agora, na tela, sem " +
        "perguntar nem parar para contar. Se era o último, veja se deu certo e use terminar"
}

/** Como começa, na lista dos botões liberados, o nome de uma rotina inteira. Nenhum botão que eu aceite começa assim. */
const val DA_ROTINA = "rotina "

// Quem mandou fazer mais alguma coisa na mesma frase precisa da IA: “aprende a pagar a luz: abre o banco”.
private val VOU_ENSINAR = Regex("(?:(?:piko|pico) )?(?:(?:eu )?(?:vou|quero) (?:te|lhe) ensinar|aprend[ae]) (?:a|como|como se|o|uma rotina chamada) (.+)")

private val CHAMOU = Regex("(?i)^\\s*(?:piko|pico)\\s*[,!]?\\s+")

/** “Vou te ensinar a mandar o bom dia”: devolve o nome da rotina, ou null. */
fun querEnsinar(texto: String): String? {
    if (texto.replace(CHAMOU, "").trim().trimEnd('.', '!').any { it in ",;:.!?\n" }) return null
    val nome = VOU_ENSINAR.matchEntire(normalizar(texto))?.groupValues?.get(1)?.takeIf { it.split(' ').size <= 7 } ?: return null
    // O nome volta como foi dito, com os acentos: são as últimas palavras da frase.
    return texto.trim().trimEnd('.', '!').split(Regex("\\s+")).takeLast(nome.split(' ').size).joinToString(" ")
}

enum class Ordem { ACABOU, APAGA, CANCELA }

private val ACABOU = Regex("(?:pronto|acabou|acabei|terminei|e so isso|so isso|e isso|fim|pode guardar|pode salvar)")
private val APAGA = Regex("(?:apaga|apague|tira|tire|desfaz) (?:o|esse) (?:ultimo|passo|ultimo passo)")
private val CANCELA = Regex("(?:cancela|cancelar|esquece|nao salva|nao guarda|deixa pra la|desisto)(?: isso| tudo| a aula| a rotina)?")
private val ENFEITE = Regex("^(?:(?:piko|pico|ta|ok|certo) )+| (?:piko|pico)$")

/** A frase inteira manda na aula, e não é um passo dela. “Pronto, agora clica em enviar” é passo. */
fun ordemDaAula(texto: String): Ordem? {
    val limpo = normalizar(texto).replace(ENFEITE, "")
    return when {
        ACABOU.matches(limpo) -> Ordem.ACABOU
        APAGA.matches(limpo) -> Ordem.APAGA
        CANCELA.matches(limpo) -> Ordem.CANCELA
        else -> null
    }
}

private val SEGREDO = Regex("(?i)(\\bsenha\\b(?:\\s+(?:é|e|do|da|de|:))*\\s+)\\S+")

/** Senha, cartão e documento ficam cobertos no que a pessoa ditou. */
fun cobrir(dito: String): String =
    if (NAO_SE_GUARDA.containsMatchIn(normalizar(dito))) dito.replace(SEGREDO, "$1••••").replace(Regex("\\d"), "•") else dito

/**
 * Uma aula: a pessoa vai falando, o Piko vai fazendo, e cada passo fica guardado na hora. Abrir um banco, desligar ou cair não perde o
 * que já foi ensinado. `licencas`: em que aplicativos ela deixou mexer, no cartão, até a aula acabar.
 */
class Ensino(val nome: String, private val memoria: Memoria, private val relogio: () -> Long = { System.nanoTime() / 1_000_000 }) {
    private val antiga = memoria.rotinas.firstOrNull { normalizar(it.nome) == normalizar(nome) }
    private val passos = mutableListOf<Passo>()
    private var dito = "" // o passo de agora, enquanto não acabou
    private val feito = mutableListOf<String>()
    private var corrigindo = false
    private var sozinho = false // ninguém me contou o que ela disse, e o passo leva o nome do que foi feito
    private var ultima = relogio()
    val licencas = mutableSetOf<String>()

    /** Algo na tela mudou neste passo, ou se tentou e não deu. */
    var mexeu = false
        private set
    var tentou = false
        private set
    val aberto get() = dito.isNotEmpty()
    val velho get() = relogio() - ultima > PARADO

    /** A lista que a pessoa vê. */
    val lista: List<String> get() = agora().map { it.dito }

    private fun agora() = if (aberto && mexeu) passos + Passo(dito, feito.toList()) else passos.toList()

    /** Começa um passo. Se o de antes ainda está aberto, porque faltou algo, a frase continua ele. “Não, a outra” conserta o último. */
    fun ouviu(texto: String) {
        ultima = relogio()
        val limpo = cortar(cobrir(numaLinha(texto)), 300)
        if (!aberto && normalizar(limpo).startsWith("nao ") && passos.isNotEmpty()) {
            dito = "${passos.removeAt(passos.lastIndex).dito.trimEnd('.')}. $limpo"
            corrigindo = true
        } else {
            dito = if (aberto) "${dito.trimEnd('.')}. $limpo" else limpo
        }
    }

    /** Ela dita ao Claude, e ele me conta cada passo. Um novo fecha o de antes, menos o que falhou, que a frase dela conserta. */
    fun contaram(texto: String) {
        fechar(perguntou = false)
        ouviu(texto)
    }

    /** Uma ferramenta deu certo. O que ela fez só aparece se `oque` disser. `pedido` é o passo, quando a pessoa já o deu ao pedir a aula. */
    fun fez(oque: String, pedido: String) {
        ultima = relogio()
        if (sozinho && oque.isNotEmpty()) fechar(perguntou = false)
        if (!aberto) {
            val disse = pedido.lines().last()
            ouviu(disse.ifBlank { oque.ifEmpty { return } })
            sozinho = disse.isBlank()
        }
        mexeu = true
        if (oque.isNotEmpty() && feito.size < MAX_FEITO && feito.lastOrNull() != oque) feito += oque
        guardar()
    }

    fun naoDeu() {
        tentou = true
    }

    /** Acabou a vez do Piko. O que mexeu em algo vira passo. Pergunta ou falha deixam o passo aberto, e só conversa some. */
    fun fechar(perguntou: Boolean): Boolean {
        ultima = relogio()
        if (!aberto || perguntou || !mexeu && tentou) return false
        val virou = mexeu || corrigindo
        if (virou) passos += Passo(dito, feito.toList())
        limparPasso()
        guardar()
        return virou
    }

    private fun limparPasso() {
        dito = ""
        feito.clear()
        mexeu = false
        tentou = false
        corrigindo = false
        sozinho = false
    }

    /** Tira o passo de agora, ou o último que virou passo. Devolve o que ele dizia. */
    fun apagarUltimo(): String? {
        ultima = relogio()
        val era = if (aberto) dito.also { limparPasso() } else passos.removeLastOrNull()?.dito
        guardar()
        return era
    }

    /** Devolve a rotina que ficou, ou null se nada foi ensinado. */
    fun acabar(): Rotina? {
        fechar(perguntou = false)
        limparPasso()
        guardar()
        return Rotina(nome, passos.toList()).takeIf { passos.isNotEmpty() }
    }

    /** A pessoa não quis. Se havia uma com este nome, ela volta. */
    fun desistir() {
        limparPasso()
        passos.clear()
        guardar()
    }

    private fun guardar() {
        val outras = memoria.rotinas.filter { normalizar(it.nome) != normalizar(nome) }
        val esta = agora().takeIf { it.isNotEmpty() }?.let { Rotina(nome, it) } ?: antiga
        memoria.rotinas = (outras + listOfNotNull(esta)).takeLast(MAX_ROTINAS)
    }
}

/** O que a IA precisa saber enquanto a pessoa ensina. */
fun Ensino.recado() = "Ela está ensinando “$nome”, e eu anoto. " +
    (if (lista.isEmpty()) "" else "Até aqui: ${lista.withIndex().joinToString(" ") { (n, dito) -> "${n + 1}. $dito" }} ") +
    "Faça só o que ela acabou de dizer, agora, e nada além. Não adiante passos nem pergunte o que vem depois. Pergunte só se faltar um dado deste passo."

internal const val PRIMEIRO_PASSO = "Vamos lá. Diga o primeiro passo, e eu faço na hora. Quando acabar, diga “pronto”."
internal const val E_AGORA = "E agora?"

/** O que dizer quando a aula acaba. */
internal fun fimDaAula(rotina: Rotina?): String {
    if (rotina == null) return "Não guardei nada, porque não houve nenhum passo."
    val passos = if (rotina.passos.size == 1) "1 passo" else "${rotina.passos.size} passos"
    return "Aprendi “${rotina.nome}”, com $passos. Para eu repetir, é só pedir pelo nome."
}
