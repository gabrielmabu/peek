package piko.nucleo

import org.junit.jupiter.api.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

class VersaoTeste {
    private fun versao(etiqueta: String, extra: String = "", arquivo: String = "https://github.com/gabrielmabu/piko/releases/download/$etiqueta/Piko.apk") =
        """{"tag_name":"$etiqueta","draft":false,"prerelease":false,"assets":[{"browser_download_url":"$arquivo"}]$extra}"""

    private fun lista(vararg versoes: String) = "[${versoes.joinToString(",")}]"

    @Test
    fun `acha a mais nova do celular, em qualquer ordem, e ignora outra etiqueta`() {
        val resposta = lista(versao("v9.0.0"), versao("celular-v0.4.0"), versao("celular-v0.10.0"), versao("celular-v0.9.0"))
        val nova = versaoNova(resposta, "0.4.0")
        assertEquals("0.10.0", nova?.nome)
        assertEquals("https://github.com/gabrielmabu/piko/releases/download/celular-v0.10.0/Piko.apk", nova?.arquivo)
    }

    @Test
    fun `a mesma, a mais velha, rascunho e versão de teste não contam`() {
        assertNull(versaoNova(lista(versao("celular-v0.4.0"), versao("celular-v0.3.0")), "0.4.0"))
        assertNull(versaoNova(lista(versao("celular-v0.5.0", ""","draft":true""")), "0.4.0"))
        assertNull(versaoNova(lista(versao("celular-v0.5.0", ""","prerelease":true""")), "0.4.0"))
        assertNull(versaoNova(lista(versao("celular-v0.5.0-teste")), "0.4.0"))
    }

    @Test
    fun `arquivo fora da página do projeto não serve, nem resposta estragada`() {
        assertNull(versaoNova(lista(versao("celular-v0.5.0", arquivo = "https://exemplo.com/celular-v0.5.0/Piko.apk")), "0.4.0"))
        assertNull(versaoNova(lista(versao("celular-v0.5.0", arquivo = "https://github.com/outro/piko/releases/download/celular-v0.5.0/Piko.apk")), "0.4.0"))
        for (ruim in listOf("", "{", """{"message":"API rate limit exceeded"}""", "[1, null]", """[{"tag_name":"celular-v0.5.0"}]""")) assertNull(versaoNova(ruim, "0.4.0"))
    }

    @Test
    fun `só instala o Piko, mais novo e com a mesma assinatura`() {
        fun problema(pacote: String? = "piko", codigo: Long = 5, assinaturas: Set<String> = setOf("a")) =
            problemaDaVersao(pacote, "piko", codigo, 4, assinaturas, setOf("a"))
        assertEquals("", problema())
        assertTrue("não é o Piko" in problema(pacote = "outro"))
        assertTrue("não é o Piko" in problema(pacote = null))
        assertTrue("mais nova" in problema(codigo = 4))
        assertTrue("assinatura" in problema(assinaturas = setOf("b")))
        assertTrue("assinatura" in problema(assinaturas = setOf("a", "b")))
        assertTrue("assinatura" in problema(assinaturas = emptySet()))
    }

    @Test
    fun `instala quando ninguém está usando, e nunca com um banco aberto`() {
        assertTrue(horaDeInstalar(telaAcesa = false, trabalhando = false, esperandoOBanco = false))
        assertFalse(horaDeInstalar(telaAcesa = true, trabalhando = false, esperandoOBanco = false))
        assertFalse(horaDeInstalar(telaAcesa = false, trabalhando = true, esperandoOBanco = false))
        assertFalse(horaDeInstalar(telaAcesa = false, trabalhando = false, esperandoOBanco = true))
    }
}
