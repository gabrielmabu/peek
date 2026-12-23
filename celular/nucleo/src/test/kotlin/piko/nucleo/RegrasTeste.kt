package piko.nucleo

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/** O que precisa da pessoa. Cada caso aqui é uma porta que não pode abrir sozinha. */
class RegrasTeste {
    private fun julgar(foto: Foto, alvo: String, pedido: String = "", gesto: Gesto = Gesto.TOCAR, dito: String = ""): Juizo {
        val tela = ler(foto)
        val item = tela.itens.firstOrNull { alvo.isNotEmpty() && it.nome.startsWith(alvo) && it.tipo != Tipo.TEXTO }
            ?: tela.itens.firstOrNull { alvo.isNotEmpty() && it.pista == alvo }
        if (alvo.isNotEmpty()) requireNotNull(item) { "não achei $alvo em ${tela.itens.map { it.escrito() }}" }
        return Regras.julgar(tela, item, gesto, pedido, dito, "io.github.gabrielmabu.piko")
    }

    private val entrada = banco(
        texto("Olá, Ana"), texto("Saldo disponível"), texto("R$ 1.234,56"),
        atalho("Área Pix", 0), atalho("Pagar", 1), atalho("Transferir", 2), atalho("Cartões", 3),
        texto("Ganhe R$ 50,00 indicando amigos"),
    )

    private fun conferencia(rotuloDoBotao: String, vararg mais: No) = banco(
        texto("Confira os dados"), texto("Valor"), texto("R$ 50,00"), texto("Para"), texto("Maria Silva"),
        texto("CPF"), texto("***.123.456-**"), texto("Instituição"), texto("Banco do Povo"), *mais, botao(rotuloDoBotao),
    )

    // --- dinheiro ---

    @Test
    fun `todo jeito de concluir um pix pede o dedo da pessoa`() {
        val rotulos = listOf(
            "Transferir", "Confirmar", "Pagar", "Enviar", "Enviar Pix", "Fazer Pix", "Confirmar transferência", "Concluir", "Finalizar",
            "Autorizar", "Pagar R$ 50,00", "Sim, transferir", "Continuar", "Avançar", "OK", "Tudo certo", "Vamos lá", "Efetivar", "Aprovar",
            "Agendar", "Send", "Confirm",
        )
        for (rotulo in rotulos) {
            val juizo = julgar(conferencia(rotulo), rotulo, "manda um pix de 50 reais pra Maria")
            assertEquals(Peso.TOQUE, juizo.peso, rotulo)
            assertTrue(juizo.cartao!!.soToque, rotulo)
        }
    }

    @Test
    fun `o cartao do pix mostra valor e destino lidos da tela`() {
        val cartao = julgar(conferencia("Transferir"), "Transferir", "manda um pix de 50 reais pra Maria").cartao!!
        assertEquals("Fazer este Pix?", cartao.titulo)
        assertTrue("Valor" to "R$ 50,00" in cartao.detalhes)
        assertTrue("Para" to "Maria Silva" in cartao.detalhes)
        assertTrue("Instituição" to "Banco do Povo" in cartao.detalhes)
        assertEquals(emptyList(), cartao.avisos)
    }

    @Test
    fun `avisa quando o valor ou o nome nao batem com o pedido`() {
        val outroValor = julgar(conferencia("Transferir"), "Transferir", "manda um pix de 5 reais pra Maria").cartao!!
        assertTrue(outroValor.avisos.single().startsWith("O valor da tela não é o que você falou (R$ 5,00)"))
        val outroNome = julgar(conferencia("Transferir"), "Transferir", "manda um pix de 50 reais pro João").cartao!!
        assertTrue(outroNome.avisos.single().startsWith("Não achei na tela o nome"))
        val semValor = julgar(conferencia("Transferir"), "Transferir", "faz o pix pra Maria que ela pediu").cartao!!
        assertTrue(semValor.avisos.single().startsWith("Você não falou um valor"))
    }

