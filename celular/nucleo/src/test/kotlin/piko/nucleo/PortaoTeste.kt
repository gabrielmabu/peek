package piko.nucleo

import java.util.Random
import kotlin.math.PI
import kotlin.math.sin
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class PortaoTeste {
    private val acaso = Random(7)

    /** Som de tantos segundos: chiado e, se for o caso, uma voz, que é um tom com os múltiplos dele. */
    private fun som(segundos: Double, chiado: Double, voz: Double = 0.0, tom: Double = 130.0) = List((segundos * TAXA / QUADRO).toInt()) { q ->
        ShortArray(QUADRO) { n ->
            val t = (q * QUADRO + n).toDouble() / TAXA
            val fala = (1..12).sumOf { sin(2 * PI * tom * it * t) / it } * voz
            ((fala + acaso.nextGaussian() * chiado) * 32767).toInt().coerceIn(-32768, 32767).toShort()
        }
    }

    /** Em que quadros abriu. */
    private fun Portao.passar(vararg partes: List<ShortArray>) = partes.toList().flatten().mapIndexedNotNull { n, q -> n.takeIf { ouvir(q) } }

    @Test
    fun `abre logo que alguem fala, uma vez por fala`() {
        for ((nome, voz) in mapOf("grave" to 95.0, "comum" to 130.0, "aguda" to 290.0)) {
            val abriu = Portao().passar(som(2.0, 0.001), som(1.5, 0.001, 0.05, voz), som(0.5, 0.001), som(1.0, 0.001, 0.05, voz), som(1.0, 0.001))
            assertEquals(2, abriu.size, "$nome: $abriu")
            assertTrue(abriu[0] in 100..110 && abriu[1] in 200..210, "$nome: $abriu")
        }
    }

    @Test
    fun `barulho sem voz nao abre, nem quando aumenta`() {
        assertEquals(emptyList(), Portao().passar(som(3.0, 0.001), som(3.0, 0.05), som(3.0, 0.001), som(3.0, 0.2)))
        assertEquals(emptyList(), Portao().passar(List(100) { ShortArray(QUADRO) }), "nem o silêncio total")
    }

    @Test
    fun `no barulho, a voz abre se for mais alta que ele`() {
        assertEquals(1, Portao().passar(som(3.0, 0.005), som(1.0, 0.005, 0.2)).size)
        assertEquals(0, Portao().passar(som(3.0, 0.05), som(1.0, 0.05, 0.01)).size)
    }

    // --- o nome ---

    @Test
    fun `so e comigo quando comeca pelo meu nome`() {
        val casos = mapOf(
            "Piko, liga a lanterna" to "liga a lanterna", "pico manda um oi pro João" to "manda um oi pro João", "Ei, Piko, que horas são?" to "que horas são?",
            "Piko" to "", "ô Pico" to "", "PICO, abre o Pix" to "abre o Pix",
        )
        for ((frase, pedido) in casos) {
            assertEquals(Chamado.Comigo(pedido), chamado(frase, acabou = true), frase)
            assertEquals(Chamado.Comigo(pedido), chamado(frase, acabou = false), frase)
        }
        for (frase in listOf("liga a lanterna", "eu falei com o Piko ontem", "típico dele", "picolé de limão", "picou a cebola", "fico em casa", "")) {
            assertEquals(Chamado.Outro, chamado(frase, acabou = true), frase)
        }
    }

    @Test
    fun `no comeco da frase, espera mais um pouco antes de desistir`() {
        for (frase in listOf("", "que", "pi", "ei", "eu falei")) assertEquals(Chamado.Talvez, chamado(frase, acabou = false), frase)
        assertEquals(Chamado.Outro, chamado("eu falei com", acabou = false))
        assertFalse(chamado("o Piko já sabe", acabou = false) == Chamado.Outro)
    }
}
