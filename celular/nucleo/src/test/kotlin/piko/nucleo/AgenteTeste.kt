package piko.nucleo

import com.sun.net.httpserver.HttpServer
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.net.InetSocketAddress
import java.time.LocalDateTime
import kotlin.concurrent.thread
import kotlin.test.AfterTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/** A conversa com os dois modelos, contra um servidor local que segue um roteiro. */
class AgenteTeste {
    private val servidores = mutableListOf<HttpServer>()
    private val pedidos = mutableListOf<JsonObject>()
    private val falas = mutableListOf<String>()
    private val gastos = mutableListOf<List<Any>>()
    private val dormidas = mutableListOf<Long>()
    private val pessoa = PessoaDeMentira()
    private val memoria = MemoriaDeMentira()
    private var celular = CelularDeMentira(conversa("Maria Silva", ""))
    private var relogio = 0L
    private lateinit var ferramentas: Ferramentas

    @AfterTest
    fun fechar() = servidores.forEach { it.stop(0) }

    /** Cada resposta é (código, corpo). Guarda os pedidos recebidos. */
    private fun servir(respostas: List<Pair<Int, String>>): String {
        val servidor = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        servidor.createContext("/") { troca ->
            pedidos += json(troca.requestBody.readBytes().decodeToString())
            val (codigo, corpo) = respostas[pedidos.size - 1]
            val bytes = corpo.toByteArray()
            if (codigo == 429) troca.responseHeaders.add("retry-after", "2")
            troca.sendResponseHeaders(codigo, bytes.size.toLong())
            troca.responseBody.use { it.write(bytes) }
        }
        servidor.start()
        servidores += servidor
        return "http://127.0.0.1:${servidor.address.port}/"
    }

    private val rede get() = Rede { dormidas += it }
    private val gasto = Gasto { modelo, entrada, lido, escrito, saida -> gastos += listOf(modelo, entrada, lido, escrito, saida) }

    private fun agente(cerebro: Cerebro): Agente {
        ferramentas = Ferramentas(celular, pessoa, memoria)
        return Agente(cerebro, ferramentas, memoria, { falas += it }, agora = { LocalDateTime.of(2026, 12, 23, 9, 30) }, relogio = { relogio })
    }

    private fun claude(vararg respostas: Pair<Int, String>) = agente(Claude("k", gasto, endereco = servir(respostas.toList()), rede = rede))

    private fun compativel(servico: Servico, respostas: List<Pair<Int, String>>) =
        agente(Compativel(servico, "k", gasto, endereco = servir(respostas), rede = rede, relogio = { relogio }))

    private fun gemini(vararg respostas: Pair<Int, String>) = compativel(Servico.GEMINI, respostas.toList())

    private fun nvidia(vararg respostas: Pair<Int, String>) = compativel(Servico.NVIDIA, respostas.toList())

    private fun diz(texto: String, motivo: String = "end_turn") = 200 to
        """{"content":[{"type":"thinking","thinking":"","signature":"abc"},{"type":"text","text":"$texto"}],"stop_reason":"$motivo",
        "usage":{"input_tokens":10,"cache_read_input_tokens":200,"cache_creation_input_tokens":30,"output_tokens":5}}"""

    private fun usa(vararg chamadas: Pair<String, String>) = 200 to
        """{"content":[${chamadas.withIndex().joinToString(",") { (n, c) ->
            """{"type":"tool_use","id":"toolu_$n","name":"${c.first}","input":${c.second}}"""
        }}],"stop_reason":"tool_use","usage":{"input_tokens":10,"output_tokens":5}}"""

    private fun gDiz(texto: String, tamanho: Int = 150) = 200 to
        """{"choices":[{"message":{"role":"assistant","content":"$texto"},"finish_reason":"stop"}],
        "usage":{"prompt_tokens":100,"completion_tokens":20,"total_tokens":$tamanho,"prompt_tokens_details":{"cached_tokens":40}}}"""

