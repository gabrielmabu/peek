package piko.nucleo

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import java.time.LocalDateTime
import java.util.concurrent.TimeUnit
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class RelatorTeste {
    private val guardados = mutableListOf<String>()
    private val somados = mutableListOf<Int>()
    private var relogio = 0L
    private val relator = Relator(
        gasto = { _, entrada, _, _, _ -> somados += entrada },
        agora = { LocalDateTime.of(2026, 12, 23, 15, 3) }, relogio = { relogio.also { relogio += 1500 } }, guardar = { guardados += it },
    )
    private val presenca = PresencaDeMentira()

    /** Uma IA que segue um roteiro e gasta. */
    private inner class Roteiro(private vararg val passos: Cerebro.Resposta) : Cerebro {
        private var n = 0
        override val contexto = 0
        override fun comecar(pedido: String, abertura: (nova: Boolean) -> String) { abertura(true) }
        override fun pessoa(texto: String) = Unit
        override fun resultados(lista: List<Cerebro.Resultado>, recado: String) = Unit
        override fun responder(): Cerebro.Resposta {
            relator.somar("claude-sonnet-5-6", 1000, 9000, 0, 100)
            return passos[n++]
        }
        override fun cancelar() = Unit
        override fun recomecar() = Unit
    }

    private fun chama(nome: String, json: String) = Cerebro.Resposta("", listOf(Cerebro.Chamada("1", nome, Json.parseToJsonElement(json).jsonObject)), Cerebro.Fim.NORMAL)

    private fun conversar(celular: CelularDeMentira, texto: String, cerebro: Cerebro?): String {
        Conversa(celular, PessoaDeMentira(), MemoriaDeMentira(), presenca, relator) { cerebro }.ouvir(texto)
        assertTrue(presenca.fim.await(5, TimeUnit.SECONDS))
        return guardados.single()
    }

    @Test
    fun `cada pedido vira um texto com os passos, o cartao, o tempo e o gasto`() {
        val celular = CelularDeMentira(foto("WhatsApp", "com.whatsapp", texto("Ana Moura"), campo("Mensagem", "Oi"), icone("Enviar")))
        val relato = conversar(
            celular, "manda oi pra Ana no 11 98765-4321 pelo whatsapp",
            Roteiro(
                chama("tocar", """{"alvo":"Anexar","segurar":false}"""), chama("tocar", """{"alvo":"Enviar","segurar":false}"""),
                Cerebro.Resposta("Mandei para a Ana.", emptyList(), Cerebro.Fim.NORMAL),
            ),
        ).lines()
        assertTrue(relato[0].startsWith("23/12 15:03, "), relato[0])
        assertEquals("Você: manda oi pra Ana no …4321 pelo whatsapp", relato[1])
        assertTrue(relato[2].startsWith("1. tocar Anexar → NÃO DEU: não achei “Anexar” na tela ("), relato[2])
        assertTrue(relato[3].startsWith("   Na tela: WhatsApp | Ana Moura | t1 campo Mensagem = Oi"), relato[3])
        assertEquals("Cartão “Enviar?” Para: Ana Moura, Mensagem: Oi. Resposta: sim", relato[4])
        assertTrue(relato[5].startsWith("2. tocar Enviar → toquei em Enviar, e a mensagem foi ("), relato[5])
        assertEquals("Piko: Mandei para a Ana.", relato[6])
        assertEquals("   Na tela: WhatsApp | Ana Moura | t1 campo Mensagem (vazio) | t2 botão Enviar", relato[7])
        assertEquals("IA: claude-sonnet-5-6, 3 chamadas, 30000 lidos (27000 repetidos), 300 escritos, cerca de R$ 0,07", relato[8])
        assertEquals(listOf(1000, 1000, 1000), somados)
    }

    @Test
    fun `mensagem que foi sem perguntar tambem fica anotada`() {
        val celular = CelularDeMentira(conversa("Ana Moura", "Chego já"))
        val passos = Roteiro(chama("tocar", """{"alvo":"Enviar","segurar":false}"""), Cerebro.Resposta("Mandei para a Ana.", emptyList(), Cerebro.Fim.NORMAL))
        val memoria = MemoriaDeMentira().apply { diretos = setOf("com.whatsapp") }.apply { liberados = diretos }
        Conversa(celular, PessoaDeMentira(), memoria, presenca, relator) { passos }.ouvir("avisa a Ana que eu chego já")
        assertTrue(presenca.fim.await(5, TimeUnit.SECONDS))
        assertTrue("Mandei sem perguntar. Para: Ana Moura, Mensagem: Chego já" in guardados.single().lines(), guardados.single())
    }

    @Test
    fun `o que ha num banco nao entra no registro`() {
        val banco = CelularDeMentira(foto("Banco Teste", "br.teste.banco", texto("Saldo R$ 1.234,56"), botao("Extrato")))
        val relato = conversar(
            banco, "qual o meu saldo no banco teste?",
            Roteiro(chama("tocar", """{"alvo":"Saldo total","segurar":false}"""), Cerebro.Resposta("Não achei.", emptyList(), Cerebro.Fim.NORMAL)),
        )
        assertFalse("1.234" in relato, relato)
        assertTrue("Banco Teste, que eu não anoto" in relato, relato)
    }

    @Test
    fun `comando rapido que nao deu passa para a IA, e o que a pessoa negou nao passa`() {
        val celular = CelularDeMentira(foto("Início", "com.android.launcher3", botao("Telefone")))
        val relato = conversar(celular, "abre a loja", Roteiro(Cerebro.Resposta("A loja não abriu. Quer tentar de novo?", emptyList(), Cerebro.Fim.NORMAL)))
        assertTrue("1. abrir_app Loja → NÃO DEU" in relato, relato)
        assertTrue("\nPiko: A loja não abriu. Quer tentar de novo?\n" in relato, relato)
        assertEquals("A loja não abriu. Quer tentar de novo?", presenca.falas.joinToString(" "))
    }
}
