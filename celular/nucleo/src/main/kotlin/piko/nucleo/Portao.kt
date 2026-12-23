package piko.nucleo

import kotlin.math.log10

/** O som do microfone: amostras por segundo, e quantas vêm de cada vez (20 ms). */
const val TAXA = 16_000
const val QUADRO = 320

private const val ACIMA = 9.0 // dB acima do barulho do lugar
private const val FECHA = 6.0
private const val PAUSA = 12 // quadros
private const val TOM = 0.6
private const val JANELA = QUADRO // 40 ms, com metade das amostras

/**
 * Percebe que alguém começou a falar, sem entender nada: o som subiu acima do barulho do lugar e tem um tom, como toda voz. Gasta quase
 * nada, e só depois disso vale a pena chamar quem entende.
 */
class Portao {
    private val som = FloatArray(JANELA) // os últimos 40 ms
    private val fortes = ArrayDeque(List(6) { false })
    private val vozes = ArrayDeque(List(12) { false })
    private var ultima = 0f
    private var chao = Double.NaN // o barulho do lugar, em dB
    private var falando = false
    private var quietos = 0

    /** Há quantos quadros ninguém fala. */
    var silencio = 0
        private set

    /** Recebe 20 ms de som. Devolve true quando uma fala começa, depois de uma pausa. */
    fun ouvir(quadro: ShortArray): Boolean {
        val nivel = guardar(quadro)
        if (chao.isNaN()) chao = nivel
        chao += if (nivel < chao) 0.3 * (nivel - chao) else if (falando) 0.1 else 0.2
        val forte = nivel > chao + ACIMA
        fortes.removeFirst()
        fortes += forte
        vozes.removeFirst()
        vozes += forte && temTom()
        silencio = if (falando) 0 else silencio + 1
        if (falando) {
            quietos = if (nivel < chao + FECHA) quietos + 1 else 0
            if (quietos >= PAUSA) recomecar()
            return false
        }
        falando = fortes.count { it } >= 4 && vozes.count { it } >= 3
        return falando
    }

    private fun recomecar() {
        falando = false
        quietos = 0
        fortes.indices.forEach { fortes[it] = false }
        vozes.indices.forEach { vozes[it] = false }
    }

    /** Guarda metade das amostras, que bastam para achar o tom, e devolve o volume sem os graves, onde mora o ronco de motor e vento. */
    private fun guardar(quadro: ShortArray): Double {
        som.copyInto(som, 0, QUADRO / 2)
        var soma = 0.0
        for (n in quadro.indices) {
            val agora = quadro[n] / 32768f
            val agudo = agora - 0.95f * ultima
            soma += agudo * agudo
            if (n % 2 == 1) som[JANELA - QUADRO / 2 + n / 2] = (agora + ultima) / 2
            ultima = agora
        }
        return 10 * log10(soma / quadro.size + 1e-10)
    }

    /** O som se repete entre 80 e 400 vezes por segundo? */
    private fun temTom(): Boolean {
        val meio = som.average().toFloat()
        var total = 1e-9
        for (v in som) total += (v - meio) * (v - meio)
        for (passo in 20 until 100) {
            var soma = 0f
            for (n in 0 until JANELA - passo) soma += (som[n] - meio) * (som[n + passo] - meio)
            if (soma / total / (1 - passo.toDouble() / JANELA) > TOM) return true
        }
        return false
    }
}
