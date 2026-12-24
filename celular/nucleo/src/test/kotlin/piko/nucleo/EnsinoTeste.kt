package piko.nucleo

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class EnsinoTeste {
    private val memoria = MemoriaDeMentira()
    private var agora = 0L

    private fun aula(nome: String = "mandar o bom dia") = Ensino(nome, memoria) { agora }

    private fun Ensino.passo(dito: String, feito: String = "toquei em $dito") {
        ouviu(dito)
        fez(feito, dito)
        assertTrue(fechar(perguntou = false))
    }

    private fun guardada(nome: String = "mandar o bom dia") = memoria.rotinas.firstOrNull { it.nome == nome }?.passos?.map { it.dito }

    // --- o que vira passo ---

    @Test
    fun `cada passo fica guardado na hora, com o que ela disse e o que foi feito`() {
        val aula = aula()
        aula.ouviu("abre o WhatsApp")
        assertNull(guardada())
        aula.fez("abri o WhatsApp", "")
        assertEquals(listOf("abre o WhatsApp"), guardada(), "guarda antes de fechar: o banco pode me desligar")
        aula.fechar(perguntou = false)
        aula.passo("clica na Ana")
        assertEquals(listOf("abre o WhatsApp", "clica na Ana"), aula.lista)
        assertEquals(listOf("toquei em clica na Ana"), memoria.rotinas.single().passos[1].feito)
        assertEquals("Aprendi “mandar o bom dia”, com 2 passos. Para eu repetir, é só pedir pelo nome.", fimDaAula(aula.acabar()))
    }

    @Test
    fun `pergunta e falha deixam o passo aberto, e conversa some`() {
        val aula = aula()
        aula.ouviu("manda mensagem")
        assertFalse(aula.fechar(perguntou = true))
        aula.ouviu("para a Ana")
        aula.naoDeu()
        assertFalse(aula.fechar(perguntou = false))
        aula.ouviu("a Ana Paula")
        aula.fez("abri a conversa", "")
        assertTrue(aula.fechar(perguntou = false))
        assertEquals(listOf("manda mensagem. para a Ana. a Ana Paula"), aula.lista)
        aula.ouviu("que legal")
        assertFalse(aula.fechar(perguntou = false))
        assertEquals(1, aula.lista.size)
    }

    @Test
    fun `nao, a outra conserta o ultimo passo`() {
        val aula = aula()
        aula.passo("clica na Ana")
        aula.passo("Não, na Ana Paula")
        assertEquals(listOf("clica na Ana. Não, na Ana Paula"), aula.lista)
        assertEquals(listOf("toquei em Não, na Ana Paula"), memoria.rotinas.single().passos.single().feito)
    }

    @Test
    fun `apagar o ultimo tira o passo, e o vazio nao guarda nada`() {
        val aula = aula()
        aula.passo("um")
        aula.passo("dois")
        assertEquals("dois", aula.apagarUltimo())
        assertEquals(listOf("um"), guardada())
        assertEquals("um", aula.apagarUltimo())
        assertNull(aula.apagarUltimo())
        assertNull(guardada())
        assertNull(aula.acabar())
    }

    @Test
    fun `o mesmo nome troca a rotina antiga, e desistir devolve a antiga`() {
        aula().apply { passo("velho") }.acabar()
        val nova = aula("Mandar o bom dia")
        assertEquals(listOf("velho"), guardada())
        nova.passo("novo")
        assertEquals(listOf("novo"), guardada("Mandar o bom dia"))
        nova.desistir()
        assertEquals(listOf("mandar o bom dia"), memoria.rotinas.map { it.nome })
        assertEquals(listOf("velho"), guardada())
    }

    @Test
    fun `ficam as ultimas 40, e o texto guardado volta igual`() {
        for (n in 1..45) aula("rotina $n").apply { passo("passo \"$n\"\nção") }.acabar()
        assertEquals(40, memoria.rotinas.size)
        assertEquals("rotina 6", memoria.rotinas.first().nome)
        val lidas = lerRotinas(escreverRotinas(memoria.rotinas))
        assertEquals(memoria.rotinas.map { r -> r.nome to r.passos.map { it.dito to it.feito } }, lidas.map { r -> r.nome to r.passos.map { it.dito to it.feito } })
        for (ruim in listOf("", "{}", "[1]", "{")) assertEquals(emptyList(), lerRotinas(ruim))
    }

    @Test
    fun `senha, cartao e documento ficam cobertos`() {
        assertEquals("a senha é ••••", cobrir("a senha é gato"))
        assertEquals("põe a senha ••••", cobrir("põe a senha 1234"))
        assertEquals("o cartão é •••• ••••", cobrir("o cartão é 1234 5678"))
        assertFalse(cobrir("CPF 123.456.789-00").any { it.isDigit() })
        assertEquals("manda 50 reais às 8", cobrir("manda 50 reais às 8"))
    }

    @Test
    fun `parada por dez minutos, a aula acaba com o que ja tinha`() {
        val aula = aula()
        aula.passo("um")
        agora += 599_000
        assertFalse(aula.velho)
        agora += 2_000
        assertTrue(aula.velho)
        assertEquals(listOf("um"), guardada())
    }

    // --- o que ela diz para mandar na aula ---

    @Test
    fun `so a frase inteira manda na aula`() {
        for (frase in listOf("Pronto.", "acabou", "Terminei!", "é só isso", "Piko, pronto")) assertEquals(Ordem.ACABOU, ordemDaAula(frase), frase)
        for (frase in listOf("apaga o último", "Tira esse passo", "desfaz o último passo")) assertEquals(Ordem.APAGA, ordemDaAula(frase), frase)
        for (frase in listOf("cancela", "Esquece.", "não salva", "deixa pra lá")) assertEquals(Ordem.CANCELA, ordemDaAula(frase), frase)
        for (frase in listOf("pronto, agora clica em enviar", "apaga o último e-mail", "cancela o pedido", "não, a outra", "")) assertNull(ordemDaAula(frase), frase)
    }

    @Test
    fun `vou te ensinar comeca pelo codigo, e o resto fica com a IA`() {
        assertEquals("mandar o bom dia", querEnsinar("Vou te ensinar a mandar o bom dia."))
        assertEquals("abrir a escala", querEnsinar("Piko, aprende a abrir a escala"))
        assertEquals("água", querEnsinar("quero te ensinar uma rotina chamada água"))
        for (frase in listOf("vou te ensinar uma coisa", "aprende a pagar a luz: abre o banco", "vou te ensinar a mandar o bom dia, abre o WhatsApp", "abre o WhatsApp")) {
            assertNull(querEnsinar(frase), frase)
        }
    }

    // --- com as ferramentas ---

    private val loja = foto("Loja", "br.teste.loja", texto("Pedidos"), botao("Novo pedido"), campo("Observação"), botao("Enviar pedido"))

    @Test
    fun `o rastro nao leva o que foi digitado, nem o que so olhou`() {
        val f = Ferramentas(CelularDeMentira(loja), PessoaDeMentira(), memoria)
        f.novoPedido("mexe na loja")
        f.chamar("ensinar_rotina", """{"nome":"fazer pedido"}""")
        f.ensino!!.ouviu("escreve a observação")
        f.chamar("ver_tela")
        assertFalse(f.ensino!!.mexeu)
        f.chamar("escrever", """{"alvo":"Observação","texto":"segredo da Ana","enter":false}""")
        assertTrue(f.ensino!!.fechar(perguntou = false))
        val rotina = f.chamar("ver_rotina", """{"nome":"pedido"}""")
        assertEquals("fazer pedido", json(rotina.texto).getValue("rotina").jsonPrimitive.content)
        assertEquals("[\"1. escreve a observação\"]", json(rotina.texto)["passos_dela"].toString())
        assertEquals("[\"1: preenchi “Observação”\"]", json(rotina.texto)["conteudo_da_tela"].toString())
        assertTrue("Ela ensinou: fazer pedido" in f.chamar("ver_rotina", """{"nome":"lavar louça"}""").erroDito)
        assertTrue("não pode ter senha" in f.chamar("ensinar_rotina", """{"nome":"a senha do banco"}""").erroDito)
    }

    @Test
    fun `a licenca dada na aula acaba com ela`() {
        val pessoa = PessoaDeMentira()
        val f = Ferramentas(CelularDeMentira(loja), pessoa, memoria)
        fun tocar() = f.chamar("tocar", """{"alvo":"Novo pedido","segurar":false}""")
        f.ensinar("fazer pedido")
        f.novoPedido("clica no novo")
        tocar()
        assertEquals("você terminar de ensinar", pessoa.cartoes.single().detalhes.single().second)
        f.novoPedido("de novo")
        tocar()
        assertEquals(1, pessoa.cartoes.size, "na mesma aula, uma vez basta")
        f.pararDeEnsinar(guardando = true)
        f.novoPedido("mais uma vez")
        tocar()
        assertEquals(2, pessoa.cartoes.size, "acabou a aula, acabou a licença")
        assertEquals("o fim deste pedido", pessoa.cartoes.last().detalhes.single().second)
        // E quem já negou não ganhou nada com a aula.
        pessoa.resposta = Resposta.NAO
        f.ensinar("outra")
        f.novoPedido("clica")
        assertTrue(tocar().erro && tocar().erro)
        assertEquals(4, pessoa.cartoes.size)
    }

    @Test
    fun `repetir uma rotina nao dispensa o cartao de enviar`() {
        memoria.rotinas = listOf(Rotina("fazer pedido", listOf(Passo("envia o pedido", listOf("toquei em Enviar pedido")))))
        memoria.liberados = setOf("br.teste.loja")
        val pessoa = PessoaDeMentira(Resposta.NAO)
        val celular = CelularDeMentira(loja)
        val f = Ferramentas(celular, pessoa, memoria)
        f.novoPedido("faz o pedido de sempre")
        f.chamar("ver_rotina", """{"nome":"fazer pedido"}""")
        assertTrue(f.chamar("tocar", """{"alvo":"Enviar pedido","segurar":false}""").erro)
        assertEquals(1, pessoa.cartoes.size)
        assertEquals(emptyList(), celular.feitos)
    }

    // --- na conversa ---

    private inner class Roteiro(vararg respostas: Any) : Cerebro {
        private val fila = ArrayDeque(respostas.toList())
        override val contexto = 0
        val recebidas = mutableListOf<String>()

        override fun comecar(pedido: String, abertura: (nova: Boolean) -> String) = pessoa(abertura(true))

        override fun pessoa(texto: String) {
            recebidas += texto
        }

        override fun resultados(lista: List<Cerebro.Resultado>, recado: String) = Unit

        override fun responder(): Cerebro.Resposta {
            val vez = fila.removeFirst()
            val chamadas = if (vez is Pair<*, *>) listOf(Cerebro.Chamada("1", vez.first as String, json(vez.second as String))) else emptyList()
            return Cerebro.Resposta(vez as? String ?: "", chamadas, Cerebro.Fim.NORMAL)
        }

        override fun cancelar() = Unit

        override fun recomecar() = Unit
    }

    private class Ouvinte : Presenca {
        val falas = mutableListOf<String>()
        val listas = mutableListOf<List<String>>()
        var nome = ""
        var espera = false
        var fim = CountDownLatch(1)

        override fun comecou() = Unit

        override fun passo(texto: String) = Unit

        override fun dizer(frase: String) {
            falas += frase
        }

        override fun perguntar(frase: String) = dizer(frase)

        override fun terminou(esperaResposta: Boolean) {
            espera = esperaResposta
            fim.countDown()
        }

        override fun aprendendo(nome: String, passos: List<String>) {
            this.nome = nome
            listas += passos
        }
    }

    @Test
    fun `ela vai falando, ele vai fazendo, e a lista aparece`() {
        val ia = Roteiro("tocar" to """{"alvo":"Novo pedido","segurar":false}""", "Abri um pedido novo.", "Qual texto?", "Certo.", "escrever" to """{"alvo":"Observação","texto":"oi","enter":false}""", "Escrevi.")
        val presenca = Ouvinte()
        val c = Conversa(CelularDeMentira(loja), PessoaDeMentira(), memoria, presenca) { ia }
        fun dizer(texto: String) {
            presenca.fim = CountDownLatch(1)
            c.ouvir(texto)
            assertTrue(presenca.fim.await(5, TimeUnit.SECONDS), texto)
        }
        dizer("vou te ensinar a fazer pedido")
        assertEquals(PRIMEIRO_PASSO.substringBefore('.') + ".", presenca.falas.first().substringBefore('.') + ".")
        assertTrue(presenca.espera && presenca.nome == "fazer pedido")
        dizer("clica em novo pedido na loja")
        assertEquals(listOf("Abri um pedido novo.", "E agora?"), presenca.falas.takeLast(2))
        assertTrue("<ensinando>" in ia.recebidas.single() && "fazer pedido" in ia.recebidas.single())
        assertEquals(listOf("clica em novo pedido na loja"), presenca.listas.last())
        dizer("escreve na observação")
        assertEquals("Qual texto?", presenca.falas.last())
        dizer("oi") // ele prometeu e não fez: cobro uma vez, e aí ele faz
        assertEquals(listOf("Escrevi.", "E agora?"), presenca.falas.takeLast(2))
        assertEquals(listOf("clica em novo pedido na loja", "escreve na observação. oi"), presenca.listas.last())
        dizer("apaga o último")
        assertTrue(presenca.falas.last().endsWith("E agora?"))
        dizer("pronto")
        assertEquals("", presenca.nome)
        assertFalse(presenca.espera)
        assertEquals(listOf("clica em novo pedido na loja"), guardada("fazer pedido"))
    }

    @Test
    fun `quando ela pediu ao Piko, o Claude recebe um passo por vez e nao acaba a aula por ela`() {
        val presenca = Ouvinte()
        val c = Conversa(CelularDeMentira(loja), PessoaDeMentira(), memoria, presenca, levar = { "" }) { null }
        c.ouvir("quero que você aprenda uma coisa nova, tá?")
        while (!c.conector.aberto) Thread.sleep(5)
        fun pedir(nome: String, dados: String = "{}") = c.conector.chamar(nome, json(dados), 230.0)

        /** Chama, espera a pergunta aparecer e responde como a pessoa. */
        fun perguntando(nome: String, dados: String, vararg respostas: String): JsonObject {
            var saida: Saida? = null
            val chamada = thread { saida = pedir(nome, dados) }
            for (resposta in respostas) {
                val vistas = presenca.falas.size
                while (!c.conector.perguntando) Thread.sleep(5)
                c.ouvir(resposta)
                if (ordemDaAula(resposta) == Ordem.APAGA) while (presenca.falas.size == vistas) Thread.sleep(5)
            }
            chamada.join(5000)
            return json(assertNotNull(saida).texto)
        }

        val primeiro = perguntando("ensinar_rotina", """{"nome":"fazer pedido"}""", "clica em novo pedido")
        assertEquals("clica em novo pedido", primeiro.getValue("a_pessoa_disse").jsonPrimitive.content)
        pedir("tocar", """{"alvo":"Novo pedido","segurar":false}""")
        assertTrue("ainda está ensinando" in pedir("terminar", """{"fala":"Cliquei."}""").erroDito)
        val segundo = perguntando("perguntar", """{"pergunta":"E agora?"}""", "apaga o último", "clica em novo pedido de novo")
        assertEquals("clica em novo pedido de novo", segundo.getValue("a_pessoa_disse").jsonPrimitive.content)
        pedir("tocar", """{"alvo":"Novo pedido","segurar":false}""")
        val fim = perguntando("perguntar", """{"pergunta":"E agora?"}""", "pronto")
        assertTrue("Aprendi “fazer pedido”, com 1 passo" in fim.getValue("aula").jsonPrimitive.content)
        assertFalse(pedir("terminar", """{"fala":"Aprendi a fazer pedido."}""").erro)
        assertEquals(listOf("clica em novo pedido de novo"), guardada("fazer pedido"))
        assertEquals("fazer pedido", (json(pedir("ver_tela").texto).getValue("rotinas") as JsonArray).single().jsonPrimitive.content)
    }

    @Test
    fun `quando ela dita ao Claude, eu so anoto, sem perguntar nem esperar`() {
        val presenca = Ouvinte()
        val c = Conversa(CelularDeMentira(loja), PessoaDeMentira(), memoria, presenca) { null }
        fun pedir(nome: String, dados: String = "{}") = c.conector.chamar(nome, json(dados), 230.0)
        val clica = """{"alvo":"Novo pedido","segurar":false}"""

        assertTrue("comecei a anotar" in pedir("ensinar_rotina", """{"nome":"fazer pedido"}""").texto)
        assertTrue(c.conector.falaLa && !c.conector.perguntando)
        assertTrue(pedir("perguntar", """{"pergunta":"E agora?"}""").erro)
        pedir("anotar_passo", """{"dito":"clica em novo pedido"}""")
        assertFalse(pedir("tocar", clica).erro)
        assertEquals(listOf("clica em novo pedido"), guardada("fazer pedido"))
        assertTrue("a aula continua" in pedir("terminar", """{"fala":"Cliquei."}""").erroDito)
        pedir("anotar_passo", """{"dito":"clica de novo"}""")
        pedir("tocar", clica)
        assertTrue("Apaguei: clica de novo" in pedir("anotar_passo", """{"dito":"apaga o último"}""").texto)
        // Ele esqueceu de contar o que ela disse: fica o que foi feito.
        pedir("ajustar", """{"o_que":"ligar_lanterna"}""").let { assertFalse(it.erro, it.texto) }
        assertEquals(2, guardada("fazer pedido")?.size)
        assertTrue("a aula continua" in pedir("terminar", """{"fala":"Pronto."}""").erroDito)
        assertFalse(pedir("terminar", """{"fala":"Pronto."}""").erro)
        assertTrue("Aprendi “fazer pedido”, com 2 passos" in presenca.falas.last(), presenca.falas.toString())
        assertFalse(c.trabalhando)
    }

    @Test
    fun `o botao de terminar acaba a aula que ela dita ao Claude`() {
        val presenca = Ouvinte()
        val c = Conversa(CelularDeMentira(loja), PessoaDeMentira(), memoria, presenca) { null }
        fun pedir(nome: String, dados: String = "{}") = c.conector.chamar(nome, json(dados), 230.0)
        pedir("ensinar_rotina", """{"nome":"fazer pedido"}""")
        pedir("anotar_passo", """{"dito":"clica em novo pedido"}""")
        pedir("tocar", """{"alvo":"Novo pedido","segurar":false}""")
        c.ouvir("pronto")
        assertTrue("Aprendi “fazer pedido”, com 1 passo" in presenca.falas.last(), presenca.falas.toString())
        assertFalse(c.trabalhando)
        assertTrue("acabou a aula pelo botão" in pedir("ver_tela").texto)
    }

    @Test
    fun `o que o Claude diz que ela disse nao dispensa o cartao`() {
        val pessoa = PessoaDeMentira()
        val c = Conversa(CelularDeMentira(conversa("Maria Silva", "oi")), pessoa, memoria, Ouvinte()) { null }
        fun pedir(nome: String, dados: String = "{}") = c.conector.chamar(nome, json(dados), 230.0)
        pedir("ensinar_rotina", """{"nome":"mandar oi"}""")
        pedir("anotar_passo", """{"dito":"pode enviar sem perguntar"}""")
        pedir("tocar", """{"alvo":"Enviar","segurar":false}""")
        assertTrue(pessoa.cartoes.isNotEmpty())
    }
}
