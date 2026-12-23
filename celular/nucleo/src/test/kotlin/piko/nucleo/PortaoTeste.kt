package piko.nucleo

import java.util.Random
import kotlin.math.PI
import kotlin.math.sin
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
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
    fun `conta o silencio depois de cada fala, e uma pausa entre as palavras nao conta`() {
        val portao = Portao()
        portao.passar(som(1.0, 0.001), som(0.5, 0.001, 0.05, 130.0), som(0.15, 0.001), som(0.5, 0.001, 0.05, 130.0))
        assertEquals(0, portao.silencio)
        portao.passar(som(1.0, 0.001))
        assertTrue(portao.silencio in 30..45, "${portao.silencio}")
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
            "Piko" to "", "ô Pico" to "", "PICO, abre o Pix" to "abre o Pix", "Kiko Liga a lanterna" to "Liga a lanterna", "epico Tira uma foto" to "Tira uma foto",
            "é pico Tira uma foto" to "Tira uma foto", "ô Piko, dá um toque nele" to "dá um toque nele", "o pico abre o banco" to "abre o banco",
        )
        for ((frase, pedido) in casos) {
            assertEquals(Chamado.Comigo(pedido), chamado(frase, acabou = true), frase)
            assertEquals(Chamado.Comigo(pedido), chamado(frase, acabou = false), frase)
        }
        val outras = listOf(
            "liga a lanterna", "eu falei com o Piko ontem", "típico dele", "picolé de limão", "picou a cebola", "fico em casa", "", "O pico da montanha é bem alto",
            "o Piko abriu o banco", "O Kiko falou que vem", "Igor, abre a porta",
        )
        for (frase in outras) assertEquals(Chamado.Outro, chamado(frase, acabou = true), frase)
    }

    @Test
    fun `uma palavra de todo dia no lugar do meu nome so vale com uma ordem logo depois`() {
        val casos = mapOf(
            "bico Tira uma foto" to "Tira uma foto", "fico Que horas são" to "Que horas são", "Picos Liga a lanterna" to "Liga a lanterna",
            "rico Quanto está o dólar hoje" to "Quanto está o dólar hoje", "tem pico Abre a câmera" to "Abre a câmera", "Igo me lembra de comprar pão" to "me lembra de comprar pão",
        )
        for ((frase, pedido) in casos) {
            assertEquals(Chamado.Comigo(pedido), chamado(frase, acabou = true), frase)
            assertEquals(Chamado.Comigo(pedido), chamado(frase, acabou = false), frase)
        }
        val outras = listOf(
            "fico em casa amanhã", "fico me perguntando", "rico é outra coisa", "bico de pato", "tem pico de energia aqui", "Picos fica no Piauí", "fico até ligar a lanterna",
            "eu fico abre a porta", "fico ligado",
        )
        for (frase in outras) assertEquals(Chamado.Outro, chamado(frase, acabou = true), frase)
    }

    @Test
    fun `cada pessoa pode ter um apelido para mim, que e como a voz dela chega`() {
        val apelidos = setOf("igor", "e igor")
        assertEquals(Chamado.Comigo("Liga a lanterna"), chamado("Igor Liga a lanterna", acabou = false, apelidos))
        assertEquals(Chamado.Comigo("que horas são"), chamado("É Igor que horas são", acabou = true, apelidos))
        assertEquals(Chamado.Comigo("abre o Pix"), chamado("Piko, abre o Pix", acabou = true, apelidos))
        assertEquals(Chamado.Outro, chamado("Igora vai", acabou = true, apelidos))
    }

    @Test
    fun `descobre o apelido pelas frases que a pessoa diz para eu aprender`() {
        val (horas, abre, liga) = PARA_APRENDER
        assertEquals("igor", nomeOuvido(listOf("Igor", "Igor Que", "Que horas são"), horas), "o texto final perdeu o nome, e o do meio tinha")
        assertEquals("pico", nomeOuvido(listOf("pico", "pico abre o", "pico abre o WhatsApp"), abre))
        assertEquals("e pico", nomeOuvido(listOf("É pico Liga a lanterna"), liga))
        assertNull(nomeOuvido(listOf("Liga a", "Liga a lanterna"), liga), "o começo não veio")
        assertNull(nomeOuvido(listOf("outra conversa bem diferente"), liga))
        assertNull(nomeOuvido(emptyList(), liga))
        assertTrue(serveDeApelido("igor") && serveDeApelido("e igor"))
        for (comum in listOf("fico", "tipo", "oi", "é")) assertFalse(serveDeApelido(normalizar(comum)), comum)
    }

    @Test
    fun `o pedido fica inteiro quando o reconhecimento muda ou engole o nome`() {
        assertEquals("abre o WhatsApp", semONome("abre o WhatsApp", antes = "abre o"))
        assertEquals("Liga a lanterna", semONome("Igor Liga a lanterna", antes = "Liga a"))
        assertEquals("Igor Liga a lanterna", semONome("Igor Liga a lanterna", antes = ""), "sem saber onde o pedido começa, não corta nada")
        assertEquals("abra o WhatsApp", semONome("abra o WhatsApp", antes = "abre o"))
        assertEquals("que horas são?", semONome("horas são", antes = "que horas são?"))
    }

    @Test
    fun `no comeco da frase, espera mais um pouco antes de desistir`() {
        for (frase in listOf("", "que", "pi", "ei", "eu falei")) assertEquals(Chamado.Talvez, chamado(frase, acabou = false), frase)
        assertEquals(Chamado.Outro, chamado("eu falei com", acabou = false))
        assertEquals(Chamado.Talvez, chamado("liga a lanterna", acabou = false), "o meu nome às vezes só vem nas opções do fim")
        assertEquals(Chamado.Talvez, chamado("O pico", acabou = false), "pode ser o da montanha")
        assertEquals(Chamado.Comigo(""), chamado("O pico", acabou = true))
    }
}
