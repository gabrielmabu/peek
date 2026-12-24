package piko.nucleo

import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import java.time.LocalDateTime
import java.time.format.DateTimeParseException

/**
 * O recado de quem está ocupado. Não passa por nenhuma IA: é um texto fixo, que a pessoa leu e aprovou, e vai uma vez para cada um que escrever,
 * até a hora marcada. Por isso serve para qualquer contato, e o atendente, que conversa, não.
 */
data class Recado(
    /** `{nome}` vira o primeiro nome do contato. */
    val texto: String = "", val apps: Set<String> = emptySet(), val ate: LocalDateTime? = null, val menos: List<String> = emptyList(),
    /** Quando foi ligado, em milissegundos: o que chegou antes não recebe. */
    val desde: Long = 0,
    /** Quem já recebeu, pelo nome. O código da notificação não serve: um aplicativo pode usar o mesmo em conversas diferentes. */
    val foram: List<String> = emptyList(),
) {
    fun vale(agora: LocalDateTime) = texto.isNotBlank() && apps.isNotEmpty() && ate != null && agora.isBefore(ate)

    /** Esta mensagem recebe o recado agora? */
    fun serve(n: Notificacao, agora: LocalDateTime) = vale(agora) && n.app.pacote in apps && Regras.conversa(n.app.pacote) && n.responde && !n.grupo && !n.minha &&
        n.de.isNotBlank() && n.textos.any { it.isNotBlank() } && podeLer(n) && (n.quando == 0L || n.quando >= desde - FOLGA) &&
        menos.none { normalizar(it) == normalizar(semConta(n.de)) } && marca(n) !in foram && foram.size < MAX_FORAM

    fun avisado(n: Notificacao) = copy(foram = foram + marca(n))

    val quantos get() = foram.size

    private fun marca(n: Notificacao) = "${n.app.pacote} ${normalizar(semConta(n.de))}"
}

const val MAX_RECADO = 300
private const val FOLGA = 60_000L // o relógio de quem mandou pode não bater com o deste celular
private const val MAX_FORAM = 200
private const val MAIS_LONGE = 15L
private const val NOME = "{nome}"

/** Algumas versões contam as mensagens no título: “Ana (2 mensagens)”. */
private fun semConta(nome: String) = nome.replace(Regex("\\s*\\(\\d+ [^)]*\\)\\s*$"), "")

private val TRATAMENTO = setOf("dona", "seu", "sr", "sra", "dr", "dra", "tio", "tia", "prof", "professor", "professora", "padre", "pastor")
private val NAO_E_NOME = setOf(
    "loja", "mercado", "mercadinho", "supermercado", "padaria", "farmacia", "restaurante", "lanchonete", "bar", "posto", "oficina", "deposito",
    "distribuidora", "empresa", "escola", "clinica", "hotel", "pousada", "condominio", "igreja", "cliente", "fornecedor", "vendedor", "vendedora",
    "entregador", "suporte", "atendimento", "sac", "grupo", "casa", "trabalho", "novo", "nova", "contato",
)

/**
 * Como chamar o contato, ou vazio. Só pelo nome que está na agenda, no WhatsApp: nos outros, quem escolhe o nome é quem escreve. `fora` é a
 * palavra que marca os clientes dela, e não é o nome de ninguém.
 */
fun chamarPor(n: Notificacao, fora: String = ""): String {
    if (!salvo(n)) return ""
    val palavras = semConta(n.de).split(Regex("[^\\p{L}'’]+")).filter { it.isNotEmpty() }
        .dropWhile { fora.isNotBlank() && contem(it, fora) }
    val primeira = palavras.firstOrNull() ?: return ""
    val quais = if (normalizar(primeira) in TRATAMENTO) palavras.take(2).takeIf { it.size == 2 } ?: return "" else listOf(primeira)
    if (normalizar(primeira) in NAO_E_NOME || quais.last().length < 2 || quais.last().length > 20) return ""
    return quais.joinToString(" ") { p -> if (p.all { it.isUpperCase() } || p.all { it.isLowerCase() }) p.lowercase().replaceFirstChar { it.uppercase() } else p }
}

/** O recado pronto para esta pessoa. Sem nome, a frase se fecha: “Oi, {nome}!” vira “Oi!”. */
fun recadoPara(texto: String, nome: String): String {
    if (nome.isNotEmpty()) return texto.replace(NOME, nome)
    return texto.replace(Regex(",?\\s*\\{nome\\}"), "").trimStart(' ', ',', '!', '.', ':', '-').replaceFirstChar { it.uppercase() }
}

/** Confere o recado e diz o que há de errado, ou null. */
fun erroDoRecado(texto: String): String? = when {
    recadoPara(texto, "").isBlank() -> "falta o texto do recado"
    texto.length > MAX_RECADO -> "o recado passou de $MAX_RECADO letras. Encurte"
    '{' in texto.replace(NOME, "") || '}' in texto.replace(NOME, "") -> "no recado, só {nome} pode ficar entre chaves"
    Regras.delicada(texto) || NAO_SE_GUARDA.containsMatchIn(normalizar(texto)) -> "o recado vai para qualquer um, e não pode falar de dinheiro, senha ou documento, nem levar link"
    else -> null
}

fun lerAte(texto: String, agora: LocalDateTime): LocalDateTime = lerQuando(texto, agora).also {
    if (it.isAfter(agora.plusDays(MAIS_LONGE))) throw NaoDeu("o recado vale por até $MAIS_LONGE dias")
}

fun cartaoDoRecado(r: Recado, apps: List<String>, agora: LocalDateTime, atende: Boolean): Cartao {
    val detalhes = mutableListOf(
        "Recado" to recadoPara(r.texto, "Ana"),
        "Para" to "qualquer um que escrever, uma vez para cada. Grupos não",
        "Onde" to apps.joinToString(", "),
        "Até" to quandoFalado(r.ate!!, agora),
    )
    if (NOME in r.texto) detalhes += "O nome" to "é o da sua agenda. Quem não está nela recebe sem nome"
    if (r.menos.isNotEmpty()) detalhes += "Menos" to r.menos.joinToString(", ")
    if (atende) detalhes += "O atendente" to "espera, e volta quando o recado acabar"
    return Cartao("Responder sozinho com este recado?", detalhes, soToque = true, sim = "Ligar")
}

fun escreverRecado(r: Recado): String = buildJsonObject {
    put("texto", r.texto)
    putJsonArray("apps") { r.apps.forEach { add(it) } }
    put("ate", r.ate?.toString().orEmpty())
    putJsonArray("menos") { r.menos.forEach { add(it) } }
    put("desde", r.desde)
    putJsonArray("foram") { r.foram.forEach { add(it) } }
}.toString()

/** Um guardado estragado volta desligado. */
fun lerRecado(texto: String): Recado {
    val lido = try {
        Json.parseToJsonElement(texto) as? JsonObject
    } catch (_: SerializationException) {
        null
    } ?: return Recado()
    fun dito(campo: String) = (lido[campo] as? JsonPrimitive)?.contentOrNull.orEmpty()
    fun lista(campo: String) = (lido[campo] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }.orEmpty()
    val ate = try {
        LocalDateTime.parse(dito("ate"))
    } catch (_: DateTimeParseException) {
        return Recado()
    }
    return Recado(dito("texto"), lista("apps").toSet(), ate, lista("menos"), (lido["desde"] as? JsonPrimitive)?.longOrNull ?: 0, lista("foram"))
}
