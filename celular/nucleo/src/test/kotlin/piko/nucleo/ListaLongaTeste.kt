package piko.nucleo

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class ListaLongaTeste {
    private fun junta(paraCima: Boolean, vararg pedacos: List<String>) = ListaLonga(paraCima).apply { pedacos.forEach { juntar(it) } }.linhas

    @Test
    fun `emenda os pedacos sem repetir nem perder`() {
        assertEquals(listOf("a", "b", "c", "d", "e"), junta(false, listOf("a", "b", "c"), listOf("b", "c", "d"), listOf("d", "e")))
        assertEquals(listOf("a", "b", "c", "d"), junta(true, listOf("c", "d"), listOf("b", "c"), listOf("a", "b")))
        assertEquals(listOf("oi", "oi", "tudo bem?", "oi"), junta(false, listOf("oi", "oi"), listOf("oi", "tudo bem?", "oi")), "mensagem igual conta duas vezes")
        assertEquals(listOf("a", "há 1 min", "b", "há 2 min", "c"), junta(false, listOf("a", "há 1 min", "b"), listOf("há 2 min", "b", "c")))
    }

    // --- pela ferramenta ---

    private val pessoa = PessoaDeMentira()
    private var parte = 0

    /** Uma lista que mostra `cabem` linhas por vez e anda de `passo` em `passo`. */
    private fun celular(todas: List<String>, comeco: Int = 0, cabem: Int = 5, passo: Int = 4, pacote: String = "br.teste.loja"): CelularDeMentira {
        parte = comeco
        fun tela() = foto(
            "Loja", pacote, botao("Carrinho", caixa = Caixa(0, 0, 300, 100)),
            No(rolavel = true, lista = true, caixa = Caixa(0, 200, 1080, 2000), filhos = todas.drop(parte).take(cabem).mapIndexed { n, t -> texto(t, Caixa(40, 220 + n * 100, 1000, 300 + n * 100)) }),
            botao("Início", caixa = Caixa(0, 2200, 300, 2380)),
        )
        val celular = CelularDeMentira(tela())
        celular.aoRolar = { _, direcao ->
            val antes = parte
            parte = if (direcao == Direcao.BAIXO) minOf(parte + passo, maxOf(todas.size - cabem, 0)) else maxOf(parte - passo, 0)
            celular.tela = tela()
            parte != antes
        }
        return celular
    }

    private fun ler(celular: CelularDeMentira, direcao: String = "baixo", ate: String = "") =
        Ferramentas(celular, pessoa, MemoriaDeMentira()).apply { novoPedido("lê os produtos da loja") }.chamar("ler_lista", """{"direcao":"$direcao","ate":"$ate"}""")

    private fun linhas(saida: Saida) = Regex("produto \\d+").findAll(saida.texto).map { it.value }.toList()

    @Test
    fun `le a lista inteira de uma vez, na ordem, sem o que fica parado em volta`() {
        val todas = (1..33).map { "produto $it" }
        val saida = ler(celular(todas))
        assertEquals(todas, linhas(saida))
        assertTrue("\"conteudo_da_tela\"" in saida.texto && "até o fim" in saida.feito, saida.texto)
        assertFalse("Carrinho" in saida.texto || "Início" in saida.texto)
        assertEquals(todas, linhas(ler(celular(todas, comeco = 28), "cima")), "de baixo para cima, a ordem continua a da lista")
    }

    @Test
    fun `para onde foi pedido, quando fica longa demais e quando a pessoa mexe`() {
        val todas = (1..1000).map { "produto $it" }
        assertEquals("produto 12", linhas(ler(celular(todas), ate = "produto 12")).first { it == "produto 12" })
        assertTrue(linhas(ler(celular(todas), ate = "produto 12")).size < 20)
        val longa = ler(celular(todas))
        assertTrue("ainda há mais" in longa.feito && linhas(longa).size in 100..300, longa.feito)

        val celular = celular(todas)
        val rola = celular.aoRolar!!
        celular.aoRolar = { no, direcao -> rola(no, direcao).also { if (parte > 8) celular.tocou = true } }
        val mexeu = ler(celular)
        assertTrue("mexeu" in mexeu.feito && linhas(mexeu).size < 30, mexeu.feito)
    }

    @Test
    fun `sem lista, ou num guardador de senhas, nao le`() {
        assertTrue(ler(CelularDeMentira(foto("Loja", "br.teste.loja", botao("Oi")))).erro)
        assertTrue(ler(celular((1..9).map { "produto $it" }, pacote = "com.x8bit.bitwarden")).let { it.erro && linhas(it).isEmpty() })
    }

    @Test
    fun `se outro aplicativo abre no meio, o que ele mostra nao entra`() {
        val celular = celular((1..50).map { "produto $it" })
        val rola = celular.aoRolar!!
        celular.aoRolar = { no, direcao -> rola(no, direcao).also { if (parte > 8) celular.tela = foto("Bitwarden", "com.x8bit.bitwarden", texto("segredo")) } }
        val saida = ler(celular)
        assertFalse("segredo" in saida.texto, saida.texto)
        assertTrue("outra tela" in saida.feito, saida.feito)
    }
}
