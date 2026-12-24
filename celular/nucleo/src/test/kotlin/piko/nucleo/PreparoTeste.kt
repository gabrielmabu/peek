package piko.nucleo

import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

class PreparoTeste {
    private fun falta(liberada: Boolean = false, ligado: Boolean = false, opcoes: Boolean = true, depuracao: Boolean = false, xiaomi: Boolean = false, pulou: Boolean = false) =
        oQueFalta(liberada, ligado, opcoes, depuracao, xiaomi, pulou)

    @Test
    fun `mostra um passo por vez e pula o que nao se aplica`() {
        assertEquals(Falta.OPCOES, falta(opcoes = false))
        assertEquals(Falta.PAREAR, falta())
        assertEquals(Falta.DEPURACAO, falta(xiaomi = true))
        assertEquals(Falta.PAREAR, falta(xiaomi = true, depuracao = true))
        assertEquals(Falta.LIGAR, falta(liberada = true, opcoes = false))
        assertEquals(Falta.NADA, falta(liberada = true, ligado = true))
        // Ligado pelo caminho comum, ainda falta a liberação, a não ser que ela não queira.
        assertEquals(Falta.PAREAR, falta(ligado = true))
        assertEquals(Falta.NADA, falta(ligado = true, pulou = true))
        assertEquals(Falta.LIGAR, falta(pulou = true, opcoes = false))
    }

    @Test
    fun `os comandos precisos sao os mesmos do cabo, e nenhum liga o microfone`() {
        val doCabo = File("../voltar-sozinho.cmd").readText()
        for (xiaomi in listOf(true, false)) {
            val lista = liberacao("%PIKO%", xiaomi, 36)
            lista.filter { it.preciso }.forEach { assertTrue("shell ${it.texto} >" in doCabo, it.texto) }
            assertEquals(2, lista.count { it.preciso })
            assertFalse(lista.any { "RECORD_AUDIO" in it.texto || it.explica.isBlank() })
        }
        assertEquals(1, liberacao("a", true, 36).size - liberacao("a", false, 36).size)
        // No Android antigo, este comando encerra o aplicativo que está pareando, e a depuração ficaria ligada.
        assertFalse(liberacao("a", false, 30).any { "REQUEST_INSTALL" in it.texto })
    }

    @Test
    fun `o comando preciso que falha para tudo, e o outro nao`() {
        val rodou = mutableListOf<String>()
        val lista = liberacao("a", xiaomi = true, android = 36)
        assertNull(liberar(lista) { rodou += it; if ("deviceidle" in it) 1 to "Unknown" else 0 to "" })
        assertEquals(lista.map { it.texto }, rodou)
        rodou.clear()
        assertEquals("java.lang.SecurityException: grant", liberar(lista) { rodou += it; 0 to "java.lang.SecurityException: grant" })
        assertEquals(1, rodou.size)
    }

    @Test
    fun `o codigo aceita espaco e recusa o resto`() {
        assertEquals("402913", codigoDigitado(" 402 913"))
        for (errado in listOf("", "12345", "1234567", "abc")) assertNull(codigoDigitado(errado), errado)
    }
}
