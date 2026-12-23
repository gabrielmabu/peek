package piko.nucleo

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class PixTeste {
    /** Lê o texto do jeito que o banco lê: código, tamanho e valor. */
    private fun ler(texto: String): Map<String, String> {
        val campos = mutableMapOf<String, String>()
        var n = 0
        while (n < texto.length) {
            val tamanho = texto.substring(n + 2, n + 4).toInt()
            campos[texto.substring(n, n + 2)] = texto.substring(n + 4, n + 4 + tamanho)
            n += 4 + tamanho
        }
        return campos
    }

    @Test
    fun `o texto pronto tem tudo o que o banco confere`() {
        val campos = ler(pixCopiaECola("ana@exemplo.com", 5000, "Ana  Conceição da Silva Souza Pereira"))
        assertEquals(listOf("00", "26", "52", "53", "54", "58", "59", "60", "62", "63"), campos.keys.toList())
        assertEquals(mapOf("00" to "br.gov.bcb.pix", "01" to "ana@exemplo.com"), ler(campos.getValue("26")))
        assertEquals("50.00", campos["54"])
        assertTrue(campos.getValue("59").length <= 25 && campos.getValue("59").startsWith("ANA"), campos["59"])
        assertEquals("0.05", ler(pixCopiaECola("ana@exemplo.com", 5))["54"])
        assertEquals("1234567.89", ler(pixCopiaECola("ana@exemplo.com", 123456789))["54"])
    }

    @Test
    fun `a conferencia do fim bate com o exemplo do Banco Central`() {
        val exemplo = "00020126580014br.gov.bcb.pix0136123e4567-e12b-12d1-a456-426655440000" +
            "5204000053039865802BR5913Fulano de Tal6008BRASILIA62070503***6304"
        assertEquals("1D3D", conferencia(exemplo))
    }

    @Test
    fun `cada tipo de chave vai do jeito que o banco registra`() {
        assertEquals("ana@exemplo.com", chavePix(" Ana@Exemplo.com "))
        assertEquals("123e4567-e12b-12d1-a456-426655440000", chavePix("123E4567-E12B-12D1-A456-426655440000"))
        assertEquals("+5511987654321", chavePix("(11) 98765-4321"))
        assertEquals("+5511987654321", chavePix("+55 11 98765-4321"))
        assertEquals("+5511987654321", chavePix("5511987654321"))
        assertEquals("52998224725", chavePix("529.982.247-25"))
        assertEquals("11222333000181", chavePix("11.222.333/0001-81"))
        for (ruim in listOf("Maria", "123", "529.982.247-26", "111.111.111-11", "rua 5", "")) assertFailsWith<NaoDeu>(ruim) { chavePix(ruim) }
    }

    @Test
    fun `cpf que tambem pode ser celular pergunta`() {
        assertEquals("11987654374", chavePix("119.876.543-74"))
        assertTrue("CPF ou telefone" in assertFailsWith<NaoDeu> { chavePix("11987654374") }.message!!)
    }

    @Test
    fun `pique e pica com valor viram pix`() {
        val certos = mapOf(
            "manda um pique de r$ 50 para Maria" to "manda um Pix de r$ 50 para Maria",
            "manda um pica de r$ 50 para Maria" to "manda um Pix de r$ 50 para Maria",
            "faz um pics de 20 reais pro João" to "faz um Pix de 20 reais pro João",
            "transfere 30 reais por Pixe" to "transfere 30 reais por Pix",
            "manda 2,50 para Ana no Picos" to "manda 2,50 para Ana no Pix",
        )
        for ((dito, certo) in certos) assertEquals(certo, ouvirPix(dito))
        // Sem dinheiro na frase, nada muda.
        for (igual in listOf("faz um pique com o cachorro", "faz um pedido de 123,45 para o João")) {
            assertEquals(igual, ouvirPix(igual))
        }
    }

    @Test
    fun `recusa do banco e diferente de uma propaganda do banco`() {
        fun banco(vararg t: String) = Regras.recusa(ler(foto("Banco Teste", "br.com.bancoteste", *t.map { texto(it) }.toTypedArray())))
        for (t in listOf(
            "Identificamos um aplicativo malicioso instalado no seu celular", "Desative o serviço de acessibilidade para continuar",
            "Possível acesso remoto. Por segurança, encerramos o aplicativo", "Para sua segurança, a acessibilidade do aparelho precisa ser desligada",
        )) assertTrue(banco(t), t)
        for (t in listOf("Baixe o novo app e ganhe pontos", "Saldo disponível", "Acessibilidade", "Central em Libras e acessibilidade")) assertTrue(!banco(t), t)
        assertTrue(!Regras.recusa(ler(foto("Notícias", "br.noticias", texto("Aplicativo malicioso rouba dados")))))
    }
}
