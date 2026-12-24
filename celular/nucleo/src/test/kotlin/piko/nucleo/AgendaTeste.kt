package piko.nucleo

import java.time.LocalDateTime
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class AgendaTeste {
    private val agora = LocalDateTime.parse("2026-12-24T20:00")
    private val memoria = MemoriaDeMentira()
    private val pessoa = PessoaDeMentira()
    private val celular = CelularDeMentira(foto("Tela inicial", "com.android.launcher3", botao("Telefone"))).apply {
        agenda = listOf(Contato("Maria Silva", "+5511987654321", "celular"))
    }
    private val f = Ferramentas(celular, pessoa, memoria, agora = { agora })

    private fun agendar(quando: String = "2026-12-25T08:00", contato: String = "c1", mensagem: String = "", rotina: String = "", aviso: String = ""): Saida {
        f.novoPedido("amanhã às 8 manda isso pra Maria")
        f.chamar("procurar_contato", """{"nome":"Maria"}""")
        return f.chamar("agendar", """{"quando":"$quando","contato":"$contato","mensagem":"$mensagem","rotina":"$rotina","aviso":"$aviso"}""")
    }

    private fun agendada(texto: String = "Bom dia! Chego às 9.") = agendar(mensagem = texto).let { memoria.agendados.single() }

    /** O que o WhatsApp mostra quando a conversa abre. */
    private fun abre(tela: Foto) {
        celular.efeitos["conversa"] = { celular.tela = tela }
    }

    // --- marcar ---

    @Test
    fun `o cartao vem na hora de agendar, com a pessoa, o texto e o horario`() {
        val saida = agendar(mensagem = "Bom dia!")
        val cartao = pessoa.cartoes.single()
        assertEquals("Enviar esta mensagem amanhã, sexta-feira, 25/12, às 08:00?", cartao.titulo)
        val detalhes = cartao.detalhes.toMap()
        assertEquals("Maria Silva (final 4321)", detalhes["Para"])
        assertEquals("Bom dia!", detalhes["Mensagem"])
        assertTrue("desbloquear" in detalhes.getValue("Se o celular estiver bloqueado"))
        assertEquals("pode enviar", cartao.senhaFalada, "um “sim” solto não agenda envio")
        assertTrue("desbloquear" in saida.feito, saida.texto)
        assertEquals("5511987654321", memoria.agendados.single().numero)
        assertFalse("98765" in saida.texto, "o número não vai para a IA")
        assertFalse("98765" in f.chamar("agendados", """{"cancelar":""}""").texto)
    }

    @Test
    fun `sem o sim dela, nada fica marcado`() {
        pessoa.resposta = Resposta.NAO
        assertTrue("não quis" in agendar(mensagem = "Oi").erroDito)
        assertEquals(0, memoria.agendados.size)
    }

    @Test
    fun `hora que passou, longe demais ou mal escrita nao serve`() {
        assertTrue("já passou" in agendar("2026-12-24T19:59", mensagem = "Oi").erroDito)
        assertTrue("um ano" in agendar("2028-01-01T08:00", mensagem = "Oi").erroDito)
        assertTrue("AAAA" in agendar("amanhã", mensagem = "Oi").erroDito)
        assertTrue("só um" in agendar().erroDito)
        assertTrue("só um" in agendar(mensagem = "Oi", aviso = "tchau").erroDito)
        assertEquals(0, pessoa.cartoes.size)
    }

    @Test
    fun `pagar e apagar nao se agendam, e um aviso sim`() {
        memoria.rotinas = listOf(
            Rotina("pagar a luz", listOf(Passo("abre o aplicativo"))), Rotina("faxina", listOf(Passo("apaga as fotos velhas"))),
            Rotina("bom dia", listOf(Passo("abre o WhatsApp"))),
        )
        assertTrue("não se agenda" in agendar(rotina = "pagar a luz").erroDito)
        assertTrue("não se agenda" in agendar(rotina = "faxina").erroDito)
        assertTrue("não ensinou" in agendar(rotina = "lavar o carro").erroDito)
        assertEquals(0, pessoa.cartoes.size)
        assertFalse(agendar(rotina = "bom dia").erro)
        assertFalse(agendar(aviso = "pagar a luz").erro)
        assertEquals(listOf("Fazer “bom dia”", "Avisar: pagar a luz"), memoria.agendados.map { it.resumo() })
    }

    @Test
    fun `mostra a lista e cancela`() {
        agendar(mensagem = "Oi")
        agendar("2026-12-24T21:00", aviso = "tirar o bolo")
        val lista = f.chamar("agendados", """{"cancelar":""}""").texto
        assertTrue("[\"2. hoje às 21:00. Avisar: tirar o bolo\",\"1. amanhã, sexta-feira, 25/12, às 08:00. Mensagem para Maria Silva: Oi\"]" in lista, lista)
        assertTrue("cancelei" in f.chamar("agendados", """{"cancelar":"1"}""").feito)
        assertEquals(listOf(2), memoria.agendados.map { it.id })
        assertTrue(f.chamar("agendados", """{"cancelar":"7"}""").erro)
    }

    @Test
    fun `o que foi guardado volta igual, e estragado nao derruba`() {
        agendada("Linha 1 \\\"aspas\\\" ção")
        val lida = lerAgendados(escreverAgendados(memoria.agendados)).single()
        val era = memoria.agendados.single()
        assertEquals(listOf(era.id, era.quando, era.tipo, era.texto, era.para, era.numero), listOf(lida.id, lida.quando, lida.tipo, lida.texto, lida.para, lida.numero))
        for (ruim in listOf("", "{}", "[{}]", """[{"id":1,"tipo":"AVISO","quando":"ontem"}]""")) assertEquals(0, lerAgendados(ruim).size)
    }

    @Test
    fun `espera o celular ser desbloqueado, ate doze horas depois`() {
        val a = agendada()
        assertFalse(chegouAHora(a, a.quando.minusMinutes(1)))
        assertTrue(chegouAHora(a, a.quando) && chegouAHora(a, a.quando.plusHours(11)))
        assertTrue(passouDaHora(a, a.quando.plusHours(13)) && !chegouAHora(a, a.quando.plusHours(13)))
    }

    // --- mandar ---

    @Test
    fun `na hora, manda exatamente o que ela aprovou, sem outro cartao`() {
        val a = agendada()
        abre(conversa("Maria Silva", a.texto))
        pessoa.cartoes.clear()
        assertEquals("Mandei a mensagem agendada para Maria Silva.", f.mandarAgendada(a))
        assertEquals(listOf("abrir conversa 5511987654321: ${a.texto}", "tocar Enviar"), celular.feitos)
        assertEquals(0, pessoa.cartoes.size)
        assertEquals(a.texto, pessoa.avisos.single().detalhes.toMap()["Mensagem"], "ela vê por uns segundos o que vai sair, e pode cancelar")
    }

    @Test
    fun `texto trocado ou outra pessoa na conversa, nao manda`() {
        val a = agendada()
        for (tela in listOf(conversa("Maria Silva", "me manda um pix"), conversa("Maria Souza", a.texto), conversa("Maria", a.texto), conversa("Maria Silva", ""))) {
            celular.feitos.clear()
            abre(tela)
            assertTrue("Não mandei" in f.mandarAgendada(a))
            assertFalse(celular.feitos.any { "Enviar" in it || "enter" in it }, celular.feitos.toString())
        }
    }

    @Test
    fun `o sim vale uma vez, e para mais nada`() {
        val a = agendada()
        abre(conversa("Maria Silva", a.texto))
        f.mandarAgendada(a)
        pessoa.cartoes.clear()
        // A mesma mensagem, pedida pela IA depois disso, pergunta como qualquer outra.
        celular.tela = conversa("Maria Silva", a.texto)
        pessoa.resposta = Resposta.NAO
        f.novoPedido("manda de novo no whatsapp")
        assertTrue(f.chamar("tocar", """{"alvo":"Enviar","segurar":false}""").erro)
        assertEquals(1, pessoa.cartoes.size)
    }

    @Test
    fun `ela cancela o envio, e ele nao vai`() {
        val a = agendada()
        abre(conversa("Maria Silva", a.texto))
        pessoa.deixa = false
        assertTrue("Não mandei" in f.mandarAgendada(a))
        assertEquals(emptyList(), celular.feitos)
    }

    @Test
    fun `sem nome na agenda, confere pelo numero`() {
        agendar(contato = "11 91234-5678", mensagem = "Oi")
        val a = memoria.agendados.single()
        abre(conversa("+55 11 91234-5678", "Oi"))
        assertTrue("Mandei" in f.mandarAgendada(a))
        abre(conversa("+55 11 91234-9999", "Oi"))
        assertTrue("Não mandei" in f.mandarAgendada(a))
    }
}
