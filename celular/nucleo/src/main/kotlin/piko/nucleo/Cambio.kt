package piko.nucleo

import kotlin.math.roundToLong

/** Quanto vale um dólar, até a primeira consulta do dia dar certo. É o de 22/12/2026. */
const val DOLAR = 5.66

/** O último dólar de venda do Banco Central. O pedido não leva nada de quem pergunta. */
const val PAGINA_DO_DOLAR = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.1/dados/ultimos/1?formato=json"

private val VALOR = Regex("\"valor\"\\s*:\\s*\"?(\\d{1,3}\\.\\d{1,6})")

/** A resposta é `[{"data":"22/12/2026","valor":"5.6635"}]`. Devolve null se não for isso, ou se não parecer o preço de um dólar. */
fun lerDolar(resposta: String): Double? = VALOR.find(resposta)?.groupValues?.get(1)?.toDoubleOrNull()?.takeIf { it in 1.0..50.0 }

/** As IAs cobram em dólar. Aqui aparece em reais, sem os impostos. */
fun gastoEmReais(dolares: Double, dolar: Double): String {
    val centavos = (dolares * dolar * 100).roundToLong()
    return if (centavos < 1) "menos de 1 centavo" else "cerca de ${emReais(centavos)}"
}