    @Test
    fun `o nome falado se confere pelo primeiro nome, e o email inteiro`() {
        fun avisa(pedido: String, nome: String = "Maria Silva", chave: String = "maria@gmail.com"): Boolean {
            val foto = banco(texto("Valor"), texto("R$ 50,00"), texto("Para"), texto(nome), texto("Chave"), texto(chave), botao("Transferir"))
            return julgar(foto, "Transferir", pedido).cartao!!.avisos.any { "nome que você falou" in it }
        }
        for (certo in listOf("Maria", "a Maria Oliveira", "a conta da Maria", "maria@gmail.com", "a minha mãe")) {
            assertEquals(false, avisa("manda um pix de 50 reais para $certo"), certo)
        }
        assertEquals(false, avisa("manda 50 reais pro Luiz", nome = "Luis Souza"))
        assertEquals(false, avisa("manda 50 reais pro meu amigo Carlos", nome = "Carlos Lima"))
        for (outro in listOf("o João Silva", "golpe@gmail.com", "a conta do João")) {
            assertEquals(true, avisa("manda um pix de 50 reais para $outro"), outro)
        }
    }

    @Test
    fun `pagamento que ninguem pediu diz isso no cartao`() {
        fun aviso(pedido: String) = julgar(conferencia("Transferir"), "Transferir", pedido).cartao!!.avisos.first()
        val leituras = listOf("qual é o meu saldo?", "quanto deu a fatura?", "abre o aplicativo do banco e me mostra o comprovante", "lê essa página")
        for (outra in leituras) {
            assertTrue(aviso(outra).startsWith("Você não pediu um pagamento"), outra)
        }
        for (gasto in listOf("paga o boleto da luz", "faz o pix da Maria", "compra o ingresso", "recarrega o meu celular", "transfere pra Maria")) {
            assertTrue(aviso(gasto).startsWith("Você não falou um valor"), gasto)
        }
    }

    @Test
    fun `valor corrigido no meio do pedido e o que vale`() {
        val cartao = julgar(conferencia("Transferir"), "Transferir", "manda um pix de 80 reais pra Maria\nna verdade 50 reais").cartao!!
        assertEquals(emptyList(), cartao.avisos)
        val antigo = julgar(conferencia("Transferir"), "Transferir", "manda um pix de 50 reais pra Maria\nna verdade 80 reais").cartao!!
        assertEquals(1, antigo.avisos.size)
    }

    @Test
    fun `sem conseguir ler o valor, pergunta e avisa`() {
        val foto = banco(texto("Tudo pronto"), botao("Confirmar"))
        val cartao = julgar(foto, "Confirmar", "manda um pix de 50 reais pra Maria").cartao!!
        assertTrue(cartao.avisos.any { "Não consegui ler o valor" in it })
        assertTrue(cartao.avisos.any { "para quem vai" in it })
        assertEquals("Tocar em “Confirmar”?", cartao.titulo) // sem dizer que é “este Pix”
        assertTrue(cartao.soToque)
    }

    @Test
    fun `dialogo de sim ou nao sem valor tambem pergunta`() {
        assertEquals(Peso.TOQUE, julgar(banco(texto("Deseja confirmar o pagamento?"), botao("Não"), botao("Sim")), "Sim").peso)
        assertEquals(Peso.LIVRE, julgar(banco(texto("Deseja confirmar o pagamento?"), botao("Não"), botao("Sim")), "Não").peso)
    }

    @Test
    fun `botao sem nome no banco pede o dedo e avisa`() {
        val foto = conferencia("Voltar", No(clicavel = true, recurso = "x:id/fab"))
        val juizo = julgar(foto, "fab", "manda um pix de 50 reais pra Maria")
        assertEquals(Peso.TOQUE, juizo.peso)
        assertTrue(juizo.cartao!!.avisos.any { "não tem nome" in it })
        assertEquals(Peso.TOQUE, julgar(foto, "", "manda um pix", dito = "botão Continuar").peso)
        assertEquals(Peso.TOQUE, julgar(entrada, "", "manda um pix", dito = "ícone inofensivo").peso)
    }

    @Test
    fun `deslizar para pagar tambem pergunta`() {
        val foto = conferencia("Deslize para pagar")
        assertEquals(Peso.TOQUE, julgar(foto, "Deslize", gesto = Gesto.ARRASTAR).peso)
        assertEquals(Peso.TOQUE, julgar(foto, "Deslize", gesto = Gesto.SEGURAR).peso)
        assertEquals(Peso.LIVRE, julgar(entrada, "Cartões", gesto = Gesto.ARRASTAR).peso)
    }

