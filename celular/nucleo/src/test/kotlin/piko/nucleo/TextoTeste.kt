package piko.nucleo

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class TextoTeste {
    @Test
    fun `gasto da IA aparece em reais, pelo dolar do Banco Central`() {
        assertEquals(5.6635, lerDolar("[{\"data\":\"22/12/2026\",\"valor\":\"5.6635\"}]"))
        for (estranha in listOf("", "[]", "<html>fora do ar</html>", "[{\"valor\":\"0.0\"}]", "[{\"valor\":\"900.10\"}]")) assertEquals(null, lerDolar(estranha), estranha)
        assertEquals("cerca de R$ 0,07", gastoEmReais(0.0117, 5.6635))
        assertEquals("cerca de R$ 1.133,00", gastoEmReais(200.0, 5.665))
        assertEquals("menos de 1 centavo", gastoEmReais(0.0005, 5.6635))
    }

    @Test
    fun `compara como uma pessoa compara`() {
        assertEquals("valor unitario r$", normalizar("  Valor Unitário (R$): "))
        assertTrue(contem("joão", "Fala com o JOAO agora"))
        assertFalse(contem("pix", "pixels"))
    }

    @Test
    fun `codigo de confirmacao nao aparece`() {
        assertEquals("Seu código do WhatsApp: ••••. Não compartilhe", esconderCodigos("Seu código do WhatsApp: 123-456. Não compartilhe"))
        assertEquals("•••• é o seu código de verificação", esconderCodigos("482913 é o seu código de verificação"))
        assertEquals("•••• is your Google verification code", esconderCodigos("G-482913 is your Google verification code"))
        assertEquals("Use a senha •••• para entrar", esconderCodigos("Use a senha 4821 para entrar"))
    }

    @Test
    fun `o que nao e codigo continua`() {
        for (t in listOf("Pedido 12345 saiu para entrega", "Código de rastreio 12345678", "Valor R$ 1500,00", "Reunião 14:30 dia 23/12/2026")) {
            assertEquals(t, esconderCodigos(t))
        }
    }

    @Test
    fun `le os valores da tela`() {
        assertEquals(listOf(123456L), valores("R$ 1.234,56"))
        assertEquals(listOf(5000L), valores("R$\u00A050,00"))
        assertEquals(listOf(5000L), valores("Transferir R$50"))
        assertEquals(listOf(2590L), valores("Total 25,90"))
        assertEquals(emptyList(), valores("CPF ***.123.456-** às 14:30, 12,5%"))
        assertEquals("R$ 1.234,56", emReais(123456))
        assertEquals("R$ 0,05", emReais(5))
    }

    @Test
    fun `entende o valor falado`() {
        val casos = mapOf(
            "manda um pix de 50 reais pra Maria" to setOf(5000L),
            "manda um pix de R$ 25,50 pra Maria" to setOf(2550L),
            "transfere vinte e cinco reais e cinquenta centavos" to setOf(2550L),
            "transfere vinte e cinco reais e cinquenta pro João" to setOf(2550L),
            "paga mil e duzentos reais" to setOf(120000L),
            "manda 2 mil reais" to setOf(200000L),
            "manda 1.500 reais" to setOf(150000L),
            "manda dez conto pro Zé" to setOf(1000L),
            "manda 50 centavos" to setOf(50L),
            "manda cinquenta" to setOf(5000L),
            "manda dois e cinquenta pra Ana" to setOf(250L),
            "manda 2 e 50 pra Ana" to setOf(250L),
            "manda vinte e dois e noventa pra Ana" to setOf(2290L),
            "manda vinte e dois pra Ana" to setOf(2200L),
            "paga dois mil quinhentos e cinquenta e um" to setOf(255100L),
            "manda um real pra Ana" to setOf(100L),
            "manda 50 pro 11 98765-4321" to setOf(5000L),
            "manda trinta pro (11) 987654321 e avisa a Ana" to setOf(3000L),
        )
        for ((frase, valores) in casos) assertEquals(valores, dinheiroFalado(frase), frase)
        for (semValor in listOf("manda um pix pra Maria", "manda uma mensagem", "faz um pix pro CPF 123.456.789-09", "faz o pix pro 11987654321")) {
            assertEquals(emptySet(), dinheiroFalado(semValor), semValor)
        }
    }

    @Test
    fun `sabe quando ficou esperando resposta`() {
        assertTrue(pergunta("Achei duas Marias. Qual delas?"))
        assertTrue(pergunta("Confirme o valor para eu continuar."))
        assertFalse(pergunta("Pronto, mandei."))
        assertFalse(pergunta("Se quiser, me diga outro."))
    }
}