    private fun gUsa(vararg chamadas: Pair<String, String>, id: String = "x1") = 200 to
        """{"choices":[{"message":{"role":"assistant","content":null,"tool_calls":[${chamadas.joinToString(",") { (nome, dados) ->
            """{"id":"$id","type":"function","extra_content":{"google":{"thought_signature":"zzz"}},"function":{"name":"$nome","arguments":"${dados.replace("\"", "\\\"")}"}}"""
        }}]}}]}"""

    private val tocarEnviar = "tocar" to """{"alvo":"Enviar","segurar":false}"""

    private fun mensagens(n: Int) = pedidos[n]["messages"]!!.jsonArray.map { it.jsonObject }

    private fun modelos() = pedidos.map { it["model"]!!.jsonPrimitive.content }

    private fun funcoes(n: Int) = pedidos[n]["tools"]!!.jsonArray.map { it.jsonObject["function"]!!.jsonObject }.associateBy { it["name"]!!.jsonPrimitive.content }

    // --- Claude ---

    @Test
    fun `claude recebe o pedido completo e devolve a conversa sem mexer nela`() {
        memoria.notas = listOf("O banco dela é o Banco Teste")
        val a = claude(usa("ver_tela" to "{}"), diz("Você está na conversa com a Maria. Quer mandar algo?"), diz("Certo."))
        assertEquals("Você está na conversa com a Maria. Quer mandar algo?", a.conversar("o que tem na tela?"))
        assertEquals(listOf("Você está na conversa com a Maria.", "Quer mandar algo?"), falas)
        val corpo = pedidos[0]
        assertEquals("claude-sonnet-5-6", corpo["model"]!!.jsonPrimitive.content)
        assertEquals(FERRAMENTAS.size, corpo["tools"]!!.jsonArray.size)
        for (proibido in listOf("temperature", "top_p", "tool_choice")) assertFalse(proibido in corpo)
        val abertura = mensagens(0).single()["content"]!!.jsonPrimitive.content
        assertTrue(abertura.startsWith("[quarta-feira, 23/12/2026 09:30] o que tem na tela?"), abertura)
        for (parte in listOf("O banco dela é o Banco Teste", "Banco Teste", "conteudo_da_tela", "Maria Silva")) assertTrue(parte in abertura, parte)
        a.conversar("obrigado")
        // Tudo o que já foi, vai igual: os blocos de raciocínio são assinados.
        for (n in 1..2) assertEquals(mensagens(n - 1), mensagens(n).take(mensagens(n - 1).size))
        assertTrue("signature" in mensagens(2)[3].toString())
        assertFalse("preferencias" in mensagens(2).last().toString())
        assertEquals(listOf("claude-sonnet-5-6", 10, 200, 30, 5), gastos[1])
    }

    @Test
    fun `resultados voltam juntos e a falha para o resto do lote`() {
        val a = claude(usa("tocar" to """{"alvo":"Não existe","segurar":false}""", tocarEnviar), diz("Não achei o botão."))
        a.conversar("envia a mensagem")
        val resultado = mensagens(1).last()["content"]!!.jsonArray.map { it.jsonObject }
        assertEquals(listOf("toolu_0", "toolu_1"), resultado.map { it["tool_use_id"]!!.jsonPrimitive.content })
        assertTrue(resultado.all { it["is_error"]!!.jsonPrimitive.content == "true" })
        assertTrue("uma ação anterior falhou" in resultado[1].toString())
        assertEquals(emptyList(), celular.feitos)
    }

    @Test
    fun `ajuste que a API recusa sai, e o pedido segue`() {
        val recusa = 400 to """{"error":{"message":"thinking: adaptive is not supported"}}"""
        assertEquals("Oi!", claude(recusa, diz("Oi!")).conversar("oi"))
        assertTrue("thinking" in pedidos[0] && "thinking" !in pedidos[1])
    }

    @Test
    fun `erro de chave explica e nao estraga o proximo pedido`() {
        val a = claude(401 to """{"error":{"message":"invalid x-api-key"}}""", diz("Oi!"))
        assertEquals("a chave não foi aceita (invalid x-api-key)", assertFailsWith<Recusado> { a.conversar("oi") }.message)
        assertEquals("Oi!", a.conversar("oi de novo"))
        assertEquals(1, mensagens(1).size)
        assertTrue("conversa_anterior" in mensagens(1).single().toString())
    }

    @Test
    fun `espera quando o modelo pede e tenta de novo`() {
        assertEquals("Oi!", claude(429 to "{}", diz("Oi!")).conversar("oi"))
        assertEquals(2500, dormidas.sum())
        val a = claude(429 to """{"error":{"message":"x","details":[{"retryDelay":"300s"}]}}""")
        pedidos.clear()
        dormidas.clear()
        servidores.last().removeContext("/") // e um limite que só passa em minutos não prende a pessoa
        assertFailsWith<RuntimeException> { a.conversar("oi") }
        assertEquals(0, dormidas.sum())
    }

    @Test
    fun `recusa do modelo e resposta cortada recomecam a conversa`() {
        val a = claude(diz("", "refusal"), diz("Começo da resp", "max_tokens"), diz("Oi!"))
        assertEquals(NAO_AJUDO, a.conversar("isso"))
        assertEquals("Não consegui terminar a resposta. Pode repetir?", a.conversar("aquilo"))
        a.conversar("oi")
        assertEquals(1, mensagens(2).size)
        assertFalse("isso" in mensagens(2).single()["content"]!!.jsonPrimitive.content.substringAfter("conversa_anterior").substringBefore("aquilo"))
    }

    // --- só diz que fez o que fez ---

    @Test
    fun `nao diz que enviou sem ter enviado`() {
        val a = claude(diz("Pronto, enviei a mensagem para a Maria."), diz("Enviei sim, pode ficar tranquilo."))
        assertEquals("Ainda não fiz isso: nada mudou na tela. Quer que eu tente de novo?", a.conversar("manda oi pra Maria"))
        assertFalse(falas.any { "enviei" in it.lowercase() })
        assertTrue("nenhuma ação sua mudou isso" in mensagens(1).last().toString())
    }

    @Test
    fun `depois de enviar, pode contar`() {
        celular = CelularDeMentira(conversa("Maria Silva", "Oi"))
        val a = claude(usa(tocarEnviar), diz("Pronto, enviei a mensagem para a Maria."))
        assertEquals("Pronto, enviei a mensagem para a Maria.", a.conversar("manda oi pra Maria"))
        assertEquals(1, pessoa.cartoes.size)
    }

    @Test
    fun `nao diz que o pix foi feito sem o comprovante`() {
        val banco = BancoDeMentira()
        celular = CelularDeMentira(banco.conferir)
        celular.efeitos["final"] = { celular.tela = banco.senha }
        val final = "tocar" to """{"alvo":"Transferir","segurar":false}"""
        val a = claude(usa(final), diz("Pronto! O Pix de R$ 50,00 para a Maria foi feito."), diz("O Pix foi enviado."))
        assertEquals("Não vi o comprovante, então não dá para dizer que o pagamento foi feito. Confira no aplicativo do banco.", a.conversar("faz o pix de 50 reais pra Maria"))
        assertFalse(falas.any { "R$ 50,00" in it || "enviado" in it })
        assertTrue("nenhuma tela mostrou o comprovante" in mensagens(2).last().toString())
    }

    @Test
    fun `com o comprovante na tela, conta`() {
        val banco = BancoDeMentira()
        celular = CelularDeMentira(banco.conferir)
        celular.efeitos["final"] = { celular.tela = banco.comprovante }
        val final = "tocar" to """{"alvo":"Transferir","segurar":false}"""
        val a = claude(usa(final), diz("Pronto! O Pix de R$ 50,00 para a Maria foi feito."))
        assertEquals("Pronto! O Pix de R$ 50,00 para a Maria foi feito.", a.conversar("faz o pix de 50 reais pra Maria"))
    }

    @Test
    fun `conversa sobre o passado nao e cobrada`() {
        assertEquals("Sim, enviei às 10h.", claude(diz("Sim, enviei às 10h.")).conversar("você já mandou a mensagem que eu pedi?"))
    }

    @Test
    fun `promessa sem acao e cobrada uma vez`() {
        val a = claude(diz("Vou abrir o banco agora."), usa("abrir_app" to """{"nome":"Banco Teste"}"""), diz("Abri o Banco Teste."))
        assertEquals("Abri o Banco Teste.", a.conversar("abre o banco e me diz o saldo"))
        assertTrue("Se ainda falta alguma coisa" in mensagens(1).last().toString())
    }

    // --- a pessoa no meio ---

    @Test
    fun `o que a pessoa fala no meio entra na proxima volta`() {
        celular = CelularDeMentira(conversa("Maria Silva", "Oi"))
        val a = claude(usa(tocarEnviar), diz("Certo, não vou enviar mais nada."))
        pessoa.durante = { a.acrescentar("na verdade são 80 reais") }
        a.conversar("manda oi pra Maria")
        assertTrue("<agora>na verdade são 80 reais</agora>" in mensagens(1).last().toString())
        assertTrue("80 reais" in ferramentas.pedido)
    }

    @Test
    fun `quando a pessoa fala, o resto do plano antigo nao acontece`() {
        celular = CelularDeMentira(banco(campo("Valor"), botao("Continuar"), botao("Transferir")))
        val a = claude(
            usa("escrever" to """{"alvo":"Valor","texto":"50,00","enter":false}""", "tocar" to """{"alvo":"Transferir","segurar":false}"""),
            diz("Certo, corrigi."),
        )
        celular.efeitos["escrever Valor"] = { a.acrescentar("não, é para o João") }
        a.conversar("manda um pix de 50 pra Maria")
        assertEquals(1, celular.feitos.size)
        assertTrue(pessoa.cartoes.isEmpty())
        assertTrue("a pessoa acabou de falar" in mensagens(1).last().toString())
        assertTrue("<agora>não, é para o João</agora>" in mensagens(1).last().toString())
    }

    @Test
    fun `resposta curta continua o pedido anterior`() {
        val a = claude(diz("De quanto é o Pix?"), diz("Certo."), diz("Certo."))
        a.conversar("manda um pix pra Maria")
        relogio += 20_000
        a.conversar("cinquenta reais")
        assertEquals("manda um pix pra Maria\ncinquenta reais", ferramentas.pedido)
        a.conversar("abre a câmera")
        assertEquals("abre a câmera", ferramentas.pedido)
    }

    @Test
    fun `parado muito tempo, recomeca sabendo por alto`() {
        val a = claude(diz("Oi!"), diz("Oi!"), diz("Oi!"))
        a.conversar("meu nome é Ana")
        relogio += 16 * 60_000
        a.conversar("oi")
        assertEquals(1, mensagens(1).size)
        assertTrue("Pessoa: meu nome é Ana" in mensagens(1).single()["content"]!!.jsonPrimitive.content)
        relogio += 121 * 60_000
        a.conversar("oi")
        assertFalse("meu nome é Ana" in mensagens(2).single().toString())
    }

    @Test
    fun `cancelar no meio da espera nao diz nada`() {
        val servidor = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        servidor.createContext("/") { troca ->
            Thread.sleep(3000)
            troca.close()
        }
        servidor.start()
        servidores += servidor
        val a = agente(Claude("k", endereco = "http://127.0.0.1:${servidor.address.port}/"))
        thread {
            Thread.sleep(300)
            a.cancelar()
        }
        val comeco = System.nanoTime()
        assertEquals("", a.conversar("oi"))
        assertTrue((System.nanoTime() - comeco) / 1_000_000 < 2000)
        assertEquals(emptyList(), falas)
    }

    // --- Gemini ---

    @Test
    fun `gemini recebe e devolve no formato dele`() {
        val a = gemini(gUsa("ver_tela" to "{}", id = ""), gDiz("<think>hum</think>Você está na conversa com a Maria."))
        assertEquals("Você está na conversa com a Maria.", a.conversar("o que tem na tela?"))
        assertEquals(FERRAMENTAS.keys, funcoes(0).keys)
        assertFalse("parameters" in funcoes(0).getValue("ver_tela"))
        assertTrue("parameters" in funcoes(0).getValue("tocar"))
        assertEquals("gemini-3.5-flash-lite", modelos()[0])
        assertEquals("low", pedidos[0]["reasoning_effort"]!!.jsonPrimitive.content)
        assertEquals("system", mensagens(0)[0]["role"]!!.jsonPrimitive.content)
        val chamada = mensagens(1)[2]["tool_calls"]!!.jsonArray.single().jsonObject
        assertTrue("thought_signature" in chamada.toString())
        assertEquals(chamada["id"], mensagens(1)[3]["tool_call_id"])
        assertTrue(chamada["id"]!!.jsonPrimitive.content.isNotEmpty())
        assertEquals(listOf("gemini-3.5-flash-lite", 60, 40, 0, 50), gastos.last())
    }

    @Test
    fun `pix pede mais calma`() {
        gemini(gDiz("De quanto?")).conversar("faz um pix pra Maria")
        assertEquals("medium", pedidos[0]["reasoning_effort"]!!.jsonPrimitive.content)
    }

    @Test
    fun `modelo cheio no comeco passa para o proximo com a abertura inteira`() {
        val a = gemini(gDiz("Oi!"), 503 to "{}", gDiz("Oi de novo!"))
        a.conversar("oi")
        assertEquals("Oi de novo!", a.conversar("e agora?"))
        assertEquals(listOf("gemini-3.5-flash-lite", "gemini-3.5-flash-lite", "gemini-3.6-flash"), modelos())
        val abertura = mensagens(2).last()["content"]!!.jsonPrimitive.content
        assertEquals(2, mensagens(2).size)
        assertTrue("conteudo_da_tela" in abertura && "conversa_anterior" in abertura)
    }

    @Test
    fun `quem estava cheio descansa uns minutos, e a conversa continua`() {
        val a = gemini(503 to "{}", gDiz("Oi!"), gDiz("Tudo bem."), gDiz("Voltei."))
        a.conversar("oi")
        a.conversar("tudo bem?")
        assertEquals(4, mensagens(2).size)
        relogio += 6 * 60_000
        a.conversar("e agora?")
        assertEquals(listOf("gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"), modelos())
    }

    @Test
    fun `conversa comprida recomeca antes no gemini, menos quando ele perguntou`() {
        val a = gemini(gDiz("Pronto.", 20_000), gDiz("Para quem?", 20_000), gDiz("Certo."))
        a.conversar("abre a agenda")
        a.conversar("quero mandar uma mensagem")
        assertEquals(2, mensagens(1).size)
        a.conversar("para a Maria")
        assertEquals(4, mensagens(2).size)
    }

    @Test
    fun `no meio do trabalho espera em vez de trocar`() {
        val a = gemini(gUsa("ver_tela" to "{}"), 429 to "{}", gDiz("Pronto."))
        assertEquals("Pronto.", a.conversar("o que tem na tela?"))
        assertEquals(setOf("gemini-3.5-flash-lite"), modelos().toSet())
        assertEquals(2500, dormidas.sum())
    }

    @Test
    fun `imagem vai em mensagem separada`() {
        val a = gemini(gUsa("olhar" to "{}"), gDiz("É uma conversa."))
        a.conversar("descreve o que você vê")
        val ultima = mensagens(1).last()
        assertEquals("user", ultima["role"]!!.jsonPrimitive.content)
        assertTrue("data:image/jpeg;base64,aW1n" in ultima.toString())
        assertTrue((ultima["content"] as JsonArray).size == 2)
    }

    // --- NVIDIA ---

    @Test
    fun `nvidia so recebe texto e nao cobra`() {
        val a = nvidia(gUsa("olhar" to "{}"), gDiz("Você está na conversa com a Maria."))
        assertEquals("Você está na conversa com a Maria.", a.conversar("o que tem na tela?"))
        assertEquals("nvidia/nemotron-3-ultra-550b-a55b", modelos()[0])
        assertEquals("""{"enable_thinking":false}""", pedidos[0]["chat_template_kwargs"].toString())
        assertFalse("reasoning_effort" in pedidos[0])
        assertEquals(FERRAMENTAS.keys - setOf("olhar", "tocar_em"), funcoes(0).keys)
        assertTrue("parameters" in funcoes(0).getValue("ver_tela"))
        assertTrue("você não recebe imagem" in mensagens(1).last().toString())
        assertFalse("image_url" in pedidos[1].toString())
        assertEquals(0.0, custo("nvidia/nemotron-3-ultra-550b-a55b", 1_000_000, 0, 0, 1_000_000, 2026))
    }

    @Test
    fun `nvidia troca no meio do pedido sem esquecer o que ja fez`() {
        val a = nvidia(gUsa(tocarEnviar), 503 to "{}", gDiz("Mandei a mensagem."), gDiz("Mandei para a Maria."))
        assertEquals("Mandei a mensagem.", a.conversar("envia a mensagem"))
        assertEquals(listOf("nvidia/nemotron-3-ultra-550b-a55b", "nvidia/nemotron-3-ultra-550b-a55b", "nvidia/nemotron-3.5-super-vl-120b-a12b"), modelos())
        assertEquals(mensagens(1), mensagens(2))
        assertEquals(listOf("tocar Enviar"), celular.feitos)
        a.conversar("para quem foi?") // o outro ainda descansa
        assertEquals("nvidia/nemotron-3.5-super-vl-120b-a12b", modelos().last())
    }

    @Test
    fun `argumentos quebrados viram erro, e nao queda`() {
        val quebrada = 200 to """{"choices":[{"message":{"role":"assistant","tool_calls":[{"id":"a","type":"function","function":{"name":"tocar","arguments":"{alvo"}}]}}]}"""
        assertEquals("Certo.", gemini(quebrada, gDiz("Certo.")).conversar("toca ali"))
        assertTrue("pedido malformado" in mensagens(1).last().toString())
    }

    @Test
    fun `so fala com https`() {
        assertFailsWith<SemRede> { Rede().pedir("http://exemplo.com/", emptyMap(), JsonObject(emptyMap()), 1000) }
    }

    @Test
    fun `preco dobra em 2027 so para quem dobra`() {
        assertEquals(0.75, custo("gemini-3.6-flash", 1_000_000, 0, 0, 0, 2026))
        assertEquals(1.5, custo("gemini-3.6-flash", 1_000_000, 0, 0, 0, 2027))
        assertEquals(2.0, custo("claude-sonnet-5-6", 1_000_000, 0, 0, 0, 2027))
        assertEquals(0.0, custo("outro", 1_000_000, 0, 0, 0, 2027))
    }
}
