package piko.nucleo

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.time.LocalDateTime
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue

class ConversaTeste {
    private val apps = listOf(App("Nubank", "com.nu.production"), App("WhatsApp", "com.whatsapp"), App("Câmera", "com.camera"))
    private val agora = LocalDateTime.of(2026, 12, 23, 9, 5)

    private fun rapido(texto: String) = interpretar(texto, apps, agora)

    @Test
    fun `comando inteiro roda sem IA`() {
        val casos = mapOf(
            "Volta" to "tecla voltar", "Piko, volta para a tela inicial" to "tecla inicio", "liga a lanterna, por favor" to "ajustar ligar_lanterna",
            "Apaga a lanterna" to "ajustar desligar_lanterna", "aumenta o som" to "ajustar aumentar_volume", "pausa a música" to "ajustar tocar_ou_pausar",
            "desce mais" to "rolar baixo ", "tira uma selfie" to "tirar_foto frente 3", "Tira uma foto." to "tirar_foto tras 3",
            "abre o Nubank" to "abrir_app Nubank", "abre o zap" to "abrir_app WhatsApp", "abre a câmera" to "abrir_app Câmera",
            "me avisa em 10 minutos" to "alarme  10 Piko", "Me lembra daqui a uma hora e meia de ligar pra Ângela!" to "alarme  90 ligar pra Ângela",
            "me lembra em meia hora de tirar o bolo" to "alarme  30 tirar o bolo",
        )
        for ((frase, esperado) in casos) {
            val r = rapido(frase)
            assertEquals(esperado, r?.let { "${it.ferramenta} ${it.dados.values.joinToString(" ") { v -> v.jsonPrimitive.content }}" }, frase)
            assertNull(FERRAMENTAS.getValue(r!!.ferramenta).problema(r.dados), frase)
        }
        assertEquals("São 9 horas e 5.", rapido("que horas são?")!!.fala)
        for ((hora, dita) in listOf(0 to "É meia-noite.", 1 to "É 1 hora.", 12 to "É meio-dia.", 13 to "São 13 horas.")) {
            assertEquals(dita, interpretar("que horas são", emptyList(), LocalDateTime.of(2026, 12, 23, hora, 0))!!.fala)
        }
        assertEquals("Hoje é quarta-feira, 23 de dezembro.", rapido("que dia é hoje?")!!.fala)
    }

    @Test
    fun `o que tem mais de um passo vai para a IA`() {
        for (frase in listOf("abre o Nubank e manda um pix pra Maria", "abre o boleto", "tira uma foto e manda pra Maria", "volta e apaga a mensagem", "me lembra amanhã de pagar", "oi")) {
            assertNull(rapido(frase), frase)
        }
    }

    @Test
    fun `voz so autoriza o que nao e dinheiro, e com a frase certa`() {
        val enviar = Cartao("Enviar?", emptyList())
        val salvar = Cartao("Tocar em “Salvar”?", emptyList())
        val pix = Cartao("Fazer este Pix?", emptyList(), soToque = true)
        assertEquals(true, respostaFalada("Pode enviar.", enviar))
        assertEquals(true, respostaFalada("Piko, manda!", enviar))
        assertNull(respostaFalada("sim", enviar))
        assertEquals(true, respostaFalada("sim", salvar))
        assertNull(respostaFalada("sim, mas depois eu vejo", salvar))
        for (frase in listOf("sim", "pode", "pode enviar", "manda", "confirmo", "faz o pix")) assertNull(respostaFalada(frase, pix), frase)
        for (cartao in listOf(enviar, salvar, pix)) assertEquals(false, respostaFalada("não", cartao))
        assertTrue(mandouParar("Para, Piko!") && mandouParar("cancela") && !mandouParar("para a Maria"))
        // O que ele manda dizer tem de servir.
        for (cartao in listOf(enviar, salvar)) assertEquals(true, respostaFalada(cartao.senhaFalada, cartao))
    }

    @Test
    fun `nao com explicacao e correcao, e nunca autoriza`() {
        val enviar = Cartao("Enviar?", emptyList())
        for (frase in listOf("Não, é às 9", "Piko, não, manda pro João", "não, pode enviar")) {
            assertTrue(corrige(frase), frase)
            assertNull(respostaFalada(frase, enviar), frase)
        }
        for (frase in listOf("não", "não pode", "pode enviar", "é às 9", "")) assertTrue(!corrige(frase), frase)
    }

    @Test
    fun `cartao falado diz o que importa`() {
        val cartao = Cartao("Enviar?", listOf("Para" to "Maria Silva", "Mensagem" to "Chego às 8"))
        assertEquals("Enviar? Para: Maria Silva. Mensagem: Chego às 8.", cartao.falado())
    }

