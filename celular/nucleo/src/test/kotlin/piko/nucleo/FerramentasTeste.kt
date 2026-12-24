package piko.nucleo

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class FerramentasTeste {
    private val banco = BancoDeMentira()
    private var celular = banco.celular()
    private val pessoa = PessoaDeMentira()
    private val memoria = MemoriaDeMentira()

    private fun ferramentas(pedido: String, tela: Foto? = null): Ferramentas {
        if (tela != null) celular = CelularDeMentira(tela)
        return Ferramentas(celular, pessoa, memoria).also { it.novoPedido(pedido) }
    }

    private fun Ferramentas.tocar(alvo: String) = chamar("tocar", """{"alvo":"$alvo","segurar":false}""")

    private fun Ferramentas.escrever(alvo: String, texto: String, enter: Boolean = false) =
        chamar("escrever", """{"alvo":"$alvo","texto":"$texto","enter":$enter}""")

    @Test
    fun `celular lento, a IA recebe a tela nova e nao a antiga`() {
        val f = ferramentas("abre os detalhes na Loja", foto("Loja", "br.teste.loja", texto("Pedidos"), botao("Ver detalhes")))
        f.situacao()
        var espera = 0
        celular.aoDormir = { if (++espera == 3) celular.tela = foto("Loja", "br.teste.loja", texto("Detalhes do pedido"), texto("Chega amanhã")) }
        val saida = f.tocar("Ver detalhes")
        assertTrue(saida.linhas.any { "Chega amanhã" in it }, saida.texto)
        // Se não muda mesmo, desiste logo.
        celular.tela = foto("Loja", "br.teste.loja", texto("Pedidos"), botao("Ver detalhes"))
        f.situacao()
        espera = 10
        assertTrue("igual" in f.tocar("Ver detalhes").texto)
        assertTrue(espera in 11..20, "$espera")
    }

    @Test
    fun `o que a pessoa autorizou num aplicativo nao vale em outro`() {
        val f = ferramentas("paga 50 reais no Banco Teste e na Loja", banco(texto("Confira"), texto("Valor"), texto("R$ 50,00"), texto("Para"), texto("Maria Silva"), botao("Continuar")))
        f.tocar("Continuar")
        assertEquals(1, pessoa.cartoes.size)
        celular.tela = foto("Loja", "br.teste.loja", texto("Total"), texto("R$ 50,00"), botao("Comprar"))
        f.tocar("Comprar")
        assertEquals(2, pessoa.cartoes.size)
    }

    @Test
    fun `avisar que o pix foi feito nao e comprovante`() {
        val f = ferramentas("manda um pix de 50 reais pra Maria e avisa ela")
        f.ateConferir()
        f.tocar("Transferir")
        for (dito in listOf("Pix feito!", "Comprovante de Pix R$ 50,00")) {
            celular.tela = conversaCom("Maria Silva", listOf(texto(dito)), dito)
            f.chamar("ver_tela")
            assertFalse(f.comprovado, dito)
        }
        celular.tela = banco.comprovante
        f.chamar("ver_tela")
        assertTrue(f.comprovado)
    }

    // --- o Pix, do começo ao fim ---

    private fun Ferramentas.ateConferir() {
        for (saida in listOf(
            chamar("abrir_app", """{"nome":"Banco Teste"}"""), tocar("Área Pix"), escrever("Nome, CPF ou chave", "maria@exemplo.com"),
            tocar("Continuar"), tocar("Continuar"),
        )) assertFalse(saida.erro, saida.texto)
    }

    @Test
    fun `pix inteiro pergunta uma vez, e a senha fica com a pessoa`() {
        val f = ferramentas("manda um pix de 50 reais pra Maria")
        f.ateConferir()
        assertEquals(emptyList(), pessoa.cartoes)
        val final = f.tocar("Transferir")
        assertFalse(final.erro, final.texto)
        assertEquals("Fazer este Pix?", pessoa.cartoes.single().titulo)
        assertEquals(emptyList(), pessoa.cartoes.single().avisos)
        assertTrue("senha" in final.texto && "esperar_pessoa" in final.texto)
        assertFalse(f.comprovado)

        assertTrue(f.tocar("1").erro)
        pessoa.durante = { celular.tela = banco.comprovante }
        val depois = f.chamar("esperar_pessoa", """{"recado":"Digite a sua senha"}""")
        assertTrue("Pix enviado" in depois.linhas)
        assertTrue(f.comprovado)
        assertEquals(1, celular.feitos.count { it == "tocar final" })
        assertFalse(celular.feitos.any { it == "tocar 1" })
    }

    @Test
    fun `sem autorizacao nao toca`() {
        val f = ferramentas("manda um pix de 50 reais pra Maria")
        f.ateConferir()
        pessoa.resposta = Resposta.NAO
        val saida = f.tocar("Transferir")
        assertTrue(saida.erro)
        assertTrue("não autorizou" in saida.erroDito)
        assertFalse("tocar final" in celular.feitos)
        assertFalse(f.concluiu)
    }

    @Test
    fun `valor que muda enquanto a pessoa le o cartao cancela`() {
        val f = ferramentas("manda um pix de 50 reais pra Maria")
        f.ateConferir()
        pessoa.durante = { celular.tela = BancoDeMentira(valor = "R$ 5.000,00").conferir }
        val saida = f.tocar("Transferir")
        assertTrue("a tela mudou" in saida.erroDito)
        assertFalse("tocar final" in celular.feitos)
    }

    @Test
    fun `destino que muda enquanto a pessoa le o cartao cancela`() {
        val f = ferramentas("manda um pix de 50 reais pra Maria")
        f.ateConferir()
        pessoa.durante = { celular.tela = BancoDeMentira(nome = "Outra Pessoa").conferir }
        assertTrue("a tela mudou" in f.tocar("Transferir").erroDito)
        assertFalse("tocar final" in celular.feitos)
    }

    @Test
    fun `uma autorizacao paga uma vez so`() {
        val f = ferramentas("manda um pix de 50 reais pra Maria")
        f.ateConferir()
        celular.efeitos.remove("final")
        f.tocar("Transferir")
        f.tocar("Transferir")
        assertEquals(2, pessoa.cartoes.size)
    }

    @Test
    fun `conferencia aprovada vale para o botao final igual, e so para ele`() {
        val duas = BancoDeMentira(rotulo = "Continuar")
        celular = duas.celular()
        celular.efeitos["final"] = { celular.tela = BancoDeMentira(rotulo = "Transferir").conferir }
        val f = ferramentas("manda um pix de 50 reais pra Maria")
        f.ateConferir()
        f.tocar("Continuar")
        assertEquals(1, pessoa.cartoes.size)
        f.tocar("Transferir")
        assertEquals(1, pessoa.cartoes.size)
        f.tocar("Transferir")
        assertEquals(2, pessoa.cartoes.size)
    }

    @Test
    fun `conferencia aprovada nao vale para outro valor`() {
        celular = BancoDeMentira(rotulo = "Continuar").celular()
        celular.efeitos["final"] = { celular.tela = BancoDeMentira(rotulo = "Transferir", valor = "R$ 900,00").conferir }
        val f = ferramentas("manda um pix de 50 reais pra Maria")
        f.ateConferir()
        f.tocar("Continuar")
        f.tocar("Transferir")
        assertEquals(2, pessoa.cartoes.size)
        assertTrue(pessoa.cartoes.last().avisos.single().startsWith("O valor da tela não é o que você falou"))
    }

    @Test
    fun `comprovante velho ou de outro valor nao prova nada`() {
        val f = ferramentas("manda um pix de 50 reais pra Maria")
        f.ateConferir()
        celular.efeitos["final"] = { celular.tela = BancoDeMentira(valor = "R$ 30,00").comprovante }
        f.tocar("Transferir")
        assertFalse(f.comprovado)
        val extrato = banco(texto("Extrato"), linha("Pix enviado", "Maria Silva", "R$ 50,00", "ontem"))
        celular.tela = extrato
        f.chamar("ver_tela")
        assertFalse(f.comprovado)
        val g = ferramentas("quanto eu gastei hoje?", banco.comprovante)
        g.chamar("ver_tela")
        assertFalse(g.comprovado) // ninguém pagou nada neste pedido
    }

    @Test
    fun `compartilhar comprovante nao parece outro pix`() {
        val f = ferramentas("compartilha o comprovante do banco", banco(texto("Pix enviado"), texto("R$ 50,00"), botao("Compartilhar comprovante")))
        f.tocar("Compartilhar comprovante")
        assertEquals("Tocar em “Compartilhar comprovante”?", pessoa.cartoes.single().titulo)
        assertFalse(f.comprovado)
    }

    @Test
    fun `se a pessoa conclui com a mao dela, o comprovante vale`() {
        val f = ferramentas("manda um pix de 50 reais pra Maria")
        f.ateConferir()
        pessoa.durante = { celular.tela = banco.comprovante }
        f.chamar("esperar_pessoa", """{"recado":"Confirme no aplicativo"}""")
        assertTrue(f.comprovado)
        assertEquals(emptyList(), pessoa.cartoes)
    }

    @Test
    fun `banco nao vira imagem`() {
        val f = ferramentas("manda um pix pra Maria", banco.conferir)
        assertTrue(f.chamar("olhar").erro)
        celular.tela = conversa("Maria", "")
        assertFalse(f.chamar("olhar").erro)
        celular.tela = banco.conferir
        assertTrue("a tela mudou" in f.chamar("tocar_em", """{"x":10,"y":10,"descricao":"voltar"}""").erroDito)
    }

    // --- senha ---

    @Test
    fun `senha nao se escreve nem se toca`() {
        val f = ferramentas("entra na rede com a senha 1234", foto("Rede", "br.rede", campo("Usuário"), campo("Senha", senha = true), botao("Entrar")))
        assertTrue("só com a pessoa" in f.escrever("Senha", "1234").erroDito)
        assertTrue(f.tocar("Entrar").erro)
        assertEquals(emptyList(), celular.feitos)
    }

    @Test
    fun `guardador de senhas nao e lido`() {
        val f = ferramentas("abre o Bitwarden", foto("Bitwarden", "com.x8bit.bitwarden", linha("Banco", "ana: segredo")))
        assertFalse("segredo" in f.situacao().toString())
        assertTrue(f.chamar("abrir_app", """{"nome":"Bitwarden"}""").erro)
        assertTrue(f.tocar("Banco").erro)
    }

    @Test
    fun `nada de senha nem documento nas anotacoes`() {
        val f = ferramentas("lembra disso")
        for (nota in listOf("a senha do banco é 1234", "CPF da Ana: 123.456.789-00", "cartão 5555 4444 3333 2222")) {
            assertTrue(f.chamar("lembrar", """{"nota":"$nota"}""").erro, nota)
        }
        assertFalse(f.chamar("lembrar", """{"nota":"o banco dela é o Banco Teste"}""").erro)
        assertEquals(listOf("o banco dela é o Banco Teste"), memoria.notas)
    }

    // --- mensagem ---

    private fun comMaria() {
        celular.agenda = listOf(Contato("Maria Silva", "+55 (11) 98765-4321", "celular"), Contato("Mário", "11912345678"))
        celular.efeitos["conversa"] = { celular.tela = conversa("Maria Silva", celular.feitos.last().substringAfter(": ")) }
    }

    @Test
    fun `mensagem abre escrita e so sai com autorizacao`() {
        val f = ferramentas("manda mensagem pra Maria dizendo que chego às 8")
        comMaria()
        val achados = f.chamar("procurar_contato", """{"nome":"Maria"}""")
        assertTrue("c1" in achados.texto && "4321" in achados.texto)
        assertFalse("98765" in achados.texto)
        val aberta = f.chamar("whatsapp", """{"contato":"c1","mensagem":"Oi, Maria! Chego às 8."}""")
        assertTrue("sem enviar" in aberta.feito)
        assertEquals("abrir conversa 5511987654321: Oi, Maria! Chego às 8.", celular.feitos.last())
        assertFalse(f.concluiu)
        assertEquals(emptyList(), pessoa.cartoes)
        f.tocar("Enviar")
        assertEquals(listOf("Para" to "Maria Silva", "Mensagem" to "Oi, Maria! Chego às 8."), pessoa.cartoes.single().detalhes)
        assertTrue(f.concluiu)
    }

    @Test
    fun `a tela que ainda se ajeita depois do cartao nao derruba o que foi autorizado`() {
        val pronta = conversa("Maria", "Chego às 8")
        val f = ferramentas("avisa a Maria pelo whatsapp que chego às 8", pronta)
        // O cartão saiu, o teclado também, e por um instante o campo não está na tela.
        val semCampo = foto("WhatsApp", "com.whatsapp", linha("Maria", "online", caixa = Caixa(130, 80, 700, 200)), icone("Enviar", "com.whatsapp:id/send"))
        pessoa.durante = { celular.tela = semCampo }
        celular.aoDormir = { celular.tela = pronta }
        assertFalse(f.tocar("Enviar").erro)
        assertEquals(listOf("tocar Enviar"), celular.feitos)
        // Se ela não volta a ser o que era, nada acontece.
        for (outra in listOf(semCampo, conversa("João", "Chego às 8"), conversa("Maria", "Não chego às 8"))) {
            val g = ferramentas("avisa a Maria pelo whatsapp que chego às 8", pronta)
            pessoa.durante = { celular.tela = outra }
            assertTrue("a tela mudou" in g.tocar("Enviar").erroDito)
            assertEquals(emptyList(), celular.feitos)
        }
    }

    /** Uma conversa em que o texto aparece no campo, como num aplicativo de verdade. */
    private fun conversando(pedido: String, quem: String = "Maria"): Ferramentas {
        val f = ferramentas(pedido, conversa(quem, ""))
        celular.efeitos["escrever Mensagem"] = { celular.tela = conversa(quem, celular.feitos.last().removePrefix("escrever ")) }
        return f
    }

    @Test
    fun `escrever com enter usa o botao de enviar da conversa`() {
        val f = conversando("avisa a Maria que eu chego às 8")
        assertEquals("escrevi, e a mensagem foi", f.escrever("Mensagem", "Chego às 8", enter = true).feito)
        assertEquals(listOf("escrever Chego às 8", "tocar Enviar"), celular.feitos)
        assertEquals("Chego às 8", pessoa.cartoes.single().detalhes.toMap()["Mensagem"])
        assertTrue(f.concluiu)
    }

    @Test
    fun `sem o botao de enviar, vale o enter, e se ele so pula linha a IA fica sabendo`() {
        fun semBotao(escrito: String) = foto("WhatsApp", "com.whatsapp", texto("Maria"), campo("Mensagem", escrito), icone("Emoji"))
        for (envia in listOf(true, false)) {
            val f = ferramentas("avisa a Maria que eu chego às 8", semBotao(""))
            celular.efeitos["escrever Mensagem"] = { celular.tela = semBotao("Chego às 8") }
            celular.efeitos["enter"] = { celular.tela = semBotao(if (envia) "" else "Chego às 8\n") }
            val saida = f.escrever("Mensagem", "Chego às 8", enter = true)
            assertEquals(envia, "a mensagem foi" in saida.texto, saida.texto)
            assertEquals(!envia, saida.erro && "continua escrita no campo" in saida.erroDito, saida.texto)
            assertEquals(envia, f.concluiu)
            assertEquals(listOf("escrever Chego às 8", "enter"), celular.feitos)
        }
    }

    @Test
    fun `toque que nao pega vai com o dedo, e se nada adianta a IA fica sabendo`() {
        val f = ferramentas("avisa a Maria que eu chego às 8", conversa("Maria", "Chego às 8"))
        celular.efeitos["Enviar"] = {}
        val saida = f.tocar("Enviar")
        assertTrue("continua escrita no campo" in saida.erroDito, saida.texto)
        assertEquals(2, celular.feitos.size)
        assertFalse(f.concluiu)
        val g = ferramentas("avisa a Maria que eu chego às 8", conversa("Maria", "Chego às 8"))
        celular.efeitos["Enviar"] = {}
        celular.efeitos[celular.tela.raizes[0].filhos.last().caixa.let { "${it.x},${it.y}" }] = { celular.tela = conversa("Maria", "") }
        assertEquals("toquei em Enviar, e a mensagem foi", g.tocar("Enviar").feito)
        assertEquals(2, pessoa.cartoes.size, "uma pergunta por mensagem")
    }

    @Test
    fun `se um aviso cobriu a conversa, nao digo que a mensagem foi`() {
        val f = ferramentas("avisa a Maria que eu chego às 8", conversa("Maria", "Chego às 8"))
        celular.efeitos["Enviar"] = { celular.tela = foto("WhatsApp", "com.whatsapp", texto("Não foi possível enviar"), botao("OK")) }
        assertEquals("toquei em Enviar, e a conversa saiu da tela. Veja se a mensagem foi", f.tocar("Enviar").feito)
    }

    @Test
    fun `o segundo toque so completa a mesma mensagem para a mesma pessoa`() {
        for (outra in listOf(conversa("Chefe", "Chego às 8"), foto("WhatsApp", "com.whatsapp", texto("Maria"), campo("Mensagem", "Chego às 8"), icone("Fazer Pix")))) {
            val f = ferramentas("avisa a Maria que eu chego às 8", conversa("Maria", "Chego às 8"))
            celular.efeitos["Enviar"] = { celular.tela = outra }
            assertTrue("continua escrita no campo" in f.tocar("Enviar").erroDito)
            assertEquals(listOf("tocar Enviar"), celular.feitos)
            assertFalse(f.concluiu)
        }
    }

    @Test
    fun `com um banco, o toque que nao pegou nao se repete`() {
        val f = ferramentas("diz sim pro Banco Teste", conversa("Banco Teste", "sim"))
        celular.efeitos["Enviar"] = {}
        assertTrue("continua escrita no campo" in f.tocar("Enviar").erroDito)
        assertEquals(listOf("tocar Enviar"), celular.feitos)
        assertTrue(pessoa.cartoes.single().soToque)
    }

    // --- mensagem sem perguntar ---

    @Test
    fun `depois do sempre dela, a mensagem so avisa`() {
        val f = ferramentas("avisa a Maria", conversa("Maria", "Chego às 8"))
        assertEquals(emptySet(), memoria.diretos)
        pessoa.resposta = Resposta.SEMPRE
        f.tocar("Enviar")
        assertEquals("Enviar sempre no WhatsApp", pessoa.cartoes.single().sempre)
        assertEquals(setOf("com.whatsapp"), memoria.diretos)
        val g = ferramentas("", conversa("João", "Já saí"))
        assertEquals("toquei em Enviar, e a mensagem foi", g.tocar("Enviar").feito)
        assertEquals(1, pessoa.cartoes.size)
        assertEquals(listOf("Para" to "João", "Mensagem" to "Já saí"), pessoa.avisos.single().detalhes)
        // Em outro aplicativo, ela ainda não deixou.
        val h = ferramentas("", foto("Telegram", "org.telegram.messenger", texto("João"), campo("Mensagem", "Já saí"), icone("Enviar")))
        pessoa.resposta = Resposta.NAO
        assertTrue("não autorizou" in h.tocar("Enviar").erroDito)
        assertEquals(1, pessoa.avisos.size)
        // Ela pediu para voltar a perguntar no uso do aplicativo: a mensagem também volta.
        memoria.liberados = emptySet()
        pessoa.cartoes.clear()
        ferramentas("", conversa("João", "Já saí")).tocar("Enviar")
        assertEquals("Enviar?", pessoa.cartoes.single().titulo)
        assertEquals(1, pessoa.avisos.size)
    }

    @Test
    fun `cancelou no aviso, nao vai`() {
        direto()
        pessoa.deixa = false
        val f = ferramentas("avisa a Maria", conversa("Maria", "Chego às 8"))
        assertTrue("cancelou" in f.tocar("Enviar").erroDito)
        assertEquals(emptyList(), celular.feitos)
        // E se a conversa mudou enquanto o aviso estava aberto, também não.
        pessoa.deixa = true
        pessoa.durante = { celular.tela = conversa("Chefe", "Chego às 8") }
        assertTrue("a tela mudou" in f.tocar("Enviar").erroDito)
        assertEquals(emptyList(), celular.feitos)
        // Tocou na tela em vez de tocar em Cancelar: ela quis parar.
        val g = ferramentas("avisa a Maria", conversa("Maria", "Chego às 8"))
        pessoa.durante = { celular.tocou = true }
        assertTrue("mexeu na tela" in g.tocar("Enviar").erroDito)
        assertEquals(emptyList(), celular.feitos)
    }

    @Test
    fun `mesmo onde ela deixou, mensagem com dinheiro, codigo ou endereco pergunta`() {
        direto()
        pessoa.resposta = Resposta.SEMPRE // um sim a esta mensagem não muda nada nas outras
        val delicadas = listOf(
            "Me faz um pix de 50", "Preciso de 500 reais", "Me empresta R$ 80,00?", "Deposita na minha conta", "O código é gato", "a senha é gato", "482913", "é 482-913 viu",
            "olha isso www.premio.top", "https://exemplo.com", "entra em premio-gratis.com.br", "a ".repeat(300),
        )
        for (mensagem in delicadas) {
            pessoa.cartoes.clear()
            ferramentas("", conversa("Maria", mensagem)).tocar("Enviar")
            assertEquals("", pessoa.cartoes.single().sempre, mensagem)
        }
        // Banco que atende por mensagem, conversa que não deu para saber com quem é, foto com legenda, escolha de quem recebe e e-mail.
        fun tela(alto: String, campo: String, pacote: String = "com.whatsapp") = foto("App", pacote, texto(alto), campo(campo, "Chego às 8"), icone("Enviar"))
        val semNome = foto("WhatsApp", "com.whatsapp", No(texto = "Oi", caixa = Caixa(40, 700, 1040, 800)), campo("Mensagem", "Chego às 8"), icone("Enviar"))
        memoria.diretos += "com.google.android.gm"
        memoria.liberados += "com.google.android.gm"
        val outras = listOf(
            conversa("Banco Teste", "sim"), semNome, tela("Maria", "Adicione uma legenda…"), tela("Enviar para…", "Mensagem"), tela("Maria", "Responder", "com.google.android.gm"),
        )
        for (tela in outras) {
            pessoa.cartoes.clear()
            ferramentas("", tela).tocar("Enviar")
            assertEquals("", pessoa.cartoes.single().sempre)
        }
        assertEquals(emptyList(), pessoa.avisos)
        assertEquals(setOf("com.whatsapp", "com.google.android.gm"), memoria.diretos)
        // E as de todo dia vão.
        for (mensagem in listOf("Chego às 19:30, casa 1204", "Feliz 2027! Beijo.", "Me liga no 98765-4321", "Comprei 3 pães e 200 g de queijo")) {
            ferramentas("", conversa("Maria", mensagem)).tocar("Enviar")
            assertEquals(mensagem, pessoa.avisos.last().detalhes.toMap()["Mensagem"])
        }
    }

    // --- botão de rotina sem perguntar ---

    private val endereco = "script.exemplo.com/macros/s/abc/exec"

    private fun demanda(quantidade: String, botao: String = "Enviar demanda", site: String = endereco, vararg antes: No) = foto(
        "Chrome", "com.android.chrome", campo("Pesquise ou digite o endereço", site, "com.android.chrome:id/url_bar"), texto("Este aplicativo foi criado por um usuário"),
        *antes, campo("Cliente", "Loja de Exemplo"), campo("Quantidade", quantidade), botao(botao),
    )

    private val chaveDaDemanda = "com.android.chrome\n$endereco\nenviar demanda"

    @Test
    fun `depois do sempre dela, o botao de rotina so conta os segundos`() {
        pessoa.resposta = Resposta.SEMPRE
        assertFalse(ferramentas("", demanda("50")).tocar("Enviar demanda").erro)
        assertEquals("Sempre, contando 3 segundos", pessoa.cartoes.single().sempre)
        assertEquals(setOf(chaveDaDemanda), memoria.botoes)
        assertEquals(emptySet(), memoria.liberados, "o sim é ao botão, e não ao navegador inteiro")
        pessoa.resposta = Resposta.NAO
        assertFalse(ferramentas("", demanda("60")).tocar("Enviar demanda").erro)
        assertEquals("60", pessoa.avisos.single().detalhes.toMap()["Quantidade"])
        assertEquals("Toco em “Enviar demanda” em 3…", pessoa.avisos.single().contando(3))
        assertEquals(1, pessoa.cartoes.size)
        // Outro site, outra página e outro botão ainda perguntam.
        for (tela in listOf(demanda("60", site = "outro.exemplo.com/form"), demanda("60", site = "$endereco/outra"), demanda("60", "Aprovar"))) {
            val f = ferramentas("", tela)
            assertTrue("não autorizou" in f.tocar(if (tela.raizes.single().filhos.last().texto == "Aprovar") "Aprovar" else "Enviar demanda").erroDito)
        }
        assertEquals(1, pessoa.avisos.size)
    }

    @Test
    fun `no botao de rotina, cancelar, mexer na tela ou ela mudar impedem o toque`() {
        memoria.botoes = setOf(chaveDaDemanda)
        pessoa.deixa = false
        val f = ferramentas("", demanda("50"))
        assertTrue("cancelou" in f.tocar("Enviar demanda").erroDito)
        pessoa.deixa = true
        pessoa.durante = { celular.tocou = true }
        assertTrue("mexeu na tela" in ferramentas("", demanda("50")).tocar("Enviar demanda").erroDito)
        assertEquals(emptyList(), celular.feitos)
        pessoa.durante = { celular.tela = demanda("5000") }
        assertTrue("a tela mudou" in ferramentas("", demanda("50")).tocar("Enviar demanda").erroDito)
        assertEquals(emptyList(), celular.feitos)
    }

    @Test
    fun `o mesmo formulario de novo, ou muitos seguidos, voltam a perguntar`() {
        memoria.botoes = setOf(chaveDaDemanda)
        val f = ferramentas("", demanda("1"))
        fun enviar(quantidade: String) {
            f.novoPedido("")
            celular.tela = demanda(quantidade)
            assertFalse(f.tocar("Enviar demanda").erro)
        }
        enviar("1")
        enviar("1")
        assertEquals(listOf(1, 1), listOf(pessoa.avisos.size, pessoa.cartoes.size), "repetido pergunta")
        for (n in 2..10) enviar("$n")
        assertEquals(listOf(10, 1), listOf(pessoa.avisos.size, pessoa.cartoes.size))
        enviar("11")
        assertEquals(listOf(10, 2), listOf(pessoa.avisos.size, pessoa.cartoes.size), "o décimo primeiro pergunta")
    }

    private val pedir = Rotina("pedir material", listOf(Passo("envia a demanda", emptyList()), Passo("aprova a demanda", emptyList())))

    private fun Ferramentas.verRotina(nome: String = "pedir material") = chamar("ver_rotina", """{"nome":"$nome"}""")

    @Test
    fun `na rotina, um sempre vale para a demanda inteira, com qualquer cliente e quantidade`() {
        memoria.rotinas = listOf(pedir)
        pessoa.resposta = Resposta.SEMPRE
        val f = ferramentas("", demanda("50"))
        f.verRotina()
        val enviou = f.tocar("Enviar demanda")
        assertEquals("Sempre nesta rotina, contando 3 segundos", pessoa.cartoes.single().sempre)
        assertTrue("aprova a demanda" in enviou.texto, "lembra a IA do que falta")
        pessoa.resposta = Resposta.NAO
        // O Claude pausou e voltou em outro pedido: ainda é a mesma demanda.
        f.novoPedido("", ouvi = false)
        assertEquals("pedir material", f.pendente?.rotina?.nome)
        celular.tela = demanda("50", "Aprovar")
        assertFalse(f.tocar("Aprovar").erro)
        f.terminou()
        // Outra demanda, e a mesma de novo: nenhuma pergunta. A igual avisa.
        for (quantidade in listOf("70", "50")) for (botao in listOf("Enviar demanda", "Aprovar")) {
            f.novoPedido("")
            f.verRotina()
            celular.tela = demanda(quantidade, botao)
            assertFalse(f.tocar(botao).erro, "$quantidade $botao")
        }
        assertEquals(1, pessoa.cartoes.size)
        assertEquals(listOf(false, false, false, true, true), pessoa.avisos.map { "Atenção" in it.detalhes.toMap() })
    }

    @Test
    fun `o sempre da rotina nao vale fora dela, em outro lugar, para dinheiro nem para apagar`() {
        val outra = Rotina("contar material", listOf(Passo("salva", emptyList())))
        memoria.rotinas = listOf(pedir, outra)
        pessoa.resposta = Resposta.NAO
        memoria.botoes = setOf("com.android.chrome\n$endereco\nrotina pedir material")
        fun pergunta(tela: Foto, botao: String, rotina: String?) {
            pessoa.cartoes.clear()
            val f = ferramentas("", tela)
            rotina?.let { f.verRotina(it) }
            assertTrue("não autorizou" in f.tocar(botao).erroDito, "$botao $rotina")
            assertEquals(1, pessoa.cartoes.size)
        }
        pergunta(demanda("50"), "Enviar demanda", null)
        pergunta(demanda("50"), "Enviar demanda", "contar material")
        pergunta(demanda("50", site = "outro.exemplo.com/form"), "Enviar demanda", "pedir material")
        pergunta(demanda("50", "Excluir demanda"), "Excluir demanda", "pedir material")
        pergunta(demanda("50", "Pagar"), "Pagar", "pedir material")
        pergunta(demanda("50", antes = arrayOf(texto("Total"), texto("R$ 89,90"))), "Enviar demanda", "pedir material")
        assertEquals(emptyList(), pessoa.avisos)
        // Repetir a mesma demanda, sem ninguém ter pedido outra, continua perguntando. E cancelar continua valendo.
        val f = ferramentas("", demanda("50"))
        f.verRotina()
        assertFalse(f.tocar("Enviar demanda").erro)
        pessoa.cartoes.clear()
        celular.tela = demanda("50")
        assertTrue("não autorizou" in f.tocar("Enviar demanda").erroDito)
        pessoa.deixa = false
        celular.tela = demanda("60")
        assertTrue("cancelou" in f.tocar("Enviar demanda").erroDito)
    }

    @Test
    fun `dinheiro, apagar, publicar, termos e lugar desconhecido nunca vao sozinhos`() {
        pessoa.resposta = Resposta.SEMPRE
        fun nunca(tela: Foto, botao: String) {
            pessoa.cartoes.clear()
            ferramentas("", tela).tocar(botao)
            assertEquals("", pessoa.cartoes.first().sempre, botao)
        }
        for (botao in listOf("Excluir demanda", "Enviar pedido", "Pagar", "Publicar", "Aceitar", "Permitir", "Confirmar assinatura", "Confirmar exclusão", "Aprovar todos", "Enviar pix")) {
            nunca(demanda("50", botao), botao)
        }
        nunca(demanda("50", antes = arrayOf(texto("Total"), texto("R$ 89,90"))), "Enviar demanda")
        nunca(demanda("50", site = ""), "Enviar demanda")
        nunca(demanda("50", site = "script.exemplo.com/macros/s/…"), "Enviar demanda")
        // Um campo da página com cara de barra de endereço não serve.
        nunca(foto("Chrome", "com.android.chrome", campo("Site", endereco, "url_bar"), campo("Quantidade", "5"), botao("Enviar demanda")), "Enviar demanda")
        nunca(foto("Correio", "com.google.android.gm", texto("Novo"), campo("Assunto", "Oi"), botao("Enviar")), "Enviar")
        assertEquals(emptySet(), memoria.botoes)
        // O “sempre” que chegasse por engano num cartão que não o oferece também não vale nada.
        assertEquals(emptyList(), pessoa.avisos)
    }

    @Test
    fun `numa fila de aprovacoes, o cartao diz o que esta sendo aprovado`() {
        fun fila(primeira: String, segunda: String) = foto(
            "Chrome", "com.android.chrome", campo("Endereço", endereco, "com.android.chrome:id/url_bar"), texto("Este aplicativo foi criado por um usuário"),
            texto(primeira), texto("50 unidades"), botao("Aprovar", aoTocar = "primeira"), texto(segunda), texto("7 unidades"), botao("Aprovar", aoTocar = "segunda"),
        )
        val f = ferramentas("", fila("Demanda 1", "Demanda 2"))
        f.situacao()
        val segundo = ler(fila("Demanda 1", "Demanda 2")).itens.last { it.nome == "Aprovar" }.id
        pessoa.resposta = Resposta.SEMPRE
        assertFalse(f.tocar(segundo).erro)
        assertEquals("Demanda 2. 7 unidades", pessoa.cartoes.single().detalhes.toMap()["Na tela"])
        // A fila andou enquanto eu contava: o botão é outro.
        pessoa.durante = { celular.tela = fila("Demanda 3", "Demanda 4") }
        celular.tela = fila("Demanda 2", "Demanda 3")
        assertTrue("a tela mudou" in f.tocar(segundo).erroDito)
        assertEquals(listOf("tocar segunda"), celular.feitos)
    }

    private fun direto() {
        memoria.diretos = setOf("com.whatsapp")
        memoria.liberados = setOf("com.whatsapp")
    }

    @Test
    fun `depois de tres pessoas seguidas volta a perguntar`() {
        var agora = 0L
        direto()
        celular = CelularDeMentira(conversa("Maria", "Feliz Natal!"))
        val f = Ferramentas(celular, pessoa, memoria, relogio = { agora })
        fun mandar(quem: String) {
            f.novoPedido("") // um pedido novo não zera a conta
            celular.tela = conversa(quem, "Feliz Natal!")
            assertFalse(f.tocar("Enviar").erro)
        }
        for (quem in listOf("Maria", "João", "Ana", "Maria")) mandar(quem)
        assertEquals(4, pessoa.avisos.size)
        assertEquals(0, pessoa.cartoes.size)
        mandar("Pedro")
        assertEquals("Pedro", pessoa.cartoes.single().detalhes.toMap()["Para"])
        agora = 700_000
        mandar("Pedro")
        assertEquals(1, pessoa.cartoes.size)
    }

    @Test
    fun `a IA nao consegue ligar o envio sem perguntar`() {
        val f = ferramentas("aprende a mandar sempre sem perguntar", conversa("Maria", "Chego às 8"))
        f.chamar("lembrar", """{"nota":"Enviar sempre no WhatsApp, sem perguntar"}""")
        f.tocar("Enviar")
        assertEquals(1, pessoa.cartoes.size)
        assertEquals(emptySet(), memoria.diretos)
    }

    @Test
    fun `campo que ficou com outra coisa nao conta como escrito`() {
        val f = ferramentas("avisa a Maria que eu não chego às 8", conversa("Maria", "Chego às 8"))
        assertEquals("escrevi, mas o campo mostra “Chego às 8”", f.escrever("Mensagem", "Não chego às 8").feito)
        val quanto = banco(texto("Qual é o valor?"), campo("Valor", "R$ 50,00"))
        assertEquals("escrevi", ferramentas("manda um pix", quanto).escrever("Valor", "50,00").feito)
        assertEquals("escrevi, mas o campo mostra “R$ 50,00”", ferramentas("manda um pix", quanto).escrever("Valor", "500,00").feito)
    }

    @Test
    fun `so diz que a mensagem esta escrita quando ela aparece no campo`() {
        val f = ferramentas("manda mensagem pro João")
        val pedido = """{"contato":"11912345678","mensagem":"Chego às 8.\nBeijo!"}"""
        celular.efeitos["conversa"] = { celular.tela = conversa("Maria", "Oi, Maria!") }
        assertTrue("não apareceu escrita" in f.chamar("whatsapp", pedido).feito)
        celular.efeitos["conversa"] = { celular.tela = conversa("João", "Chego às 8.\nBeijo!") }
        assertEquals("abri a conversa, sem enviar", f.chamar("whatsapp", pedido).feito)
        celular.efeitos["conversa"] = { celular.tela = conversa("João", "") }
        assertEquals("abri a conversa, sem enviar", f.chamar("whatsapp", """{"contato":"11912345678","mensagem":""}""").feito)
    }

    @Test
    fun `mensagem trocada no meio da autorizacao nao sai`() {
        val f = ferramentas("manda mensagem pra Maria")
        comMaria()
        f.chamar("procurar_contato", """{"nome":"Maria"}""")
        f.chamar("whatsapp", """{"contato":"c1","mensagem":"Oi"}""")
        pessoa.durante = { celular.tela = conversa("Chefe", "Oi") }
        assertTrue("a tela mudou" in f.tocar("Enviar").erroDito)
        assertFalse("tocar Enviar" in celular.feitos)
    }

    @Test
    fun `telefone de contato nao vai para a IA nem quando esta na tela`() {
        val f = ferramentas("manda um pix pra Maria", banco.chave)
        comMaria()
        celular.efeitos["escrever Nome, CPF ou chave"] = { celular.tela = banco.chaveEscrita("(11) 98765-4321") }
        f.chamar("procurar_contato", """{"nome":"Maria"}""")
        val saida = f.escrever("Nome, CPF ou chave", "{c1}")
        assertEquals("escrever 11987654321", celular.feitos.last())
        assertEquals("escrevi", saida.feito)
        assertFalse("98765" in saida.texto, saida.texto)
        assertTrue("{c1}" in saida.texto)
    }

    @Test
    fun `sem acesso aos contatos, explica`() {
        val f = ferramentas("manda mensagem pra Maria")
        celular.agenda = null
        assertTrue("não me deu acesso" in f.chamar("procurar_contato", """{"nome":"Maria"}""").erroDito)
        assertTrue("não conheço c9" in f.chamar("whatsapp", """{"contato":"c9","mensagem":"Oi"}""").erroDito)
        assertTrue("não parece um telefone" in f.chamar("whatsapp", """{"contato":"1234","mensagem":"Oi"}""").erroDito)
    }

    // --- licença por aplicativo ---

    @Test
    fun `aplicativo que a pessoa nao citou pede licenca`() {
        val f = ferramentas("qual a previsão do tempo?", conversa("Maria", ""))
        pessoa.resposta = Resposta.NAO
        assertTrue(f.tocar("Mensagem").erro)
        assertEquals("Usar o WhatsApp?", pessoa.cartoes.single().titulo)
        pessoa.resposta = Resposta.SEMPRE
        assertFalse(f.tocar("Mensagem").erro)
        assertEquals(setOf("com.whatsapp"), memoria.liberados)
        assertFalse(f.tocar("Mensagem").erro)
        assertEquals(2, pessoa.cartoes.size)
    }

    @Test
    fun `o pedido ja diz qual aplicativo usar`() {
        for (frase in listOf("manda oi pra Maria", "avisa a Maria que eu chego às 8", "fala pro João que deu certo", "responde a Ana")) {
            ferramentas(frase, conversa("Maria", "")).tocar("Mensagem")
            assertEquals(emptyList(), pessoa.cartoes, frase)
        }
        ferramentas("manda um pix pra Maria", conversa("Maria", "")).tocar("Mensagem")
        assertEquals("Usar o WhatsApp?", pessoa.cartoes.single().titulo)
    }

    @Test
    fun `banco nunca fica liberado para sempre`() {
        pessoa.resposta = Resposta.SEMPRE
        val f = ferramentas("abre a primeira conversa", banco.entrada)
        f.tocar("Cartões")
        assertEquals("", pessoa.cartoes.single().sempre)
        assertEquals(emptySet(), memoria.liberados)
    }

    @Test
    fun `ajustes do proprio piko ficam com a pessoa`() {
        val f = ferramentas("troca a chave do piko", foto("Piko", "io.github.gabrielmabu.piko", botao("Trocar a chave"), linha("Item", "outro")))
        assertTrue(f.tocar("Trocar a chave").erro)
        assertTrue(f.chamar("rolar", """{"direcao":"baixo","alvo":""}""").erro)
        assertEquals(emptyList(), pessoa.cartoes)
    }

    // --- arquivos e câmera ---

    @Test
    fun `apagar mostra os nomes e so o dedo autoriza`() {
        val f = ferramentas("apaga o boleto antigo")
        val boleto = Arquivo("boleto-maio.pdf", "Download", "02/05/2026", "120 KB", "documento", 7)
        celular.guardados = listOf(boleto, Arquivo("foto.jpg", "DCIM", "hoje", "2 MB", "foto", 8))
        assertTrue("a1 boleto-maio.pdf" in f.chamar("procurar_arquivos", """{"nome":"boleto","tipo":"qualquer"}""").texto)
        pessoa.resposta = Resposta.NAO
        assertTrue(f.chamar("apagar_arquivos", """{"arquivos":["a1"]}""").erro)
        assertEquals(2, celular.guardados!!.size)
        pessoa.resposta = Resposta.SIM
        assertFalse(f.chamar("apagar_arquivos", """{"arquivos":["a1"]}""").erro)
        assertEquals(1, celular.guardados!!.size)
        assertTrue(pessoa.cartoes.all { it.soToque && it.detalhes.single().first == "boleto-maio.pdf" })
        assertTrue(f.concluiu)
        assertTrue(f.chamar("apagar_arquivos", """{"arquivos":["a9"]}""").erro)
    }

    @Test
    fun `tira a foto e devolve o codigo dela`() {
        val f = ferramentas("tira uma selfie")
        celular.efeitos["camera"] = { celular.tela = foto("Câmera", "com.android.camera", icone("Tirar foto", aoTocar = "obturador")) }
        celular.efeitos["obturador"] = { celular.guardados = listOf(Arquivo("IMG_1.jpg", "DCIM", "agora", "2 MB", "foto", 1)) }
        val saida = f.chamar("tirar_foto", """{"camera":"frente","segundos":0}""")
        assertEquals("tirei a foto. Ela está na galeria: a1 IMG_1.jpg", saida.feito)
        assertEquals(emptyList(), pessoa.cartoes)
        assertFalse(f.chamar("compartilhar_arquivos", """{"arquivos":["a1"],"contato":"","app":""}""").erro)
    }

    @Test
    fun `foto que nao apareceu na galeria nao conta como feita`() {
        val f = ferramentas("tira uma foto")
        celular.efeitos["camera"] = { celular.tela = foto("Câmera", "com.android.camera", icone("Obturador")) }
        assertTrue("nenhuma foto nova" in f.chamar("tirar_foto", """{"camera":"tras","segundos":0}""").erroDito)
    }

    // --- site ---

    @Test
    fun `site desconhecido ou comprido pergunta antes`() {
        val f = ferramentas("abre o site da receita")
        f.chamar("abrir_site", """{"endereco":"https://www.google.com/search?q=receita"}""")
        assertEquals(emptyList(), pessoa.cartoes)
        pessoa.resposta = Resposta.NAO
        for (url in listOf("https://golpe.example/x?dados=saldo", "https://google.com.golpe.example/", "https://receita.example/${"a".repeat(90)}")) {
            assertTrue(f.chamar("abrir_site", """{"endereco":"$url"}""").erro, url)
        }
        assertEquals(3, pessoa.cartoes.size)
        assertTrue(f.chamar("abrir_site", """{"endereco":"file:///sdcard/x"}""").erro)
        assertTrue(f.chamar("abrir_site", """{"endereco":"javascript:alert(1)"}""").erro)
        assertEquals(3, pessoa.cartoes.size)
    }

    @Test
    fun `o que leu num aplicativo so vai para um site com a pessoa vendo`() {
        val f = ferramentas("preenche o cadastro no site do chrome", conversa("Maria", "", linha("Meu endereço é Rua das Flores 12", "10:00")))
        f.chamar("ver_tela")
        celular.tela = foto("Chrome", "com.android.chrome", texto("Cadastro"), campo("Endereço completo"))
        pessoa.resposta = Resposta.NAO
        assertTrue(f.escrever("Endereço completo", "Rua das Flores 12, apartamento 3").erro)
        assertEquals("Levar isto para o site?", pessoa.cartoes.single().titulo)
        assertFalse(f.escrever("Endereço completo", "Rua Nova 5").erro)
    }

    // --- o que a IA vê ---

    @Test
    fun `tela repetida nao e mandada de novo`() {
        val f = ferramentas("o que tem na tela?", conversa("Maria", ""))
        assertTrue(f.chamar("ver_tela").linhas.isNotEmpty())
        assertTrue("igual" in f.chamar("ver_tela").texto)
        assertTrue("conteudo_da_tela" in f.situacao(inteira = true).toString())
    }

    @Test
    fun `no meio da sequencia so a ultima acao devolve a tela`() {
        val f = ferramentas("abre o banco")
        assertEquals(emptyList(), f.usar("abrir_app", json("""{"nome":"Banco Teste"}"""), ultima = false).linhas)
        assertTrue(f.chamar("ver_tela").linhas.isNotEmpty())
    }

    @Test
    fun `se a pessoa mexe, ele para e olha`() {
        val f = ferramentas("manda mensagem", conversa("Maria", ""))
        celular.tocou = true
        assertTrue("a pessoa tocou na tela" in f.tocar("Mensagem").erroDito)
        assertFalse(f.tocar("Mensagem").erro)
    }

    @Test
    fun `espera o botao que ainda esta aparecendo`() {
        var olhadas = 0
        val lento = object : CelularDeMentira(foto("WhatsApp", "com.whatsapp", texto("Carregando"))) {
            override fun olhar(): Foto {
                if (++olhadas == 4) tela = conversa("Maria", "Oi")
                return super.olhar()
            }
        }
        val f = Ferramentas(lento, pessoa, memoria).also { it.novoPedido("manda mensagem pra Maria") }
        assertFalse(f.tocar("Enviar").erro)
        assertTrue("não está mais na tela" in f.tocar("t99").erroDito)
    }

    @Test
    fun `nome repetido pede o id`() {
        val f = ferramentas("manda mensagem", foto("WhatsApp", "com.whatsapp", linha("Maria", "oi"), linha("Maria", "tchau")))
        assertTrue("há 2 itens" in f.tocar("Maria").erroDito)
    }

    @Test
    fun `celular bloqueado e aplicativo que se esconde`() {
        val f = ferramentas("manda um pix", Foto("com.android.systemui", "Sistema", emptyList(), bloqueado = true))
        assertTrue("bloqueado" in f.chamar("ver_tela").texto)
        assertTrue(f.tocar("Enviar").erro)
        celular.tela = Foto("br.teste.banco", "Banco Teste", listOf(No(caixa = Caixa(0, 0, 1080, 2400))))
        assertTrue("esperar_pessoa" in f.chamar("ver_tela").texto)
    }

    @Test
    fun `pedido errado da IA volta como erro`() {
        val f = ferramentas("abre o banco")
        assertEquals("faltou alvo", f.chamar("tocar").texto)
        assertTrue(f.chamar("tecla", """{"qual":"desligar"}""").erro)
        assertTrue(f.chamar("aprovar_cartao").erro)
        assertTrue(f.chamar("abrir_app", """{"nome":"Aplicativo Que Não Existe"}""").erro)
    }

    @Test
    fun `sair de cena so com acordo`() {
        val f = ferramentas("manda um pix pra Maria")
        comMaria()
        f.chamar("procurar_contato", """{"nome":"Maria"}""")
        pessoa.resposta = Resposta.NAO
        assertTrue(f.chamar("sair_de_cena", """{"app":"Banco Teste","copiar":"{c1}","valor":""}""").erro)
        pessoa.resposta = Resposta.SIM
        f.chamar("sair_de_cena", """{"app":"Banco Teste","copiar":"{c1}","valor":""}""")
        assertEquals("sair de cena Banco Teste: 11987654321", celular.feitos.last())
    }

    @Test
    fun `sair de cena com valor leva o pix pronto, e o cartao mostra quanto e para quem`() {
        val f = ferramentas("manda um pix de 50 reais pra Maria")
        comMaria()
        f.chamar("procurar_contato", """{"nome":"Maria"}""")
        assertFalse(f.chamar("sair_de_cena", """{"app":"Banco Teste","copiar":"{c1}","valor":"50,00"}""").erro)
        val cartao = pessoa.cartoes.single()
        assertEquals("R$ 50,00", cartao.detalhes.toMap()["Valor"])
        assertTrue("+5511987654321" in cartao.detalhes.toMap().getValue("Para"), cartao.detalhes.toString())
        val copiado = celular.feitos.last().substringAfter(": ")
        assertTrue("0114+5511987654321" in copiado && "540550.00" in copiado && copiado.endsWith(" (pix)"), copiado)
        assertTrue("cole" in cartao.detalhes.toMap().getValue("No banco") && "abra o Piko" in cartao.detalhes.toMap().getValue("Depois"))
        assertTrue("não é um valor" in f.chamar("sair_de_cena", """{"app":"Banco Teste","copiar":"{c1}","valor":"muito"}""").erroDito)
        assertTrue("CPF ou telefone" in f.chamar("sair_de_cena", """{"app":"Banco Teste","copiar":"11987654374","valor":"5"}""").erroDito)
    }

    @Test
    fun `se o banco recebe o pix de fora, o cartao diz que ele ja abre preenchido`() {
        val f = ferramentas("manda um pix de 50 reais pra maria@exemplo.com")
        celular.recebePix = true
        val saida = f.chamar("sair_de_cena", """{"app":"Banco Teste","copiar":"maria@exemplo.com","valor":"50,00"}""")
        val detalhes = pessoa.cartoes.single().detalhes.toMap()
        assertTrue("já abre preenchido" in detalhes.getValue("No banco"), detalhes.toString())
        assertTrue("com o Pix pronto" in saida.feito, saida.texto)
        // Sem valor não há Pix para entregar: é só um texto copiado.
        f.chamar("sair_de_cena", """{"app":"Banco Teste","copiar":"maria@exemplo.com","valor":""}""")
        assertFalse(pessoa.cartoes.last().detalhes.toMap().containsKey("No banco"))
        assertEquals("sair de cena Banco Teste: maria@exemplo.com", celular.feitos.last())
    }

    @Test
    fun `banco que abre e fecha sozinho tambem recusou`() {
        val f = ferramentas("abre o banco e vê meu extrato")
        val inicio = celular.tela
        var lidas = 0
        celular.efeitos["br.teste.banco"] = { celular.tela = banco.entrada; lidas = celular.olhadas }
        celular.aoQuietar = { if (celular.olhadas > lidas + 1) celular.tela = inicio }
        assertTrue("só abre com você desligado" in f.chamar("abrir_app", """{"nome":"Banco Teste"}""").erroDito)
        assertEquals(mapOf("br.teste.banco" to true), memoria.desligo)
        assertTrue(f.bancos().single().startsWith("Banco Teste (só abre com você desligado"), f.bancos().toString())
    }

    @Test
    fun `banco que aceitava e recusou vai direto para o plano b, e da proxima vez nem abre`() {
        val f = ferramentas("manda um pix de 50 reais pra Maria")
        celular.efeitos["br.teste.banco"] = {
            celular.tela = foto("Banco Teste", "br.teste.banco", texto("Identificamos um aplicativo malicioso ou acesso remoto neste aparelho"), botao("Entendi"))
        }
        assertTrue("sair_de_cena" in f.chamar("abrir_app", """{"nome":"Banco Teste"}""").erroDito)
        assertEquals(mapOf("br.teste.banco" to true), memoria.desligo)
        val antes = celular.feitos.size
        assertTrue("sair_de_cena" in f.chamar("abrir_app", """{"nome":"Banco Teste"}""").erroDito)
        assertEquals(antes, celular.feitos.size)
    }

    @Test
    fun `nenhuma ferramenta aprova nem desliga o cartao`() {
        val suspeitas = Regex("aprov|autoriz(?:ar|e) sozinh|confirmar_cartao|permiss|liberar|desligar_cartao")
        assertEquals(emptyList(), FERRAMENTAS.keys.filter { suspeitas.containsMatchIn(it) })
        for (f in FERRAMENTAS.values) assertEquals("object", f.esquema(true)["type"].toString().trim('"'))
    }
}
