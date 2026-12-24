package piko.nucleo

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull

/** A página pública do projeto. O Piko do Windows publica no mesmo lugar, e a etiqueta diz de quem é cada versão. */
const val PAGINA_DAS_VERSOES = "https://api.github.com/repos/gabrielmabu/piko/releases?per_page=50"
private const val ONDE_BAIXAR = "https://github.com/gabrielmabu/piko/releases/download/celular-v"
private val ETIQUETA = Regex("celular-v(\\d{1,4})\\.(\\d{1,4})\\.(\\d{1,4})")

/** Uma versão publicada do Piko para celular, e onde está o arquivo dela. */
class Versao(val nome: String, val arquivo: String)

private fun partes(versao: String) = versao.split('.').map { it.toIntOrNull() ?: 0 }

private fun maior(uma: String, outra: String) =
    partes(uma).zip(partes(outra)).firstOrNull { (a, b) -> a != b }?.let { (a, b) -> a > b } == true

/**
 * A versão mais nova do que a que `tenho`, ou null. Rascunho, versão de teste e o que é do Windows ficam de fora, e o arquivo só
 * vale se estiver na página do projeto. Quem confere a assinatura é o aplicativo, com o arquivo na mão.
 */
fun versaoNova(resposta: String, tenho: String, onde: String = ONDE_BAIXAR): Versao? {
    val lista = try {
        Json.parseToJsonElement(resposta) as? JsonArray
    } catch (_: IllegalArgumentException) {
        null
    }
    var melhor: Versao? = null
    for (versao in lista.orEmpty()) {
        if (versao !is JsonObject || versao.sim("draft") || versao.sim("prerelease")) continue
        val nome = ETIQUETA.matchEntire(versao.texto("tag_name"))?.value?.removePrefix("celular-v") ?: continue
        val arquivo = (versao["assets"] as? JsonArray).orEmpty().filterIsInstance<JsonObject>().map { it.texto("browser_download_url") }
            .singleOrNull { it.startsWith(onde) && it.endsWith(".apk") } ?: continue
        if (maior(nome, melhor?.nome ?: tenho)) melhor = Versao(nome, arquivo)
    }
    return melhor
}

private fun JsonObject.texto(campo: String) = (this[campo] as? JsonPrimitive)?.content.orEmpty()

private fun JsonObject.sim(campo: String) = (this[campo] as? JsonPrimitive)?.booleanOrNull == true

/** Uma versão baixada só entra se for mesmo o Piko, mais nova e assinada por quem assinou a que está aqui. Devolve o problema, ou vazio. */
fun problemaDaVersao(pacote: String?, meuPacote: String, codigo: Long, meuCodigo: Long, assinaturas: Set<String>, minhas: Set<String>) = when {
    pacote != meuPacote -> "o arquivo baixado não é o Piko"
    codigo <= meuCodigo -> "a versão baixada não é mais nova"
    assinaturas.isEmpty() || assinaturas != minhas -> "a assinatura não é a do Piko que está aqui"
    else -> ""
}

/** Trocar o aplicativo fecha o Piko: só quando ninguém o usa, e nunca com um banco aberto. */
fun horaDeInstalar(telaAcesa: Boolean, trabalhando: Boolean, esperandoOBanco: Boolean) = !telaAcesa && !trabalhando && !esperandoOBanco