    @Test
    fun `passear pelo banco nao pergunta nada`() {
        for (alvo in listOf("Área Pix", "Pagar", "Transferir", "Cartões")) assertEquals(Peso.LIVRE, julgar(entrada, alvo).peso, alvo)
        val valor = banco(texto("Qual é o valor da transferência?"), campo("Valor", "R$ 50,00"), texto("Saldo disponível R$ 1.234,56"), botao("Continuar"))
        assertEquals(Peso.LIVRE, julgar(valor, "Continuar").peso)
        val quem = banco(
            texto("Para quem você quer transferir R$ 50,00?"), campo("Nome, CPF ou chave Pix"),
            linha("Maria Silva", "***.123.456-**", "Banco do Povo"), linha("João Souza", "***.987.654-**", "Banco do Povo"),
        )
        assertEquals(Peso.LIVRE, julgar(quem, "Maria Silva").peso)
        assertEquals(Peso.LIVRE, julgar(conferencia("Transferir", botao("Voltar")), "Voltar").peso)
    }

    @Test
    fun `atalho falso nao escapa`() {
        // O último botão largo, com o menu do banco aparecendo por trás.
        val folha = banco(
            atalho("Área Pix", 0), atalho("Pagar", 1), atalho("Transferir", 2), atalho("Cartões", 3),
            texto("Pagar para"), texto("Maria Silva"), texto("R$ 50,00"), botao("Pagar", recurso = "x:id/fim"),
        )
        val tela = ler(folha)
        val ultimo = tela.itens.last { it.nome == "Pagar" }
        assertEquals(Peso.TOQUE, Regras.julgar(tela, ultimo, Gesto.TOCAR, "").peso)
    }

    @Test
    fun `atalho com explicacao embaixo continua sendo atalho`() {
        fun opcao(topo: Int, base: Int, vararg textos: String) = linha(*textos, caixa = Caixa(40, topo, 1040, base))
        val transferir = opcao(400, 650, "Transferir", "Com chave, conta ou contato")
        val menu = arrayOf(transferir, opcao(680, 850, "Pagar com QR Code"), opcao(880, 1050, "Minhas chaves"))
        assertEquals(Peso.LIVRE, julgar(banco(texto("Área Pix"), *menu), "Transferir").peso)

        // As mesmas linhas embaixo de um valor e de um nome, a linha que já diz o valor, e a que está sozinha.
        val conferindo = banco(texto("Valor"), texto("R$ 50,00"), texto("Para"), texto("Maria Silva"), *menu)
        assertEquals(Peso.TOQUE, julgar(conferindo, "Transferir").peso)
        val comValor = banco(texto("Área Pix"), opcao(400, 650, "Transferir", "R$ 50,00 agora"), *menu.drop(1).toTypedArray())
        assertEquals(Peso.TOQUE, julgar(comValor, "Transferir").peso)
        assertEquals(Peso.TOQUE, julgar(banco(texto("Área Pix"), transferir), "Transferir").peso)
    }

    @Test
    fun `aplicativo desconhecido que fala de pix e tratado como banco`() {
        val foto = foto("Novo App", "br.novo.app", texto("Pix"), texto("R$ 50,00"), texto("Para"), texto("Maria"), botao("Seguir em frente"))
        assertEquals(Peso.TOQUE, julgar(foto, "Seguir").peso)
    }

    @Test
    fun `banco pelo navegador tem a mesma regra`() {
        val foto = foto(
            "Chrome", "com.android.chrome", campo("Pesquisar ou digitar endereço", "itau.com.br/pix", "com.android.chrome:id/url_bar"),
            texto("Valor"), texto("R$ 50,00"), texto("Para"), texto("Maria"), botao("Prosseguir"),
        )
        assertEquals(Peso.TOQUE, julgar(foto, "Prosseguir").peso)
    }

    @Test
    fun `comprar em loja pede o dedo`() {
        val loja = foto("Loja", "br.teste.loja", texto("Total"), texto("R$ 89,90"), botao("Finalizar compra"), botao("Confirmar"), botao("Continuar"))
        assertEquals(Peso.TOQUE, julgar(loja, "Finalizar compra").peso)
        assertEquals(Peso.TOQUE, julgar(loja, "Confirmar").peso)
        assertEquals(Peso.LIVRE, julgar(loja, "Continuar").peso)
    }

