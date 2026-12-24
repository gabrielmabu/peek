package piko.nucleo

import java.io.File
import kotlin.test.Test
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class VoltaTeste {
    private val passagens = mutableListOf<Passagem>()

    /** Uma troca comum: a tela que estava na frente sai, e outra chega. */
    private fun vai(segundo: Int, de: String, para: String) {
        if (de.isNotEmpty()) passagens += Passagem(segundo * 1000L, de, "Tela", false)
        if (para.isNotEmpty()) passagens += Passagem(segundo * 1000L + 30, para, "Tela", true)
    }

    private fun volta(segundo: Int) = deixouOBanco(passagens, segundo * 1000L, { it == "banco" }, { it == "inicio" })

    @Test
    fun `com o banco na frente, espera o tempo que for`() {
        assertFalse(volta(0)) // ainda não aconteceu nada
        vai(0, "inicio", "banco")
        assertFalse(volta(5))
        assertFalse(volta(3600))
    }

    @Test
    fun `na tela inicial, volta em poucos segundos`() {
        vai(0, "inicio", "banco")
        vai(100, "banco", "inicio")
        assertFalse(volta(104))
        assertTrue(volta(109))
    }

    @Test
    fun `passar pela tela inicial para ir a outro banco nao conta`() {
        vai(0, "inicio", "banco")
        vai(100, "banco", "inicio")
        vai(105, "inicio", "banco")
        assertFalse(volta(400))
    }

    @Test
    fun `ir copiar a chave e voltar ao banco nao liga o Piko no meio`() {
        vai(0, "inicio", "banco")
        vai(100, "banco", "whatsapp")
        assertFalse(volta(150))
        vai(155, "whatsapp", "banco")
        assertFalse(volta(1000))
        vai(1000, "banco", "whatsapp")
        assertFalse(volta(1050))
        assertTrue(volta(1061))
    }

    @Test
    fun `do banco direto para o Claude, volta em poucos segundos`() {
        vai(0, "inicio", "banco")
        vai(100, "banco", CLAUDE_DO_CELULAR)
        assertFalse(volta(104))
        assertTrue(volta(109))
        // Voltou ao banco antes disso: continua fora.
        vai(110, CLAUDE_DO_CELULAR, "banco")
        assertFalse(volta(900))
    }

    @Test
    fun `copiou a chave e foi ao Claude, conta desde que saiu do banco`() {
        vai(0, "inicio", "banco")
        vai(100, "banco", "whatsapp")
        vai(105, "whatsapp", CLAUDE_DO_CELULAR)
        assertFalse(volta(107))
        assertTrue(volta(109))
    }

    @Test
    fun `com o banco ao lado do Claude, espera`() {
        vai(0, "inicio", "banco")
        vai(10, "", CLAUDE_DO_CELULAR)
        assertFalse(volta(900))
        vai(900, "banco", "")
        assertTrue(volta(909))
    }

    @Test
    fun `com o celular bloqueado, espera, e na volta ao banco continua fora`() {
        vai(0, "inicio", "banco")
        vai(100, "banco", "")
        assertFalse(volta(5000))
        vai(5000, "", "banco")
        assertFalse(volta(6000))
        vai(6000, "banco", "")
        vai(7000, "", "inicio")
        assertTrue(volta(7010))
    }

    @Test
    fun `duas telas do banco sao o mesmo banco`() {
        vai(0, "inicio", "banco")
        passagens += Passagem(50_000, "banco", "Tela", false)
        passagens += Passagem(50_050, "banco", "Pix", true)
        passagens += Passagem(50_400, "banco", "Tela", false) // o Android conta de novo quando ela some de vez
        assertFalse(volta(900))
    }

    @Test
    fun `na tela dividida, o banco ao lado ainda conta`() {
        vai(0, "inicio", "banco")
        vai(10, "", "whatsapp")
        assertFalse(volta(900))
        vai(900, "banco", "")
        assertTrue(volta(961))
    }

    @Test
    fun `a linha do cabo no LEIA-ME e a mesma que o aplicativo manda`() {
        assertTrue(LINHA_DO_CABO in File("../README.md").readText())
        assertFalse('\n' in LINHA_DO_CABO)
    }

    @Test
    fun `se o banco nem abriu, volta do mesmo jeito`() {
        vai(0, "", "inicio")
        assertTrue(volta(9))
    }
}
