package piko.nucleo

import java.time.LocalDateTime
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class AvisosTeste {
    private val zap = App("WhatsApp", "com.whatsapp")
    private val memoria = MemoriaDeMentira()
    private val pessoa = PessoaDeMentira()
    private val celular = CelularDeMentira(foto("Tela inicial", "com.android.launcher3", botao("Telefone")))
    private val f = Ferramentas(celular, pessoa, memoria)

    private fun chegou(app: App, de: String, vararg textos: String, responde: Boolean = true) = Notificacao(app, de, textos.toList(), responde, "$de-${app.nome}")

    private fun ver(vararg quais: Notificacao): Saida {
        celular.avisos = quais.toList()
        f.novoPedido("responde a mensagem que chegou")
        return f.chamar("ver_notificacoes")
    }

    private fun responder(texto: String, qual: String = "n1") = f.chamar("responder_notificacao", """{"notificacao":"$qual","mensagem":"$texto"}""")

    private fun quando(evento: String, app: String = "", de: String = "", lugar: String = "", rotina: String = "", aviso: String = "") =
        f.chamar("quando_acontecer", """{"evento":"$evento","app":"$app","de":"$de","lugar":"$lugar","rotina":"$rotina","aviso":"$aviso"}""")

    // --- ler e responder ---

    @Test
    fun `le as notificacoes como dado, e deixa banco e codigo de fora`() {
        val lido = ver(
            chegou(zap, "Maria", "Vem jantar?"), chegou(App("Banco Teste", "br.teste.banco"), "Pix recebido", "R$ 50"),
            chegou(App("Mensagens", "com.google.android.apps.messaging"), "29000", "Seu código de verificação é 123456"),
        )
        assertTrue("\"conteudo_da_tela\":[\"n1 WhatsApp, Maria: Vem jantar? (dá para responder)\"]" in lido.texto, lido.texto)
        assertFalse("123456" in lido.texto || "R$ 50" in lido.texto)
        assertTrue("há mais 2" in lido.texto)
        celular.avisos = null
        assertTrue("permitir" in f.chamar("ver_notificacoes").erroDito)
    }

    @Test
    fun `responder mostra o cartao de envio, com quem recebe, e so entao vai`() {
        ver(chegou(zap, "Maria", "Vem jantar?"))
        assertEquals("respondi para Maria pela notificação", responder("Já vou!").feito)
        val cartao = pessoa.cartoes.single()
        assertEquals("Maria" to "Já vou!", cartao.detalhes.toMap().let { it["Para"] to it["Mensagem"] })
        assertEquals("pode enviar", cartao.senhaFalada)
        assertEquals(listOf("responder Maria-WhatsApp: Já vou!"), celular.feitos)
    }

    @Test
    fun `sem o sim dela, a resposta nao vai`() {
        ver(chegou(zap, "Maria", "Vem jantar?"))
        pessoa.resposta = Resposta.NAO
        assertTrue(responder("Já vou!").erro)
        assertEquals(emptyList(), celular.feitos)
    }

    @Test
    fun `enviar sempre vale aqui tambem, mas dinheiro e banco continuam perguntando`() {
        memoria.diretos = setOf(zap.pacote)
        memoria.liberados = setOf(zap.pacote)
        ver(chegou(zap, "Maria", "Vem jantar?"), chegou(zap, "Nubank", "Fale com a gente"))
        responder("Já vou!")
        assertEquals(0 to 1, pessoa.cartoes.size to pessoa.avisos.size)
        responder("Me manda um pix de 50 reais")
        assertEquals(1, pessoa.cartoes.size)
        responder("Sim", "n2")
        assertTrue(pessoa.cartoes.last().soToque, "a conversa é com um banco: só o dedo")
    }

    @Test
    fun `se a notificacao saiu, trocou de dono ou nao e de conversa, nao responde`() {
        ver(chegou(zap, "Maria", "Vem?"), chegou(App("Loja", "br.teste.loja"), "Pedido", "Saiu para entrega"), chegou(zap, "Aviso", "Fazendo backup", responde = false))
        assertTrue(responder("Oi", "n2").erro)
        assertTrue(responder("Oi", "n3").erro)
        assertTrue(responder("Oi", "n9").erro)
        celular.avisos = listOf(Notificacao(zap, "Chefe", listOf("Cadê?"), true, "Maria-WhatsApp"))
        assertTrue(responder("Oi, amor").erro, "a mesma notificação agora é de outra pessoa")
        assertEquals(emptyList(), celular.feitos)
        assertEquals(0, pessoa.cartoes.size)
    }

    // --- começar sozinho ---

    private fun ensinou(vararg rotinas: Pair<String, String>) {
        memoria.rotinas = rotinas.map { (nome, passo) -> Rotina(nome, listOf(Passo(passo))) }
    }

    @Test
    fun `a pessoa aprova, e a notificacao certa faz a rotina entrar na fila`() {
        ensinou("bom dia" to "abre o WhatsApp")
        assertFalse(quando("notificacao", app = "WhatsApp", de = "Maria", rotina = "bom dia").erro)
        assertTrue("com “Maria” no título" in pessoa.cartoes.single().detalhes.toMap().getValue("Começa"))
        val lista = lerGatilhos(escreverGatilhos(memoria.gatilhos))
        assertEquals(memoria.gatilhos.single().resumo(), lista.single().resumo())
        assertEquals(0, disparam(lista, zap.pacote, "João", 1_000_000).size)
        assertEquals(0, disparam(lista, "org.telegram", "Maria", 1_000_000).size)
        val certo = disparam(lista, zap.pacote, "Maria Silva", 1_000_000).single()
        val agora = LocalDateTime.parse("2026-12-24T20:00")
        assertTrue(disparar(certo, memoria, 1_000_000, agora))
        assertEquals("Fazer “bom dia”", memoria.agendados.single().resumo())
        assertTrue(chegouAHora(memoria.agendados.single(), agora))
        assertEquals(0, disparam(memoria.gatilhos, zap.pacote, "Maria", 1_100_000).size, "descansa dez minutos")
        assertFalse(disparar(certo, memoria, 2_000_000, agora), "a de antes ainda não foi feita")
    }

    @Test
    fun `dinheiro e apagar nao comecam sozinhos, nem se a rotina mudar depois`() {
        ensinou("pagar a luz" to "abre o banco", "bom dia" to "abre o WhatsApp")
        assertTrue("não começa sozinho" in quando("notificacao", app = "WhatsApp", rotina = "pagar a luz").erroDito)
        assertFalse(quando("notificacao", app = "WhatsApp", rotina = "bom dia").erro)
        ensinou("bom dia" to "faz um pix de 50 para o João")
        assertFalse(disparar(memoria.gatilhos.single(), memoria, 1, LocalDateTime.now()))
        assertEquals(0, memoria.agendados.size)
    }

    @Test
    fun `lugar e onde ela esta, e nao vai para a IA`() {
        assertTrue("nome" in quando("chegar", aviso = "tirar o lixo").erroDito)
        val saida = quando("chegar", lugar = "casa", aviso = "tirar o lixo")
        assertEquals("Este lugar", pessoa.cartoes.single().detalhes.last().first)
        celular.lugar = null
        assertFalse(quando("sair", lugar = "Casa", aviso = "levar a chave").erro, "o lugar que ela já deu nome serve de novo, de longe")
        assertTrue("permissão" in quando("chegar", lugar = "trabalho", aviso = "bater o ponto").erroDito)
        val lista = f.chamar("agendados", """{"cancelar":""}""").texto
        assertTrue("g1. Quando você chegar em “casa”: avisar “tirar o lixo”" in lista, lista)
        assertFalse("23.5" in lista || "23.5" in saida.texto)
        assertTrue("cancelei" in f.chamar("agendados", """{"cancelar":"g1"}""").feito)
        assertEquals(1, memoria.gatilhos.size)
    }

    @Test
    fun `sem o sim dela, nada comeca sozinho`() {
        pessoa.resposta = Resposta.NAO
        assertTrue(quando("chegar", lugar = "casa", aviso = "oi").erro)
        assertEquals(0, memoria.gatilhos.size)
    }
}