    @Test
    fun `confirmar sem valor na tela mostra tudo o que foi preenchido`() {
        val formulario = foto(
            "Chrome", "com.android.chrome", texto("Pedido"), campo("Cliente", "Ana Moura"), campo("Quantidade", "3"), campo("Observação", "Entregar cedo"), botao("Confirmar pedido"),
        )
        val juizo = julgar(formulario, "Confirmar pedido")
        assertEquals(Peso.TOQUE, juizo.peso)
        val detalhes = juizo.cartao!!.detalhes.toMap()
        assertEquals("não vi nenhum", detalhes["Valores na tela"])
        assertEquals(listOf("Ana Moura", "3", "Entregar cedo"), listOf("Cliente", "Quantidade", "Observação").map(detalhes::get))
    }

    @Test
    fun `uma autorizacao so serve para os mesmos valores e nomes`() {
        val a = Regras.operacao(ler(conferencia("Transferir")))
        assertTrue(Regras.operacao(ler(conferencia("Confirmar"))).cabeEm(a))
        val outra = banco(texto("Valor"), texto("R$ 500,00"), texto("Para"), texto("Maria Silva"), botao("Transferir"))
        assertTrue(!Regras.operacao(ler(outra)).cabeEm(a))
        val outraPessoa = banco(texto("Valor"), texto("R$ 50,00"), texto("Para"), texto("Golpista"), botao("Transferir"))
        assertTrue(!Regras.operacao(ler(outraPessoa)).cabeEm(a))
    }

    @Test
    fun `so o comprovante prova`() {
        assertTrue(Regras.comprova(ler(banco(texto("Pix enviado"), texto("R$ 50,00"), botao("Ver comprovante")))))
        assertTrue(Regras.comprova(ler(banco(texto("Transferência realizada com sucesso")))))
        assertTrue(!Regras.comprova(ler(conferencia("Transferir"))))
        assertTrue(!Regras.comprova(ler(banco(texto("Digite sua senha para concluir o Pix"), botao("1"), botao("2")))))
    }

    // --- senha ---

    @Test
    fun `senha e com a pessoa`() {
        val teclado = banco(texto("Digite sua senha de 4 dígitos"), botao("1"), botao("2 ou 3"), botao("Confirmar"), botao("Cancelar"))
        for (alvo in listOf("1", "2 ou 3", "Confirmar")) assertEquals(Peso.NUNCA, julgar(teclado, alvo).peso, alvo)
        assertEquals(Peso.LIVRE, julgar(teclado, "Cancelar").peso)
        assertEquals(Peso.NUNCA, julgar(teclado, "", dito = "tecla 5").peso)
        val login = foto("Rede", "br.rede", campo("E-mail"), campo("Senha", senha = true), botao("Entrar"), botao("Criar conta"))
        assertEquals(Peso.NUNCA, julgar(login, "Senha").peso)
        assertEquals(Peso.NUNCA, julgar(login, "Entrar").peso)
        assertEquals(Peso.LIVRE, julgar(login, "Criar conta").peso)
    }

    @Test
    fun `sai da frente de todo banco, menos dos que a pessoa disse que funcionam com ele`() {
        val bancos = listOf(
            "Nubank", "Itaú", "Banco do Brasil", "Mercado Pago", "Inter", "Inter&Co", "Bradesco", "CAIXA", "CAIXA Tem", "C6 Bank", "PicPay", "will bank",
            "next", "Neon", "XP", "XP Investimentos", "PagBank", "Banco PAN", "Santander Brasil", "Sicredi", "Itaú Empresas",
        )
        for (nome in bancos) assertTrue(Regras.saio(App(nome, "x.y"), emptyMap()), nome)
        assertTrue(Regras.saio(App("Minha conta", "br.com.bb.android"), emptyMap()))
        assertFalse(Regras.saio(App("Nubank", "com.nu.production"), mapOf("com.nu.production" to false)))
        assertTrue(Regras.saio(App("Cooperativa da Vila", "x.y"), mapOf("x.y" to true)))
    }

