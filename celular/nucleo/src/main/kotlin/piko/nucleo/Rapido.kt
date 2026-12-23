package piko.nucleo

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale

/**
 * Um pedido que não precisa de IA: roda na hora, sem custo e sem internet. Só vale quando a frase inteira é o comando:
 * “abre o banco e manda um Pix” vai para a IA. Sem `ferramenta`, é só falar.
 */
class Rapido(val fala: String, val ferramenta: String = "", val dados: JsonObject = JsonObject(emptyMap()))

private val ENFEITE = Regex("^(?:piko|pico|por favor|agora|entao|ai|e|a|o) |(?: por favor| pra mim| para mim| ai| agora)$")

private fun tecla(qual: String) = "tecla" to buildJsonObject { put("qual", qual) }

private fun ajuste(oQue: String) = "ajustar" to buildJsonObject { put("o_que", oQue) }

private fun rolar(direcao: String) = "rolar" to buildJsonObject { put("direcao", direcao); put("alvo", "") }

private fun foto(camera: String) = "tirar_foto" to buildJsonObject { put("camera", camera); put("segundos", 3) }

private val REGRAS = listOf(
    "(?:volta|volte|voltar)(?: uma tela| (?:pra|para a) tela anterior)?" to (tecla("voltar") to "Voltei."),
    "(?:vai |volta |vamos )?(?:(?:pra|pro|para a|para o) )?(?:tela inicial|tela de inicio|inicio)" to (tecla("inicio") to "Pronto."),
    "(?:abre|mostra|puxa)(?: as)?(?: minhas)? notificacoes" to (tecla("notificacoes") to "Aqui estão."),
    "(?:abre|mostra)(?: os)? (?:aplicativos|apps) (?:abertos|recentes)" to (tecla("recentes") to "Aqui estão."),
    "(?:liga|ligue|acende|acenda)(?: a)? lanterna" to (ajuste("ligar_lanterna") to "Liguei a lanterna."),
    "(?:desliga|desligue|apaga|apague)(?: a)? lanterna" to (ajuste("desligar_lanterna") to "Desliguei a lanterna."),
    "(?:aumenta|aumente|sobe) o (?:volume|som)(?: mais)?(?: um pouco)?" to (ajuste("aumentar_volume") to "Aumentei."),
    "(?:abaixa|abaixe|baixa|diminui|diminua) o (?:volume|som)(?: mais)?(?: um pouco)?" to (ajuste("abaixar_volume") to "Abaixei."),
    "(?:tira|corta|desliga) o som|mudo" to (ajuste("tirar_o_som") to "Tirei o som."),
    "(?:pausa|pause|para|continua|continue|solta|toca)(?: a| o)? (?:musica|video|audio|podcast)" to (ajuste("tocar_ou_pausar") to ""),
    "(?:pula|passa)(?: a| essa)? musica|proxima musica" to (ajuste("proxima_musica") to ""),
    "(?:volta (?:a|pra) )?musica anterior" to (ajuste("musica_anterior") to ""),
    "(?:rola|role|desce|desca)(?: mais)?(?: a tela| a pagina)?(?: (?:pra|para) baixo)?(?: mais)?" to (rolar("baixo") to ""),
    "(?:sobe|suba)(?: mais)?(?: a tela| a pagina)?(?: mais)?|(?:rola|role)(?: a tela)? (?:pra|para) cima" to (rolar("cima") to ""),
    "(?:tira|tire|bate|bata)(?: uma| a)? foto" to (foto("tras") to "Tirei a foto. Está na galeria."),
    "(?:tira|tire|bate|bata)(?: uma| a)? selfie|(?:tira|tire)(?: uma)? foto (?:minha|de mim)" to (foto("frente") to "Tirei a selfie. Está na galeria."),
).map { (padrao, oQue) -> Regex(padrao) to oQue }

private val AVISAR = Regex(
    "me (?:avisa|avise|lembra|lembre|chama|chame|acorda) (?:daqui a|daqui|em|dentro de) (meia|\\w+) ?(minutos?|horas?)?( e meia)?" +
        "(?: (?:de|para|pra|que) (.+))?",
)
private val ABRIR = Regex("(?:abre|abra|abrir)(?: o| a| os| as| meu| minha)?(?: app| aplicativo)?(?: do| da| de)? (.+)")
private val NUMEROS = "zero um dois tres quatro cinco seis sete oito nove dez onze doze treze quatorze quinze".split(" ")
    .withIndex().associate { it.value to it.index } + mapOf("uma" to 1, "duas" to 2, "vinte" to 20, "trinta" to 30, "quarenta" to 40, "meia" to 30)
private val PORTUGUES = Locale.forLanguageTag("pt-BR")

fun interpretar(texto: String, aplicativos: List<App>, agora: LocalDateTime = LocalDateTime.now()): Rapido? {
    var limpo = normalizar(texto)
    while (true) limpo = limpo.replace(ENFEITE, "").trim().takeIf { it != limpo } ?: break
    if (Regex("que horas sao|que hora e|me diz as horas").matches(limpo)) {
        val hora = mapOf(0 to "É meia-noite", 1 to "É 1 hora", 12 to "É meio-dia")[agora.hour] ?: "São ${agora.hour} horas"
        return Rapido(hora + if (agora.minute == 0) "." else " e ${agora.minute}.")
    }
    if (Regex("que dia (?:e|e hoje|e que e hoje)|qual a data(?: de hoje)?").matches(limpo)) {
        return Rapido("Hoje é ${agora.format(DateTimeFormatter.ofPattern("EEEE, d 'de' MMMM", PORTUGUES))}.")
    }
    REGRAS.firstOrNull { it.first.matches(limpo) }?.second?.let { (acao, fala) -> return Rapido(fala, acao.first, acao.second) }
    AVISAR.matchEntire(limpo)?.let { return avisar(texto, it.groupValues) }
    val nome = ABRIR.matchEntire(limpo)?.groupValues?.get(1) ?: return null
    val app = aplicativos.filter { normalizar(it.nome) == (APELIDOS[nome] ?: nome) }.singleOrNull() ?: return null
    return Rapido("Abri o ${app.nome}.", "abrir_app", buildJsonObject { put("nome", app.nome) })
}

/** “Me lembra em 10 minutos de ligar pra Ana.” Na dúvida, fica com a IA. */
private fun avisar(texto: String, partes: List<String>): Rapido? {
    val (_, numero, unidade, eMeia, recado) = partes
    val n = numero.toIntOrNull() ?: NUMEROS[numero] ?: return null
    if ((numero == "meia") != (unidade == "hora" && eMeia.isEmpty() && n == 30) || (n != 30 && unidade.isEmpty())) return null
    val minutos = (if (numero == "meia" || unidade.isEmpty() || unidade.startsWith("minuto")) n else n * 60) +
        if (eMeia.isNotEmpty() && unidade.startsWith("hora")) 30 else 0
    if (minutos !in 1..24 * 60) return null
    // O recado volta com os acentos de quem falou: são as últimas palavras da frase.
    val nome = if (recado.isEmpty()) "Piko" else texto.trim().split(Regex("\\s+")).takeLast(recado.split(' ').size).joinToString(" ").trimEnd('.', '!', '?')
    val dados = buildJsonObject { put("hora", ""); put("minutos", minutos); put("nome", nome) }
    return Rapido("Certo, aviso em $minutos ${if (minutos == 1) "minuto" else "minutos"}.", "alarme", dados)
}