    @Test
    fun `acha o contato pelo som do nome`() {
        val agenda = listOf(
            Contato("Ana Victoria", "11 91111-1111"), Contato("Victor Hugo", "11 92222-2222"), Contato("Luiz", "11 93333-3333"),
            Contato("Luiz Souza", "11 94444-4444"), Contato("Mãe", "11 95555-5555"), Contato("Luiz", "+55 11 93333-3333"),
        )
        fun achar(nome: String) = acharContatos(nome, agenda).map { it.nome }
        assertEquals(listOf("Victor Hugo"), achar("Vitor Hugo"))
        assertEquals(listOf("Luiz", "Luiz Souza"), achar("Luis"))
        assertEquals(listOf("Luiz Souza"), achar("souza luiz"))
        assertEquals(listOf("Mãe"), achar("mae"))
        assertEquals(emptyList(), achar("Pedro"))
        assertEquals(emptyList(), achar(""))
    }

    private class PresencaDeMentira : Presenca {
        val falas = mutableListOf<String>()
        val fim = CountDownLatch(1)
        var espera = false

        override fun comecou() = Unit

        override fun passo(texto: String) = Unit

        override fun dizer(frase: String) {
            falas += frase
        }

        override fun terminou(esperaResposta: Boolean) {
            espera = esperaResposta
            fim.countDown()
        }
    }

    private class CerebroDeMentira(private val respostas: () -> Cerebro.Resposta?) : Cerebro {
        override val contexto = 0
        val recebidas = mutableListOf<String>()

        override fun comecar(pedido: String, abertura: (nova: Boolean) -> String) = pessoa(abertura(true))

        override fun pessoa(texto: String) {
            recebidas += texto
        }

        override fun resultados(lista: List<Cerebro.Resultado>, recado: String) = Unit

        override fun responder() = respostas()

        override fun cancelar() = Unit

        override fun recomecar() = Unit
    }

    private fun conversar(texto: String, cerebro: Cerebro?, memoria: Memoria = MemoriaDeMentira()): Pair<CelularDeMentira, PresencaDeMentira> {
        val celular = CelularDeMentira(foto("Tela inicial", "com.android.launcher3", botao("Telefone")))
        val presenca = PresencaDeMentira()
        Conversa(celular, PessoaDeMentira(), memoria, presenca) { cerebro }.ouvir(texto)
        assertTrue(presenca.fim.await(5, TimeUnit.SECONDS))
        return celular to presenca
    }

    @Test
    fun `sem chave, os comandos prontos funcionam e o resto explica`() {
        val (celular, presenca) = conversar("liga a lanterna", null)
        assertEquals(listOf("ajustar ligar_lanterna"), celular.feitos)
        assertEquals(listOf("Liguei a lanterna."), presenca.falas)
        assertTrue("Falta a chave" in conversar("manda um pix pra Maria", null).second.falas.single())
    }

    @Test
    fun `mandou so abrir o banco, ele sai antes de o banco abrir, sem gastar IA`() {
        val (celular, presenca) = conversar("abre o Banco Teste", null, MemoriaDeMentira().apply { desligo = emptyMap() })
        assertEquals(listOf("sair de cena Banco Teste: "), celular.feitos)
        assertEquals(emptyList(), presenca.falas)
        assertEquals(listOf("abrir Banco Teste"), conversar("abre o Banco Teste", null).first.feitos)
    }

    @Test
    fun `pergunta reabre o microfone, e erro e dito em voz alta`() {
        val pergunta = CerebroDeMentira { Cerebro.Resposta("De quanto é o Pix?", emptyList(), Cerebro.Fim.NORMAL) }
        assertTrue(conversar("manda um pix pra Maria", pergunta).second.espera)
        val caiu = CerebroDeMentira { throw SemRede() }
        val (_, presenca) = conversar("manda um pix pra Maria", caiu)
        assertEquals(listOf("Não consegui: não consegui falar com o modelo. Confira a internet."), presenca.falas)
    }

    @Test
    fun `resposta com chamadas usa as ferramentas`() {
        var volta = 0
        val cerebro = CerebroDeMentira {
            if (volta++ == 0) Cerebro.Resposta("", listOf(Cerebro.Chamada("1", "tecla", json("""{"qual":"inicio"}"""))), Cerebro.Fim.NORMAL)
            else Cerebro.Resposta("Pronto.", emptyList(), Cerebro.Fim.NORMAL)
        }
        val (celular, presenca) = conversar("fecha tudo isso aí pra mim que eu cansei", cerebro)
        assertEquals(listOf("tecla INICIO"), celular.feitos)
        assertEquals(listOf("Pronto."), presenca.falas)
        assertEquals(JsonObject(emptyMap()), Rapido("x").dados)
    }
}