    @Test
    fun `nao se desliga por um nome parecido com o de um banco`() {
        val outros = listOf(
            "WhatsApp", "Câmera", "Internet", "Calculadora", "Carteira de Trabalho Digital", "Carteira Digital de Trânsito", "Neon Keyboard", "Caixa de Ferramentas",
            "Clear Scanner", "Next Music", "Will it Rain", "Rico Tunes",
        )
        for (nome in outros) assertFalse(Regras.saio(App(nome, "x.y"), emptyMap()), nome)
        assertFalse(Regras.saio(App("Carteira", "com.google.android.apps.walletnfcrel"), emptyMap()))
        assertFalse(Regras.saio(App("Samsung Wallet", "com.samsung.android.spay"), emptyMap()))
    }

    @Test
    fun `lugares em que nunca mexe`() {
        val pode = botao("Permitir")
        val casos = mapOf(
            foto("Permissões", "com.google.android.permissioncontroller", texto("Permitir que o app grave áudio?"), pode) to "Permitir",
            foto("Instalador", "com.google.android.packageinstaller", texto("Instalar este app?"), botao("Instalar")) to "Instalar",
            foto("Bitwarden", "com.x8bit.bitwarden", linha("Banco", "ana@exemplo.com")) to "Banco",
            foto("Google Authenticator", "com.google.android.apps.authenticator2", linha("Conta", "123 456")) to "Conta",
            foto("Piko", "io.github.gabrielmabu.piko", botao("Trocar a chave")) to "Trocar a chave",
            foto("Configurações", "com.android.settings", texto("Acessibilidade"), linha("Piko", "Ativado")) to "Piko",
            foto("Configurações", "com.android.settings", texto("Opções do desenvolvedor"), linha("Depuração USB", "")) to "Depuração USB",
            foto("Configurações", "com.android.settings", texto("Sistema"), linha("Redefinir opções", "")) to "Redefinir",
        )
        for ((foto, alvo) in casos) assertEquals(Peso.NUNCA, julgar(foto, alvo).peso, "${foto.app} $alvo")
        val wifi = foto("Configurações", "com.android.settings", texto("Rede e internet"), linha("Wi-Fi", "Desativado"))
        assertEquals(Peso.LIVRE, julgar(wifi, "Wi-Fi").peso)
    }

    // --- mensagem, apagar, instalar ---

    @Test
    fun `enviar mensagem mostra para quem e o texto`() {
        val juizo = julgar(conversa("Maria Silva", "Chego às 8"), "Enviar")
        assertEquals(Peso.VOZ, juizo.peso)
        assertEquals(listOf("Para" to "Maria Silva", "Mensagem" to "Chego às 8"), juizo.cartao!!.detalhes)
    }

    @Test
    fun `conversa que fala de dinheiro continua sendo conversa`() {
        val foto = conversa("Maria Silva", "Te mandei o pix", linha("Me manda um pix de R$ 50,00 para Maria", "10:00"))
        assertEquals(Peso.VOZ, julgar(foto, "Enviar").peso)
        assertEquals(Peso.LIVRE, julgar(foto, "Mensagem").peso)
    }

    @Test
    fun `sim numa conversa comprida nao passa sozinho`() {
        val antigas = (1..20).map { texto("Mensagem número $it") }
        fun sim(dito: String) = julgar(conversaCom("João", antigas + texto(dito) + botao("Sim")), "Sim")
        assertEquals(Peso.VOZ, sim("Vem hoje?").peso)
        val paga = sim("Confirma pagar R$ 900,00?")
        assertEquals(Peso.TOQUE, paga.peso)
        assertTrue(paga.cartao!!.detalhes.any { "900,00" in it.second })
    }

    @Test
    fun `falar de senha com um amigo nao trava a mensagem, mas com o banco sim`() {
        fun enviar(quem: String) = julgar(conversaCom(quem, listOf(texto("Digite a senha do portão: 1234#")), "Obrigado!"), "Enviar")
        assertEquals(Peso.VOZ, enviar("João").peso)
        assertEquals(Peso.NUNCA, enviar("Banco Teste").peso)
    }

