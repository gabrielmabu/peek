package piko.nucleo

import com.sun.net.httpserver.HttpServer
import java.net.InetSocketAddress
import kotlin.test.AfterTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class TarefaTeste {
    private val ficha = "sk-ant-oat01-" + "a1_-".repeat(10)
    private val certo = "https://api.anthropic.com/v1/claude_code/routines/trig_01ABCdef/fire"
    private var servidor: HttpServer? = null

    @AfterTest
    fun desligar() {
        servidor?.stop(0)
    }

    /** Uma tarefa num Claude de mentira, que responde com este código e guarda o que recebeu. */
    private fun tarefa(codigo: Int, recebido: MutableList<String> = mutableListOf()): Tarefa {
        servidor?.stop(0)
        val novo = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        novo.createContext("/") { pedido ->
            recebido += listOf("authorization", "anthropic-version").map { pedido.requestHeaders.getFirst(it) }
            recebido += pedido.requestBody.readBytes().decodeToString()
            val corpo = if (codigo == 200) """{"type":"routine_fire","claude_code_session_id":"session_1"}""" else """{"type":"error","error":{"type":"x"}}"""
            pedido.sendResponseHeaders(codigo, corpo.length.toLong())
            pedido.responseBody.use { it.write(corpo.toByteArray()) }
        }
        novo.start()
        servidor = novo
        return Tarefa("http://127.0.0.1:${novo.address.port}/fire", ficha)
    }

    private val vazia = Tarefa("", "")

    @Test
    fun `acha o endereco e a ficha no que a pessoa colou`() {
        val metade = vazia.com(" $certo\n")
        assertEquals(certo to "", metade.endereco to metade.ficha)
        assertFalse(metade.pronta)
        val inteira = metade.com("$ficha ")
        assertEquals(certo to ficha, inteira.endereco to inteira.ficha)
        assertTrue(inteira.pronta)
        val exemplo = """
            curl -X POST $certo \
              -H "Authorization: Bearer $ficha" \
              -d '{"text": "oi"}'
        """
        assertTrue(vazia.com(exemplo).pronta)
        assertEquals("sk-ant-oat01-" + "b".repeat(30), inteira.com("sk-ant-oat01-" + "b".repeat(30)).ficha, "a nova entra no lugar da velha")
        for (errado in listOf("", "oi", certo.replace("https", "http"), certo.replace("api.anthropic.com", "api.anthropic.com.example"), certo.replace("/fire", ""))) {
            assertEquals("", vazia.com(errado).endereco, errado)
        }
        assertEquals("", vazia.com("sk-ant-api03-" + "a".repeat(40)).ficha, "uma chave paga não serve aqui")
    }

    @Test
    fun `chama com a ficha, e nada mais vai junto`() {
        val recebido = mutableListOf<String>()
        assertEquals("", tarefa(200, recebido).comecar())
        assertEquals(listOf("Bearer $ficha", "2026-10-21", "{}"), recebido)
    }

    @Test
    fun `diz o que houve quando o Claude recusa, e nao tenta de novo`() {
        val motivos = mapOf(400 to "parada", 401 to "ficha", 403 to "plano", 404 to "ficha", 429 to "daqui a pouco", 500 to "daqui a pouco", 503 to "daqui a pouco", 418 to "418")
        for ((codigo, motivo) in motivos) {
            val recebido = mutableListOf<String>()
            val dito = tarefa(codigo, recebido).comecar()
            assertTrue(motivo in dito, "$codigo: $dito")
            assertEquals(3, recebido.size, "$codigo foi uma vez só")
        }
        val fora = tarefa(200)
        servidor?.stop(0)
        assertTrue("internet" in fora.comecar())
    }

    @Test
    fun `as instrucoes usam os nomes que existem, numa linha so`() {
        for (nome in listOf("ver_tela", "terminar", "pedido_dela")) assertTrue(nome in INSTRUCOES_DA_TAREFA, nome)
        assertFalse("\n" in INSTRUCOES_DA_TAREFA)
    }
}
