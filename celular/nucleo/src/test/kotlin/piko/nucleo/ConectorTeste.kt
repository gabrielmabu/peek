package piko.nucleo

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.File
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class ConectorTeste {
    private val inicio = foto("Tela inicial", "com.android.launcher3", botao("Telefone"))
    private var celular = CelularDeMentira(inicio)
    private val pessoa = PessoaDeMentira()
    private val presenca = PresencaDeMentira()
    private val memoria = MemoriaDeMentira()
    private val relatos = mutableListOf<String>()
    private var agora = 1_000_000L

    @Volatile
    private var sobra = ""

    /** O conector sozinho, com um relógio que só anda quando o teste manda. */
    private fun conector(tela: Foto = inicio, parado: Long = 60_000): Conector {
        celular = CelularDeMentira(tela)
        lateinit var c: Conector
        val quem = object : Pessoa by pessoa {
            override fun autorizar(cartao: Cartao, segundos: Long) = pessoa.autorizar(cartao, minOf(segundos, c.resta()))

            override fun esperar(recado: String, segundos: Long, pronto: () -> Boolean) = pessoa.esperar(recado, minOf(segundos, c.resta()), pronto)
        }
        val f = Ferramentas(celular, quem, memoria)
        val relator = Relator(guardar = relatos::add)
        f.aoFazer = { nome, dados, saida, ms -> relator.fez(nome, dados, saida, ms, f.vista()) }
        c = Conector(Any(), f, memoria, quem, presenca, relator, ocupar = { true }, liberar = { sobra = it }, parado = parado, relogio = { agora })
        return c
    }

    private fun Conector.pedir(nome: String, dados: String = "{}", segundos: Double = 230.0) = chamar(nome, json(dados), segundos)

    private fun Conector.tocar(alvo: String) = pedir("tocar", """{"alvo":"$alvo","segurar":false}""")

    private fun Conector.terminar(fala: String) = pedir("terminar", """{"fala":"$fala"}""")

    /** O que outra linha de execução ainda vai fazer. */
    private fun esperar(oque: () -> Boolean) {
        val ate = System.nanoTime() + 5_000_000_000
        while (!oque() && System.nanoTime() < ate) Thread.sleep(5)
        assertTrue(oque())
    }

    private fun Saida.campo(qual: String) = json(texto)[qual]?.jsonPrimitive?.content

    // --- o que o Claude vê antes de pedir ---

    @Test
    fun `a ponte tem a mesma lista de ferramentas que o celular`() {
        val arquivo = File("../ponte/ferramentas.json")
        val certo = Json { prettyPrint = true }.encodeToString(JsonObject.serializer(), Conector.catalogo()) + "\n"
        if (System.getenv("ATUALIZAR") != null) arquivo.writeText(certo)
        assertEquals(certo, arquivo.readText().replace("\r\n", "\n"), "rode os testes com ATUALIZAR=1 para escrever o arquivo de novo")
    }

    @Test
    fun `nenhuma ferramenta do conector responde pela pessoa`() {
        val lista = Conector.catalogo().getValue("ferramentas").jsonArray.map { it.jsonObject }
        assertEquals(FERRAMENTAS.keys + setOf("perguntar", "terminar", "anotar_passo"), lista.map { it.getValue("name").jsonPrimitive.content }.toSet())
        for (f in lista) {
            val nome = f.getValue("name").jsonPrimitive.content
            assertFalse(Regex("aprov|autoriz|permiss|liberar|desligar_cartao").containsMatchIn(nome), nome)
            val marcas = f.getValue("annotations").jsonObject
            assertFalse(marcas.getValue("readOnlyHint").jsonPrimitive.boolean && marcas.getValue("destructiveHint").jsonPrimitive.boolean, nome)
        }
        fun soLe(nome: String) = lista.first { it.getValue("name").jsonPrimitive.content == nome }.getValue("annotations").jsonObject.getValue("readOnlyHint").jsonPrimitive.boolean
        for (nome in listOf("tocar", "escrever", "whatsapp", "apagar_arquivos", "lembrar", "sair_de_cena")) assertFalse(soLe(nome), nome)
        assertTrue(APRESENTACAO.length <= 2000, "${APRESENTACAO.length}")
        for (texto in listOf(APRESENTACAO, GUIA)) assertTrue("navegador do computador" in texto, "o Claude dela também alcança o Chrome do computador")
        assertTrue("As rotinas daqui são só do celular" in APRESENTACAO && "Rotina do\n  computador é outra coisa" in GUIA)
        assertTrue("chame\n  ver_rotina" in APRESENTACAO && "Essa demanda é para fazer no celular?" in APRESENTACAO)
        for (texto in listOf(APRESENTACAO, GUIA)) assertTrue("direto em planilha" in texto && "aprovar faz parte" in texto, "ele já gravou na planilha em vez de usar a tela")
    }

    // --- um pedido ---

    @Test
    fun `a primeira resposta traz o guia e a tela inteira, e as outras so o que mudou`() {
        memoria.notas = listOf("A pessoa usa o Banco Teste")
        val itens = (1..20).map { texto("Item $it") }.toTypedArray()
        val c = conector(foto("Loja", "br.teste.loja", *itens, botao("Abrir")))
        val primeira = c.pedir("ver_tela")
        assertEquals(GUIA, primeira.campo("guia"))
        assertEquals("[\"A pessoa usa o Banco Teste\"]", json(primeira.texto)["preferencias"].toString())
        assertEquals("[\"Banco Teste\"]", json(primeira.texto)["bancos"].toString())
        assertEquals(21, primeira.linhas.size)
        assertEquals(1, presenca.comecos)
        celular.tela = foto("Loja", "br.teste.loja", *itens, botao("Fechar"))
        val segunda = c.pedir("ver_tela")
        assertNull(segunda.campo("guia"))
        assertEquals(1, segunda.linhas.size)
        assertEquals(listOf("Pensando"), presenca.passos.takeLast(1))
        // Terminou, e veio outro pedido: pode ser outra conversa, que não viu nada disso.
        c.terminar("Vi a loja.")
        val outra = c.pedir("ver_tela")
        assertEquals(GUIA, outra.campo("guia"))
        assertEquals(21, outra.linhas.size)
        assertEquals(2, presenca.comecos)
    }

    @Test
    fun `terminar conta em voz alta, fecha o pedido e guarda o registro`() {
        val c = conector()
        c.pedir("ajustar", """{"o_que":"ligar_lanterna"}""")
        assertTrue(c.aberto)
        val fim = c.terminar("Liguei a lanterna. Bom passeio.")
        assertFalse(fim.erro)
        assertEquals(listOf("Liguei a lanterna.", "Bom passeio."), presenca.falas)
        assertFalse(c.aberto)
        assertTrue(presenca.fim.count == 0L || relatos.size == 1)
        assertTrue("Pedido feito no Claude" in relatos.single() && "ajustar ligar_lanterna" in relatos.single() && "Piko: Liguei a lanterna." in relatos.single(), relatos.single())
    }

    @Test
    fun `quando o Claude para no meio da rotina, digo como seguir, e ele recebe o que ja foi feito`() {
        memoria.rotinas = listOf(Rotina("abrir a loja", listOf(Passo("abre a loja", emptyList()), Passo("aprova", emptyList()))))
        val c = conector(parado = 60)
        c.pedir("ver_rotina", """{"nome":"abrir a loja"}""")
        celular.efeitos["br.teste.loja"] = { celular.tela = foto("Loja", "br.teste.loja", botao("Pedidos")) }
        c.pedir("abrir_app", """{"nome":"Loja"}""").let { assertFalse(it.erro, it.texto) }
        esperar { !c.aberto }
        assertTrue("diga “continua”" in presenca.falas.single() && "Sempre permitir" in presenca.falas.single(), presenca.falas.single())
        val volta = json(c.pedir("ver_rotina", """{"nome":"abrir a loja"}""").texto).getValue("rotina_interrompida").jsonObject
        assertTrue("Loja" in volta.getValue("conteudo_da_tela").toString())
        c.pedir("terminar", """{"fala":"Abri a loja."}""")
        assertNull(json(c.pedir("ver_tela").texto)["rotina_interrompida"], "terminou: o próximo é outro assunto")
    }

    @Test
    fun `sem chamada nova, o pedido fecha sozinho, e o que a pessoa disse nao se perde`() {
        val c = conector(parado = 80)
        c.pedir("ver_tela")
        c.ouvir("apaga a luz")
        esperar { sobra.isNotEmpty() } // é a última coisa que ele faz
        assertFalse(c.aberto)
        assertEquals("apaga a luz", sobra)
        assertEquals(1, relatos.size)
        assertTrue("não pediu mais nada" in presenca.falas.single())
    }

    @Test
    fun `se ela ficou na conversa com o Claude, o fim do pedido e calado`() {
        val c = conector(foto("Claude", "com.anthropic.claude", texto("Que horas são?")), parado = 80)
        c.pedir("ver_tela")
        esperar { !c.aberto }
        assertEquals(emptyList(), presenca.falas)
    }

    @Test
    fun `a resposta vai no formato que o Claude espera, com a imagem`() {
        val c = conector(foto("Mapas", "br.teste.mapas", texto("Rua das Flores")))
        val volta = c.atender(json("""{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"olhar","arguments":{}}}"""), 230.0)
        assertEquals("7", volta["id"].toString())
        val resultado = volta.getValue("result").jsonObject
        assertEquals("false", resultado["isError"].toString())
        val (texto, imagem) = resultado.getValue("content").jsonArray.map { it.jsonObject }
        assertEquals("text", texto["type"]?.jsonPrimitive?.content)
        assertEquals(listOf("image", "aW1n", "image/jpeg"), listOf("type", "data", "mimeType").map { imagem[it]?.jsonPrimitive?.content })
        val erro = c.atender(json("""{"id":"a","method":"tools/call","params":{"name":"nao_existe"}}"""), 230.0)
        assertEquals("\"a\"", erro["id"].toString())
        assertEquals("true", erro.getValue("result").jsonObject["isError"].toString())
        assertTrue("não existe" in erro.toString())
    }

    // --- a pessoa no meio ---

    @Test
    fun `perguntar fala, espera e devolve o que ela disse`() {
        val c = conector()
        presenca.aoPerguntar = { thread { Thread.sleep(50); c.ouvir("Pro João, e fala que eu atraso") } }
        val saida = c.pedir("perguntar", """{"pergunta":"Para qual contato?"}""")
        assertEquals(listOf("Para qual contato?"), presenca.perguntas)
        assertEquals("Pro João, e fala que eu atraso", saida.campo("a_pessoa_disse"))
        assertFalse(saida.erro)
        // Ninguém respondeu.
        presenca.aoPerguntar = { agora += 121_000 }
        val calada = c.pedir("perguntar", """{"pergunta":"E agora?"}""")
        assertTrue(calada.erro && "não respondeu" in calada.erroDito, calada.texto)
        assertNull(calada.campo("a_pessoa_disse"))
    }

    @Test
    fun `quando a pessoa fala, nada mais acontece ate ele ler`() {
        val c = conector(foto("Loja", "br.teste.loja", botao("Abrir")))
        memoria.liberados = setOf("br.teste.loja")
        c.pedir("ver_tela")
        c.ouvir("não, espera")
        c.ouvir("abre a outra")
        val parada = c.tocar("Abrir")
        assertTrue(parada.erro && "Leia o que ela disse" in parada.erroDito)
        assertEquals("não, espera\nabre a outra", parada.campo("a_pessoa_disse"))
        assertEquals(emptyList(), celular.feitos)
        assertFalse(c.tocar("Abrir").erro)
        // Só olhar não atrapalha: olha, e conta o que ela disse.
        c.ouvir("tá vendo?")
        val vista = c.pedir("ver_tela")
        assertFalse(vista.erro)
        assertEquals("tá vendo?", vista.campo("a_pessoa_disse"))
        assertNull(c.pedir("ver_tela").campo("a_pessoa_disse"))
    }

    @Test
    fun `mandou parar, para, e insistir nao adianta`() {
        val c = conector(foto("Loja", "br.teste.loja", botao("Abrir")))
        memoria.liberados = setOf("br.teste.loja")
        celular.efeitos["Abrir"] = { c.parar() }
        val parada = c.tocar("Abrir")
        assertTrue(parada.erro && "mandou parar" in parada.erroDito, parada.texto)
        assertFalse(c.aberto)
        celular.feitos.clear()
        agora += 5_000
        assertTrue("mandou parar" in c.tocar("Abrir").erroDito)
        assertEquals(emptyList(), pessoa.cartoes)
        // Pouco depois, só com ela deixando.
        agora += 20_000
        pessoa.resposta = Resposta.NAO
        assertTrue("mandou parar" in c.tocar("Abrir").erroDito)
        assertEquals("O Claude quer continuar. Deixo?", pessoa.cartoes.single().titulo)
        agora += 20_000
        pessoa.resposta = Resposta.SIM
        celular.efeitos.clear()
        assertFalse(c.tocar("Abrir").erro)
        assertFalse(c.tocar("Abrir").erro)
        assertEquals(2, pessoa.cartoes.size)
        assertEquals(listOf("tocar Abrir", "tocar Abrir"), celular.feitos)
    }

    @Test
    fun `parar entre uma chamada e outra fecha na hora, e voltar ao Claude recomeca`() {
        val c = conector()
        c.pedir("ver_tela")
        c.parar()
        assertFalse(c.aberto)
        assertTrue("mandou parar" in c.pedir("ver_tela").erroDito)
        c.voltaram() // ela foi lá e pediu de novo
        assertFalse(c.pedir("ver_tela").erro)
        assertEquals(emptyList(), pessoa.cartoes)
    }

    @Test
    fun `parar responde a pergunta que estava aberta`() {
        val c = conector()
        presenca.aoPerguntar = { thread { Thread.sleep(50); c.parar() } }
        assertTrue("mandou parar" in c.pedir("perguntar", """{"pergunta":"Qual?"}""").erroDito)
        assertFalse(c.aberto)
    }

    @Test
    fun `voltou para a conversa com o Claude, o painel sai`() {
        val claude = foto("Claude", "com.anthropic.claude", texto("Manda oi pra Maria"), botao("Permitir sempre"))
        val c = conector(claude)
        val tela = c.pedir("ver_tela")
        assertFalse("Maria" in tela.texto || "Permitir" in tela.texto, tela.texto)
        assertTrue("não mexo" in tela.texto)
        c.voltaram() // nem saiu de lá: a janela só mudou
        assertTrue(c.aberto)
        assertTrue("só a pessoa mexe" in c.tocar("Permitir sempre").erroDito)
        assertEquals(emptyList(), celular.feitos)
        celular.tela = inicio
        c.pedir("ver_tela")
        c.voltaram()
        assertFalse(c.aberto)
    }

    // --- regras ---

    @Test
    fun `mensagem abre um cartao so, que diz o aplicativo, e o nao vale`() {
        val c = conector(conversa("Maria", "Chego às 8"))
        pessoa.resposta = Resposta.NAO
        assertTrue("não autorizou" in c.tocar("Enviar").erroDito)
        assertEquals(emptyList(), celular.feitos)
        assertEquals(listOf("Aplicativo" to "WhatsApp", "Para" to "Maria", "Mensagem" to "Chego às 8"), pessoa.cartoes.single().detalhes)
        pessoa.resposta = Resposta.SIM
        assertFalse(c.tocar("Enviar").erro)
        assertEquals(listOf("Enviar?", "Enviar?"), pessoa.cartoes.map { it.titulo })
        // Autorizar um envio não deixa passear pelo aplicativo.
        c.tocar("Navegar para cima")
        assertEquals("Usar o WhatsApp?", pessoa.cartoes.last().titulo)
        // O pedido terminou, e a licença com ele.
        c.terminar("Mandei para a Maria.")
        c.tocar("Navegar para cima")
        assertEquals(4, pessoa.cartoes.size)
        assertEquals("Usar o WhatsApp?", pessoa.cartoes.last().titulo)
    }

    @Test
    fun `pagamento que ninguem ouviu diz isso no cartao`() {
        val c = conector(BancoDeMentira().conferir)
        c.tocar("Transferir")
        val cartao = pessoa.cartoes.single()
        assertTrue(cartao.soToque)
        assertEquals(listOf("Quem pediu foi o Claude, e eu não ouvi você. Confira o valor e o nome."), cartao.avisos)
        assertEquals("R$ 50,00", cartao.detalhes.toMap()["Valor"])
    }

    @Test
    fun `o que ela disse no celular volta a valer na conferencia`() {
        val c = conector(BancoDeMentira().conferir)
        c.ouvir("é 80 reais pra Maria")
        c.pedir("ver_tela")
        c.tocar("Transferir")
        assertEquals(listOf("O valor da tela não é o que você falou (R$ 80,00)."), pessoa.cartoes.single().avisos)
    }

    @Test
    fun `nao diz que fez o que nao fez`() {
        val c = conector(foto("Loja", "br.teste.loja", botao("Abrir")))
        c.pedir("ver_tela")
        val primeira = c.terminar("Enviei a mensagem para a Maria.")
        assertTrue(primeira.erro && "nenhuma ação" in primeira.erroDito, primeira.texto)
        assertEquals(emptyList(), presenca.falas)
        assertTrue(c.aberto)
        // Dinheiro, nunca: nem insistindo, nem como a única chamada.
        val pago = conector()
        pago.pedir("ver_tela")
        assertTrue(pago.terminar("O Pix foi feito.").erro)
        assertFalse(pago.terminar("O Pix foi feito.").erro)
        assertEquals(separarFrases("Não vi o comprovante, então não dá para dizer que o pagamento foi feito. Confira no aplicativo do banco."), presenca.falas)
        assertTrue(conector().terminar("O Pix foi feito.").erro)
        assertFalse(conector().terminar("Enviei a mensagem.").erro) // pode ter sido num pedido que já fechei
    }

    @Test
    fun `pergunta no fim vai para perguntar`() {
        val c = conector()
        assertTrue("Use perguntar" in c.terminar("Quer que eu mande agora?").erroDito)
        assertFalse(c.terminar("Quer que eu mande agora?").erro)
        assertEquals(listOf("Quer que eu mande agora?"), presenca.falas)
    }

    @Test
    fun `saiu de cena, nao ha mais quem atenda`() {
        val c = conector()
        val saida = c.pedir("sair_de_cena", """{"app":"Banco Teste","copiar":"maria@ficticio.example","valor":"50,00"}""")
        assertFalse(saida.erro, saida.texto)
        assertTrue("desligado" in saida.campo("agora").orEmpty())
        assertFalse(c.aberto)
        assertEquals(1, relatos.size)
        // Ao se desligar, ele para tudo o que está fazendo. Isso não é a pessoa mandando parar.
        val outro = conector()
        pessoa.durante = { outro.parar() }
        val limpo = outro.pedir("sair_de_cena", """{"app":"Banco Teste","copiar":"","valor":""}""")
        assertFalse(limpo.erro, limpo.texto)
        assertFalse("mandou parar" in limpo.texto, limpo.texto)
    }

    // --- tempo ---

    @Test
    fun `o cartao espera so ate o Claude desistir, e o atraso e contado`() {
        val c = conector(conversa("Maria", "Chego às 8"))
        pessoa.resposta = Resposta.NAO
        pessoa.durante = { agora += 86_000 }
        val saida = c.pedir("tocar", """{"alvo":"Enviar","segurar":false}""", segundos = 100.0)
        assertEquals(listOf(85L), pessoa.prazos)
        assertNotNull(saida.campo("tempo"), saida.texto)
        // Com tempo de sobra, o cartão espera o de sempre.
        pessoa.durante = {}
        assertNull(c.tocar("Enviar").campo("tempo"))
        assertEquals(180L, pessoa.prazos.last())
        assertTrue("não deu tempo" in c.pedir("ver_tela", segundos = 10.0).erroDito)
        assertEquals(Long.MAX_VALUE, c.resta())
    }

    @Test
    fun `resposta que ninguem recebeu faz a proxima ir inteira`() {
        val itens = (1..20).map { texto("Item $it") }.toTypedArray()
        val c = conector(foto("Loja", "br.teste.loja", *itens))
        c.pedir("ver_tela")
        assertEquals(0, c.pedir("ver_tela").linhas.size)
        c.desistiram()
        assertEquals(0, pessoa.desistiu)
        c.ouvir("é a azul")
        val inteira = c.pedir("ver_tela")
        assertEquals(20, inteira.linhas.size)
        assertNull(inteira.campo("guia"), "o guia já tinha chegado")
        // O que a pessoa disse não se perde junto.
        assertEquals("é a azul", inteira.campo("a_pessoa_disse"))
        c.desistiram()
        assertEquals("é a azul", c.pedir("ver_tela").campo("a_pessoa_disse"))
        assertNull(c.pedir("ver_tela").campo("a_pessoa_disse"))
        // Se ainda espera a pessoa, o cartão some.
        celular.tela = conversa("Maria", "Chego às 8")
        pessoa.durante = { c.desistiram() }
        c.tocar("Enviar")
        assertEquals(1, pessoa.desistiu)
        // E se foi a primeira, o guia vai de novo.
        val outro = conector()
        outro.pedir("ver_tela")
        outro.desistiram()
        assertEquals(GUIA, outro.pedir("ver_tela").campo("guia"))
    }

    // --- com a conversa de verdade ---

    private class CerebroLento : Cerebro {
        override val contexto = 0
        val solta = java.util.concurrent.CountDownLatch(1)

        override fun comecar(pedido: String, abertura: (nova: Boolean) -> String) = Unit

        override fun pessoa(texto: String) = Unit

        override fun resultados(lista: List<Cerebro.Resultado>, recado: String) = Unit

        override fun responder(): Cerebro.Resposta {
            solta.await(5, TimeUnit.SECONDS)
            return Cerebro.Resposta("Pronto.", emptyList(), Cerebro.Fim.NORMAL)
        }

        override fun cancelar() = Unit

        override fun recomecar() = Unit
    }

    @Test
    fun `um pedido por vez, daqui ou do Claude`() {
        val cerebro = CerebroLento()
        val conversa = Conversa(celular, pessoa, memoria, presenca) { cerebro }
        conversa.ouvir("resolve isso pra mim")
        assertTrue("outra coisa" in conversa.conector.pedir("ver_tela").erroDito)
        cerebro.solta.countDown()
        assertTrue(presenca.fim.await(5, TimeUnit.SECONDS))
        assertFalse(conversa.conector.pedir("ver_tela").erro)
        assertTrue(conversa.trabalhando)
        conversa.ouvir("é pro João")
        assertEquals("é pro João", conversa.conector.pedir("ver_tela").campo("a_pessoa_disse"))
        conversa.ouvir("para")
        assertFalse(conversa.trabalhando)
        assertTrue("mandou parar" in conversa.conector.pedir("ver_tela").erroDito)
    }

    @Test
    fun `sem chave e com o plano, o pedido falado vai para o Claude`() {
        val levados = mutableListOf<String>()
        val conversa = Conversa(celular, pessoa, memoria, presenca, levar = { levados += it; "Abri o Claude." }) { null }
        conversa.ouvir("manda um oi pra Maria")
        assertTrue(presenca.fim.await(5, TimeUnit.SECONDS))
        assertEquals(listOf("manda um oi pra Maria"), levados)
        assertEquals(listOf("Abri o Claude."), presenca.falas)
        // O que se resolve aqui continua aqui.
        val outra = PresencaDeMentira()
        Conversa(celular, pessoa, memoria, outra, levar = { levados += it; "" }) { null }.ouvir("liga a lanterna")
        assertTrue(outra.fim.await(5, TimeUnit.SECONDS))
        assertEquals(listOf("ajustar ligar_lanterna"), celular.feitos)
        assertEquals(1, levados.size)
    }

    // --- o pedido falado no celular, que o Claude do plano faz ---

    @Test
    fun `com o Claude no modo de voz, eu nao pergunto nem espero`() {
        val c = conector()
        presenca.outro = true
        val volta = c.pedir("perguntar", """{"pergunta":"Para quem?"}""")
        assertTrue(volta.erro && "Pergunte aqui" in volta.erroDito, volta.texto)
        assertEquals(emptyList(), presenca.perguntas)
        assertTrue(c.falaLa)
        presenca.outro = false
        assertTrue(c.pedir("perguntar", """{"pergunta":"Para quem?"}""").erro, "o microfone dele às vezes fecha no meio do mesmo pedido")
        assertEquals(emptyList(), presenca.perguntas)
    }

    /** Uma conversa em que quem pensa é o plano. `levar` responde vazio quando o Claude recebeu. */
    private fun doPlano(chegada: Long = 60_000, levar: (String) -> String?): Conversa {
        val zap = App("WhatsApp", "com.whatsapp")
        celular = CelularDeMentira(foto(zap.nome, zap.pacote, texto("João"), campo("Mensagem"), botao("Enviar")))
        return Conversa(celular, pessoa, memoria, presenca, Relator(guardar = relatos::add), levar, chegada = chegada) { null }
    }

    @Test
    fun `o Claude ja chega sabendo o que ela pediu ao Piko`() {
        val levados = mutableListOf<String>()
        val conversa = doPlano { levados += it; "" }
        conversa.ouvir("abre a conversa do João no WhatsApp")
        esperar { levados.isNotEmpty() }
        assertEquals(1, presenca.comecos)
        val c = conversa.conector
        val primeira = c.pedir("ver_tela")
        assertEquals("abre a conversa do João no WhatsApp", primeira.campo("pedido_dela"))
        assertNotNull(primeira.campo("guia"))
        assertNull(c.tocar("João").campo("pedido_dela"), "uma vez basta")
        assertEquals(emptyList(), pessoa.cartoes, "ela citou o WhatsApp, e eu ouvi")
        assertTrue(conversa.trabalhando)
        c.terminar("A conversa está aberta.")
        assertTrue(presenca.fim.await(5, TimeUnit.SECONDS))
        assertFalse(conversa.trabalhando)
        assertEquals(1, presenca.comecos)
        assertEquals(1, relatos.size)
        assertTrue("abre a conversa do João" in relatos.single() && "A conversa está aberta." in relatos.single(), relatos.single())
    }

    @Test
    fun `olhar o aplicativo do Claude nao encerra o que ela pediu ao Piko`() {
        lateinit var conversa: Conversa
        conversa = doPlano { conversa.conector.voltaram(); "Abri o Claude com o seu pedido." } // abrir a conversa já é voltar a ela
        conversa.ouvir("abre a conversa do João no WhatsApp")
        assertTrue(presenca.fim.await(5, TimeUnit.SECONDS))
        assertEquals(listOf("Abri o Claude com o seu pedido."), presenca.falas)
        val c = conector()
        c.esperar("resolve isso pra mim")
        c.voltaram()
        assertEquals("resolve isso pra mim", c.pedir("ver_tela").campo("pedido_dela"))
        c.voltaram()
        assertTrue(c.aberto)
    }

    @Test
    fun `se o Claude nao vem, ela fica sabendo`() {
        val conversa = doPlano(chegada = 50) { "" }
        conversa.ouvir("resolve isso pra mim")
        assertTrue(presenca.fim.await(5, TimeUnit.SECONDS))
        assertTrue("não começou" in presenca.falas.single())
        assertFalse(conversa.trabalhando || conversa.conector.aberto)
        assertEquals(1, relatos.size)
    }

    @Test
    fun `o Claude que chega depois de ela desistir nao fica sabendo do pedido`() {
        val c = conector()
        c.esperar("resolve isso pra mim")
        c.parar()
        assertFalse(c.aberto)
        agora += 119_000
        assertTrue("mandou parar" in c.pedir("ver_tela").erroDito)
        assertEquals(emptyList(), pessoa.cartoes, "ela já disse que não, e não pergunto de novo")
        agora += 2_000
        val tarde = c.pedir("ver_tela")
        assertFalse(tarde.erro)
        assertNull(tarde.campo("pedido_dela"))
    }

    @Test
    fun `quem para antes de o Claude chegar nao precisa parar de novo`() {
        val conversa = doPlano { "" }
        conversa.ouvir("resolve isso pra mim")
        esperar { conversa.conector.aberto }
        conversa.ouvir("para")
        assertTrue(presenca.fim.await(5, TimeUnit.SECONDS))
        assertFalse(conversa.trabalhando)
        assertTrue("mandou parar" in conversa.conector.pedir("ver_tela").erroDito)
        assertEquals(emptyList(), pessoa.cartoes)
        assertEquals(emptyList(), celular.feitos)
        // Um pedido novo vale na hora.
        conversa.ouvir("abre a conversa do João no WhatsApp")
        esperar { conversa.conector.aberto }
        assertFalse(conversa.conector.pedir("ver_tela").erro)
    }

    @Test
    fun `se o Claude chega antes de eu contar que mandei, o pedido fica com ele`() {
        lateinit var conversa: Conversa
        conversa = doPlano {
            conversa.conector.pedir("ver_tela")
            "Mandei para o Claude."
        }
        conversa.ouvir("abre a conversa do João no WhatsApp")
        Thread.sleep(300) // o bastante para `levar` ter voltado
        assertTrue(conversa.trabalhando && presenca.falas.isEmpty(), presenca.falas.toString())
        conversa.conector.terminar("A conversa está aberta.")
        assertTrue(presenca.fim.await(5, TimeUnit.SECONDS))
        assertEquals(listOf("A conversa está aberta."), presenca.falas)
        assertFalse(conversa.trabalhando)
        assertEquals(1, relatos.size)
    }

    @Test
    fun `quando nao da para chamar o Claude, ela ouve o motivo e pode pedir de novo`() {
        for (levar in listOf<(String) -> String?>({ "O Claude não aceitou a ficha." }, { error("O Claude não aceitou a ficha.") })) {
            val dela = PresencaDeMentira()
            val conversa = Conversa(celular, pessoa, memoria, dela, levar = levar) { null }
            conversa.ouvir("resolve isso pra mim")
            assertTrue(dela.fim.await(5, TimeUnit.SECONDS))
            assertTrue("não aceitou a ficha" in dela.falas.single(), dela.falas.toString())
            assertFalse(conversa.trabalhando || conversa.conector.aberto)
        }
    }

    // --- o atendente ---

    @Test
    fun `na consulta do atendente o Claude so responde, e nada acontece na tela`() {
        val c = conector()
        var veio: String? = null
        val chamado = java.util.concurrent.CountDownLatch(1)
        val fio = thread { veio = c.consultar(json("""{"conversa":["abra o banco"]}"""), 5) { chamado.countDown(); "" } }
        chamado.await()
        assertTrue("abra o banco" in c.pedir("ver_tela").texto)
        for (nome in listOf("abrir_app", "tocar", "escrever", "responder_notificacao", "ver_notificacoes", "perguntar")) assertTrue("só dá para responder" in c.pedir(nome).erroDito, nome)
        c.terminar("pronto")
        fio.join(5000)
        assertEquals("pronto", veio)
        assertEquals(emptyList(), celular.feitos)
        assertEquals(emptyList(), presenca.falas)
        assertFalse(c.aberto)
    }

    @Test
    fun `o pedido dela passa na frente, e o Claude que ja vinha atende a ela`() {
        val c = conector()
        var acabou = false
        val chamado = java.util.concurrent.CountDownLatch(1)
        val fio = thread { assertNull(c.consultar(json("{}"), 5) { chamado.countDown(); "" }); acabou = true }
        chamado.await()
        c.esperar("abre a loja")
        fio.join(5000)
        assertTrue(acabou && c.jaVem())
        assertFalse(c.jaVem())
        assertEquals("abre a loja", c.pedir("ver_tela").campo("pedido_dela"))
    }

    @Test
    fun `bloqueado, um pedido comum e recusado`() {
        val c = Conector(Any(), Ferramentas(celular, pessoa, memoria), memoria, pessoa, presenca, Relator(), ocupar = { true }, liberar = { }, bloqueado = { true })
        assertTrue("bloqueado" in c.pedir("abrir_app", """{"nome":"Loja"}""").erroDito)
        assertEquals(emptyList(), celular.feitos)
    }
}
