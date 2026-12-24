package piko.nucleo

import java.time.LocalDateTime
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class RecadoTeste {
    private val zap = App("WhatsApp", "com.whatsapp")
    private val insta = App("Instagram", "com.instagram.android")
    private val agora = LocalDateTime.parse("2026-12-24T17:30")
    private val recado = Recado("Oi, {nome}! Já te respondo.", setOf(zap.pacote), agora.plusHours(2), listOf("Chefe"), desde = 1_000_000)

    private fun chegou(de: String = "Ana Souza", texto: String = "Oi", app: App = zap, origem: String = de, responde: Boolean = true, grupo: Boolean = false, minha: Boolean = false, quando: Long = 2_000_000) =
        Notificacao(app, de, listOf(texto), responde, origem, grupo, minha, quando)

    @Test
    fun `vai para qualquer um, uma vez, e so ate a hora`() {
        assertTrue(recado.serve(chegou(), agora))
        assertTrue(recado.serve(chegou("+55 11 90000-0000"), agora))
        assertFalse(recado.serve(chegou(), agora.plusHours(2)))
        assertFalse(Recado().serve(chegou(), agora))
        val depois = recado.avisado(chegou())
        assertEquals(1, depois.quantos)
        assertFalse(depois.serve(chegou(), agora))
        assertFalse(depois.serve(chegou("Ana Souza (2 mensagens)", origem = "outra"), agora), "o título que conta as mensagens é da mesma pessoa")
        assertFalse(depois.serve(chegou("Ana S.", origem = "Ana Souza"), agora), "a mesma conversa")
        assertTrue(depois.serve(chegou("Bia"), agora))
    }

    @Test
    fun `nunca para grupo, banco, codigo, quem ela tirou, a propria pessoa ou o que chegou antes`() {
        val nao = listOf(
            chegou(grupo = true), chegou(minha = true), chegou(responde = false), chegou(texto = " "), chegou(texto = "Seu código é 123456"),
            chegou("Chefe"), chegou(app = insta), chegou(app = App("Loja", "br.teste.loja")), chegou(quando = 900_000), chegou(""),
        )
        for (n in nao) assertFalse(recado.copy(apps = recado.apps + "br.teste.loja").serve(n, agora), "${n.app.nome} ${n.de} ${n.textos}")
    }

    @Test
    fun `chama pelo primeiro nome da agenda, e sem nome a frase se fecha`() {
        fun nome(de: String, app: App = zap, fora: String = "") = chamarPor(chegou(de, app = app), fora)
        for ((de, sai) in listOf(
            "Ana Souza" to "Ana", "BRUNO LIMA" to "Bruno", "bia" to "Bia", "Ana 🌻" to "Ana", "Dona Lúcia Teste" to "Dona Lúcia", "Ana (3 mensagens)" to "Ana",
            "+55 11 90000-0000" to "", "~Zé" to "", "Mercado Exemplo" to "", "Dona" to "", "🌻" to "", "J" to "",
        )) assertEquals(sai, nome(de), de)
        assertEquals("", nome("Ana", insta), "no Instagram, quem escolhe o nome é quem escreve")
        assertEquals("Bruno", nome("Aurora Bruno", fora = "Aurora"), "a palavra que marca os clientes não é nome")
        assertEquals("", nome("Aurora", fora = "Aurora"))
        assertEquals("Oi, Ana! Já te respondo.", recadoPara(recado.texto, "Ana"))
        assertEquals("Oi! Já te respondo.", recadoPara(recado.texto, ""))
        assertEquals("Agora não posso.", recadoPara("{nome}, agora não posso.", ""))
    }

    @Test
    fun `o guardado volta igual, e um estragado volta desligado`() {
        val cheio = recado.avisado(chegou())
        assertEquals(cheio, lerRecado(escreverRecado(cheio)))
        for (torto in listOf("", "{}", "não é json", """{"texto":"Oi","apps":["com.whatsapp"],"ate":"amanhã"}""")) assertFalse(lerRecado(torto).vale(agora), torto)
    }

    // --- pelas ferramentas ---

    private val memoria = MemoriaDeMentira()
    private val dona = PessoaDeMentira()
    private val f = Ferramentas(CelularDeMentira(foto("Tela inicial", "com.android.launcher3")), dona, memoria, agora = { agora })

    private fun deixar(mensagem: String = "Oi, {nome}! Já te respondo.", apps: String = "\"WhatsApp\"", ate: String = "2026-12-24T19:00") =
        f.chamar("deixar_recado", """{"mensagem":"$mensagem","aplicativos":[$apps],"ate":"$ate","menos":["Chefe"]}""")

    @Test
    fun `so liga com o toque da pessoa, que le o recado inteiro, e desliga sem perguntar`() {
        dona.resposta = Resposta.NAO
        assertTrue("não quis" in deixar().erroDito)
        assertEquals(Recado(), memoria.recado)
        dona.resposta = Resposta.SIM
        assertTrue("ligado" in deixar().feito)
        val cartao = dona.cartoes.last()
        assertTrue(cartao.soToque && cartao.sempre.isEmpty())
        val lido = cartao.detalhes.joinToString()
        for (parte in listOf("Oi, Ana! Já te respondo.", "qualquer um", "WhatsApp", "hoje às 19", "Chefe")) assertTrue(parte in lido, parte)
        assertTrue(memoria.recado.vale(agora) && memoria.recado.desde > 0)
        assertTrue("Já te respondo" in f.chamar("ver_atendente").texto)
        assertTrue("desligado" in deixar(mensagem = "", apps = "", ate = "").feito)
        assertEquals(2, dona.cartoes.size)
        assertFalse(memoria.recado.vale(agora))
    }

    @Test
    fun `recusa o que nao serve antes de mostrar o cartao`() {
        val antes = listOf(
            deixar(mensagem = "{nome}"), deixar(mensagem = "x".repeat(301)), deixar(mensagem = "Me manda um pix"), deixar(mensagem = "Veja em loja.com.br"),
            deixar(mensagem = "Oi, {c1}"), deixar(apps = ""), deixar(apps = "\"Loja\""), deixar(ate = "2026-12-24T17:00"), deixar(ate = "2027-03-01T10:00"), deixar(ate = "19h"),
        )
        for (saida in antes) assertTrue(saida.erro, saida.texto)
        assertEquals(emptyList(), dona.cartoes)
        assertEquals(Recado(), memoria.recado)
        assertNull(erroDoRecado("Agora não consigo falar, mas te respondo assim que puder."))
        assertNotNull(erroDoRecado("minha senha é 1234"))
    }
}
