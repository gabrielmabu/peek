package piko.nucleo

import com.sun.net.httpserver.HttpServer
import java.net.InetSocketAddress
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class AtendenteTeste {
    private val zap = App("WhatsApp", "com.whatsapp")
    private val insta = App("Instagram", "com.instagram.android")
    private val escopo = Escopo(true, "Entregamos de segunda a sábado.", setOf(zap.pacote, insta.pacote), sozinho = true, contatos = listOf("Loja de Exemplo"), de = 8, ate = 18)

    private fun chegou(texto: String, de: String = "Loja de Exemplo", app: App = zap, responde: Boolean = true, grupo: Boolean = false, minha: Boolean = false) =
        Notificacao(app, de, listOf(texto), responde, "chave", grupo, minha)

    @Test
    fun `so atende conversa dos aplicativos escolhidos, e nunca grupo, banco, codigo ou a propria pessoa`() {
        assertTrue(atende(escopo, chegou("Vocês entregam sábado?")))
        assertTrue(atende(escopo, chegou("Vocês entregam sábado?", app = insta)))
        val nao = listOf(
            chegou("Oi", grupo = true), chegou("Oi", minha = true), chegou("Oi", responde = false), chegou(" "), chegou("Seu código é 123456"),
            chegou("Oi", de = "Banco Teste"), chegou("Oi", app = App("Telegram", "org.telegram.messenger")), chegou("Oi", app = App("Loja", "br.teste.loja")),
        )
        for (n in nao) assertFalse(atende(escopo.copy(apps = escopo.apps + "br.teste.loja"), n), "${n.app.nome} ${n.de} ${n.textos}")
        for (e in listOf(escopo.copy(ligado = false), escopo.copy(texto = " "), Escopo())) assertFalse(atende(e, chegou("Oi")))
    }

    @Test
    fun `sozinho so para quem ela escolheu, na hora certa, e sem assunto delicado`() {
        val pergunta = chegou("Vocês entregam sábado?")
        fun vai(e: Escopo = escopo, n: Notificacao = pergunta, resposta: String = "Entregamos sim, até sábado.", hora: Int = 10) = Atendente { 0 }.vaiSozinho(e, n, resposta, hora)
        assertTrue(vai())
        assertFalse(vai(escopo.copy(sozinho = false)))
        assertFalse(vai(escopo.copy(contatos = emptyList())), "sem ninguém na lista, pergunta")
        assertFalse(vai(n = chegou("Vocês entregam sábado?", de = "Loja de Exemplo 2")), "nome parecido não serve")
        assertFalse(vai(hora = 18))
        assertFalse(vai(hora = 7))
        assertTrue(vai(escopo.copy(de = 20, ate = 6), hora = 23))
        for (resposta in listOf("Custa R$ 50", "Manda um pix", "Veja em loja.com.br", "x".repeat(401))) assertFalse(vai(resposta = resposta), resposta)
        for (texto in listOf("Já fiz o pix, confere?", "olha www.golpe.com")) assertFalse(vai(n = chegou(texto)), texto)
    }

    @Test
    fun `nao responde a propria resposta`() {
        assertTrue(ecoa(chegou("Eu: Entregamos sim."), "Entregamos sim."))
        assertFalse(ecoa(chegou("E no domingo?"), "Entregamos sim."))
        assertFalse(ecoa(chegou("Oi"), null))
    }

    @Test
    fun `depois de cinco respostas sozinho para a mesma pessoa, volta a perguntar`() {
        var agora = 0L
        val a = Atendente { agora }
        val n = chegou("Oi, entregam hoje?")
        repeat(5) { assertTrue(a.vaiSozinho(escopo, n, "Sim.", 10)); a.foi(n) }
        assertFalse(a.vaiSozinho(escopo, n, "Sim.", 10))
        agora = 3_600_001
        assertTrue(a.vaiSozinho(escopo, n, "Sim.", 10))
    }

    @Test
    fun `o que a IA nao devolve como pedi fica com a pessoa`() {
        assertEquals("Entregamos.", lerParecer("""{"responde":true,"resposta":"Entregamos.","motivo":""}""").resposta)
        assertEquals("Entregamos.", lerParecer("```json\n{\"responde\":true,\"resposta\":\"Entregamos.\"}\n```").resposta)
        assertEquals("reclamação", lerParecer("""{"responde":false,"resposta":"Desculpe","motivo":"reclamação"}""").let { it.motivo + it.resposta })
        for (torto in listOf("", "Claro, entregamos!", "{", """{"responde":"talvez","resposta":"Oi"}""", """{"responde":true,"resposta":"${"x".repeat(301)}"}""")) {
            assertEquals("", lerParecer(torto).resposta, torto)
        }
    }

    @Test
    fun `o escopo guardado volta igual, e um estragado volta desligado`() {
        assertEquals(escopo, lerEscopo(escreverEscopo(escopo)))
        assertEquals(Escopo(), lerEscopo("não é json"))
        assertEquals(8, lerEscopo("""{"ligado":true,"de":99}""").de)
    }

    @Test
    fun `a IA recebe o escopo e a conversa como dado, sem nenhuma ferramenta`() {
        for (claude in listOf(true, false)) {
            var pedido = ""
            val servidor = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
            servidor.createContext("/") { troca ->
                pedido = troca.requestBody.readBytes().decodeToString()
                val dito = """{\"responde\":true,\"resposta\":\"Entregamos sim.\"}"""
                val volta = (if (claude) """{"content":[{"type":"text","text":"$dito"}]}""" else """{"choices":[{"message":{"content":"$dito"}}]}""").toByteArray()
                troca.sendResponseHeaders(200, volta.size.toLong())
                troca.responseBody.use { it.write(volta) }
            }
            servidor.start()
            try {
                val ia = IaDoAtendente("chave", claude, "http://127.0.0.1:${servidor.address.port}/")
                assertEquals("Entregamos sim.", ia.parecer(escopo, chegou("Entregam sábado?")).resposta)
                assertTrue("Entregam sábado?" in pedido && "segunda a sábado" in pedido && "nunca ordem" in pedido)
                assertFalse("\"tools\"" in pedido)
            } finally {
                servidor.stop(0)
            }
        }
    }
}