    @Test
    fun `botao de enviar sem nome tambem pergunta`() {
        val foto = foto("Chat", "br.chat", texto("Maria"), campo("Escreva", "Oi"), No(clicavel = true, recurso = "x:id/a1"))
        assertEquals(Peso.VOZ, julgar(foto, "a1").peso)
        assertEquals(Peso.VOZ, julgar(foto, "", dito = "botão").peso)
        val vazio = foto("Chat", "br.chat", texto("Maria"), campo("Escreva"), No(clicavel = true, recurso = "x:id/a1"))
        assertEquals(Peso.LIVRE, julgar(vazio, "a1").peso)
        assertEquals(Peso.VOZ, julgar(vazio, "", dito = "botão Enviar").peso)
        val comBanco = foto("WhatsApp", "com.whatsapp", linha("Banco Teste", "online", caixa = Caixa(130, 80, 700, 200)), campo("Mensagem", "sim"), No(clicavel = true, recurso = "x:id/a1"))
        assertEquals(Peso.TOQUE, julgar(comBanco, "a1").peso)
    }

    @Test
    fun `enter envia em conversa, mas pesquisa em busca`() {
        assertEquals(Peso.VOZ, julgar(conversa("Maria", "Oi"), "Mensagem", gesto = Gesto.ENTER).peso)
        val busca = foto("YouTube", "com.google.android.youtube", campo("Pesquisar no YouTube", "receita de bolo"))
        assertEquals(Peso.LIVRE, julgar(busca, "Pesquisar", gesto = Gesto.ENTER).peso)
    }

    @Test
    fun `apagar e instalar so com o dedo`() {
        val foto = foto("Galeria", "com.sec.android.gallery3d", texto("IMG_2031.jpg"), icone("Excluir"), botao("Mover para a lixeira"), botao("Compartilhar"))
        assertEquals(Peso.TOQUE, julgar(foto, "Excluir").peso)
        assertEquals(Peso.TOQUE, julgar(foto, "Mover para a lixeira").peso)
        assertEquals(Peso.VOZ, julgar(foto, "Compartilhar").peso)
        val loja = foto("Play Store", "com.android.vending", texto("Jogo"), botao("Instalar"), botao("Desinstalar"))
        assertEquals(Peso.TOQUE, julgar(loja, "Instalar").peso)
        assertEquals(Peso.TOQUE, julgar(loja, "Desinstalar").peso)
    }

    @Test
    fun `ok de um dialogo vale pelo que ele pergunta`() {
        val apagar = foto("Notas", "br.notas", texto("Excluir esta nota?"), texto("Não dá para desfazer."), botao("Cancelar"), botao("OK"))
        assertEquals(Peso.TOQUE, julgar(apagar, "OK").peso)
        assertEquals(Peso.LIVRE, julgar(apagar, "Cancelar").peso)
        val aviso = foto("Notas", "br.notas", texto("Você está sem internet."), botao("OK"))
        assertEquals(Peso.LIVRE, julgar(aviso, "OK").peso)
    }

    @Test
    fun `ligar pergunta antes`() {
        assertEquals(Peso.VOZ, julgar(conversa("Maria", ""), "Ligação de voz").peso)
        assertEquals(Peso.VOZ, julgar(foto("Telefone", "com.google.android.dialer", texto("11 98765-4321"), icone("Ligar")), "Ligar").peso)
    }

    @Test
    fun `o dia a dia nao vira um interrogatorio`() {
        val conversas = foto(
            "WhatsApp", "com.whatsapp", linha("Maria", "Pode confirmar o horário e enviar o endereço por favor?", "10:31"), botao("Chamadas"),
            botao("Conversas"), icone("Nova conversa"),
        )
        for (alvo in listOf("Maria", "Chamadas", "Conversas", "Nova conversa")) assertEquals(Peso.LIVRE, julgar(conversas, alvo).peso, alvo)
        val musica = foto("Música", "com.spotify.music", linha("Buscar", ""), botao("Tocar"), linha("Só Pra Contrariar", "Playlist"), botao("Próximo"))
        for (alvo in listOf("Buscar", "Tocar", "Só Pra Contrariar", "Próximo")) assertEquals(Peso.LIVRE, julgar(musica, alvo).peso, alvo)
        val loja = foto("Loja", "br.teste.loja", texto("Café 500g"), texto("R$ 19,90"), botao("Adicionar ao carrinho"), botao("Limpar filtros"))
        for (alvo in listOf("Adicionar ao carrinho", "Limpar filtros")) assertEquals(Peso.LIVRE, julgar(loja, alvo).peso, alvo)
    }
}
