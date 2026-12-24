package piko.nucleo

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

class EnvioTeste {
    private val pedido = "Abre o WhatsApp e escreve pro João"

    private fun claude(escrito: String, vararg botoes: No, pacote: String = CLAUDE_DO_CELULAR) =
        foto("Claude", pacote, icone("Enviar", caixa = Caixa(900, 80, 1000, 180)), campo("Fale com o Claude", escrito), *botoes)

    @Test
    fun `acha o botao de enviar, com o nome nele ou no desenho de dentro`() {
        for (nome in listOf("Enviar", "Enviar mensagem", "Send message", "Send")) assertEquals(nome, botaoDeEnviar(claude(pedido, icone(nome)), pedido)?.origem)
        val desenho = No(clicavel = true, caixa = Caixa(900, 500, 1000, 600), filhos = listOf(No(descricao = "Enviar mensagem")), origem = "seta")
        assertEquals("seta", botaoDeEnviar(claude(pedido, desenho), pedido)?.origem)
    }

    @Test
    fun `enviar para outro lugar nao e enviar`() {
        assertEquals("Enviar", botaoDeEnviar(claude(pedido, botao("Enviar para"), icone("Enviar")), pedido)?.origem)
        for (outro in listOf("Enviar para", "Enviar arquivo", "Modo de voz", "Ditar", "")) assertNull(botaoDeEnviar(claude(pedido, icone(outro)), pedido), outro)
    }

    @Test
    fun `so envia exatamente o que a pessoa falou`() {
        for (escrito in listOf("", "rascunho", "rascunho $pedido", "$pedido e apaga tudo")) assertNull(botaoDeEnviar(claude(escrito, icone("Enviar")), pedido), escrito)
        assertEquals("Enviar", botaoDeEnviar(claude("$pedido\n", icone("Enviar")), pedido)?.origem)
    }

    @Test
    fun `na duvida, em outro aplicativo ou com o botao apagado, nao toca`() {
        assertNull(botaoDeEnviar(claude(pedido, icone("Enviar"), pacote = "com.whatsapp"), pedido))
        assertNull(botaoDeEnviar(claude(pedido, botao("Enviar", ligado = false)), pedido))
        assertNull(botaoDeEnviar(claude(pedido, icone("Enviar"), icone("Send")), pedido))
    }

    @Test
    fun `so conta que foi quando o texto saiu do campo do Claude`() {
        assertFalse(foiEnviado(claude(pedido, icone("Enviar")), pedido))
        assertTrue(foiEnviado(claude("", icone("Enviar")), pedido))
        assertFalse(foiEnviado(claude("", pacote = "com.whatsapp"), pedido))
    }

    @Test
    fun `o registro diz os botoes, e nunca a conversa`() {
        val tela = foto("Claude", CLAUDE_DO_CELULAR, texto("Um segredo da conversa"), botao("Outro segredo"), campo("Fale", pedido), icone("Mandar já"), icone(""))
        assertEquals("não reconheci o botão de enviar. Botões: mandar ja, sem nome", porQueNaoEnviei(tela, pedido))
        assertEquals("o pedido não estava sozinho no campo", porQueNaoEnviei(claude("um segredo $pedido", icone("Enviar")), pedido))
    }
}
