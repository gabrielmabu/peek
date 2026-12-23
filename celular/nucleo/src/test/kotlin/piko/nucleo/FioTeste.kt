package piko.nucleo

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.Assumptions.assumeTrue
import org.junit.jupiter.api.BeforeEach
import java.io.File
import java.net.HttpURLConnection
import java.net.ServerSocket
import java.net.URI
import java.util.concurrent.CompletableFuture
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/** O fio com a ponte de verdade, num processo à parte, e um Claude de mentira. */
class FioTeste {
    private val segredo = "segredo-de-teste-que-so-o-celular-tem-0001"
    private val porta = ServerSocket(0).use { it.localPort }
    private var ponte: Process? = null
    private val feitos = CopyOnWriteArrayList<String>()
    private val linhas = CopyOnWriteArrayList<Pair<Linha, Boolean>>()
    private val perdidos = CopyOnWriteArrayList<Unit>()
    private var durante: (String) -> Unit = {}
    private val fio = Fio("http://127.0.0.1:$porta", segredo, ::atender, { perdidos += Unit }, { linha, veio -> linhas += linha to veio }, listOf(100, 200))

    private fun atender(corpo: JsonObject, segundos: Double): JsonObject {
        val nome = corpo.getValue("params").jsonObject.getValue("name").jsonPrimitive.content
        if (segundos > 0) {
            assertTrue(segundos in 200.0..230.0, "$segundos")
            feitos += nome
            durante(nome)
        }
        return buildJsonObject {
            put("jsonrpc", "2.0")
            put("id", corpo.getValue("id"))
            putJsonObject("result") { put("fiz", if (segundos > 0) nome else "nada") }
        }
    }

    @BeforeEach
    fun abrirPonte() {
        val python = listOf("python3", "python").firstOrNull { runCatching { ProcessBuilder(it, "--version").start().waitFor() == 0 }.getOrDefault(false) }
        assumeTrue(python != null, "sem Python, não há ponte")
        ponte = ProcessBuilder(python, File("../ponte/ponte.py").path).redirectErrorStream(true).apply { environment()["PORT"] = "$porta" }.start()
    }

    @AfterEach
    fun fechar() {
        fio.desligar()
        ponte?.destroy()
    }

    private fun esperar(oque: String, pronto: () -> Boolean) {
        val ate = System.nanoTime() + 10_000_000_000
        while (!pronto()) {
            assertTrue(System.nanoTime() < ate, "não aconteceu: $oque. Linhas: $linhas")
            Thread.sleep(20)
        }
    }

    private fun ligado() = linhas.lastOrNull()?.first == Linha.LIGADA

    /** O Claude chamando uma ferramenta. Devolve a resposta inteira, como veio. */
    private fun claude(nome: String, linha: HttpURLConnection = abrir()): String {
        linha.outputStream.use { it.write("""{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"$nome","arguments":{}}}""".toByteArray()) }
        return linha.inputStream.use { it.readBytes() }.decodeToString()
    }

    private fun abrir() = (URI("http://127.0.0.1:$porta/mcp").toURL().openConnection() as HttpURLConnection).apply {
        requestMethod = "POST"
        doOutput = true
        setRequestProperty("accept", "application/json, text/event-stream")
        setRequestProperty("x-api-key", chaveDoClaude(segredo))
    }

    private fun pedindo(nome: String) = CompletableFuture<String>().also { volta -> thread { runCatching { claude(nome) }.onSuccess(volta::complete).onFailure(volta::completeExceptionally) } }

    private fun CompletableFuture<String>.veio() = get(15, TimeUnit.SECONDS)

    @Test
    fun `leva o que o Claude pediu, na ordem, e conta que ele veio`() {
        fio.ligar()
        esperar("ligar", ::ligado)
        assertFalse(linhas.last().second)
        assertTrue("\"fiz\": \"ver_tela\"" in claude("ver_tela"))
        esperar("saber que o Claude veio") { linhas.last().second }
        val solta = CountDownLatch(1)
        durante = { if (it == "um") solta.await(5, TimeUnit.SECONDS) }
        val um = pedindo("um")
        esperar("começar o primeiro") { "um" in feitos }
        val dois = pedindo("dois")
        Thread.sleep(300)
        assertFalse("dois" in feitos, "um por vez")
        solta.countDown()
        assertTrue("\"fiz\": \"um\"" in um.veio() && "\"fiz\": \"dois\"" in dois.veio())
        assertEquals(listOf("ver_tela", "um", "dois"), feitos)
        assertEquals(0, perdidos.size)
    }

    @Test
    fun `a ponte caiu e voltou, e nada rodou duas vezes`() {
        fio.ligar()
        esperar("ligar", ::ligado)
        claude("ver_tela")
        ponte?.destroy()
        esperar("perceber que caiu") { linhas.last().first == Linha.SEM_PONTE }
        abrirPonte()
        esperar("ligar de novo", ::ligado)
        assertTrue("\"fiz\": \"tocar\"" in claude("tocar"))
        assertEquals(listOf("ver_tela", "tocar"), feitos)
    }

    @Test
    fun `desligar entrega o que ja estava rodando, e o resto da fila volta sem fazer`() {
        fio.ligar()
        esperar("ligar", ::ligado)
        val solta = CountDownLatch(1)
        durante = { solta.await(5, TimeUnit.SECONDS) }
        val rodando = pedindo("sair_de_cena")
        esperar("começar") { feitos.isNotEmpty() }
        val fila = pedindo("tocar")
        Thread.sleep(500)
        fio.desligar()
        assertEquals(Linha.DESLIGADA, linhas.last().first)
        solta.countDown()
        assertTrue("\"fiz\": \"sair_de_cena\"" in rodando.veio())
        assertTrue("\"fiz\": \"nada\"" in fila.veio())
        assertEquals(listOf("sair_de_cena"), feitos)
        fio.ligar()
        esperar("ligar de novo", ::ligado)
        durante = {}
        assertTrue("\"fiz\": \"ver_tela\"" in claude("ver_tela"))
    }

    @Test
    fun `quem pediu foi embora, e o celular fica sabendo`() {
        fio.ligar()
        esperar("ligar", ::ligado)
        durante = { nome -> if (nome == "tocar") esperar("saber que ele desistiu") { perdidos.isNotEmpty() } }
        val linha = abrir()
        thread { runCatching { claude("tocar", linha) } }
        esperar("começar") { feitos.isNotEmpty() }
        ponte?.destroy() // a ponte sumiu com o pedido, e a nova não o conhece
        abrirPonte()
        esperar("largar o pedido") { perdidos.size == 1 }
        esperar("ligar de novo", ::ligado)
        assertTrue("\"fiz\": \"ver_tela\"" in claude("ver_tela"))
        assertEquals(listOf("tocar", "ver_tela"), feitos)
    }

    @Test
    fun `a chave do Claude sai do segredo e nao o conta`() {
        assertEquals(32, chaveDoClaude(segredo).length)
        assertFalse(chaveDoClaude(segredo) in segredo)
        assertFalse(chaveDoClaude(segredo) == chaveDoClaude("$segredo."))
    }
}
