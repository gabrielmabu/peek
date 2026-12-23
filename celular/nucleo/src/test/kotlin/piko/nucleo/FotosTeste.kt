package piko.nucleo

import java.time.LocalDateTime
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

private val SEIS_E_SETE: LocalDateTime = LocalDateTime.of(2026, 12, 23, 18, 7)

private fun guardada(nome: String, momento: LocalDateTime, pasta: String = "DCIM/Camera") = Arquivo(nome, pasta, "$momento", "2 MB", "image/jpeg", nome, momento)

/** Uma janela de fotos do Android: três por linha, três linhas por vez, e um botão embaixo quando há alguma marcada. */
private class Janela(val fotos: List<Arquivo>, val cabem: Int = 100, val comSegundos: Boolean = false, val dizMarcada: Boolean = true, val umaSo: Boolean = false) {
    val marcadas = mutableListOf<Arquivo>()
    var entregues: List<Arquivo>? = null
    var reclama = false
    private var linha = 0
    val celular = CelularDeMentira(foto("Loja", "br.teste.loja", texto("Anúncio"), botao("Adicionar fotos", aoTocar = "abre")))
    val pessoa = PessoaDeMentira()

    init {
        celular.guardados = fotos
        celular.efeitos["abre"] = ::mostrar
        celular.aoRolar = { no, direcao ->
            if (no.origem == "abas") celular.tela = foto("Mídia", "com.google.android.providers.media.module", botao("Fotos"), botao("Álbuns"), linha("Câmera", "20 itens"))
            val nova = (linha + if (direcao == Direcao.BAIXO) 2 else -2).coerceIn(0, maxOf(0, (fotos.size + 2) / 3 - 3))
            no.origem == "lista" && (nova != linha).also { linha = nova; mostrar() }
        }
        for (f in fotos) celular.efeitos[f.nome] = {
            reclama = f !in marcadas && marcadas.size == cabem
            if (f in marcadas) marcadas -= f else if (!reclama) marcadas += f
            if (umaSo) entregar() else mostrar()
        }
        celular.efeitos["entrega"] = ::entregar
    }

    private fun entregar() {
        entregues = marcadas.toList()
        celular.tela = foto("Loja", "br.teste.loja", texto("Anúncio"), texto("${marcadas.size} fotos"))
    }

    fun mostrar() {
        val quadros = fotos.drop(linha * 3).take(9).mapIndexed { n, f ->
            val hora = "%02d:%02d".format(f.momento!!.hour, f.momento!!.minute) + if (comSegundos) ":%02d".format(f.momento!!.second) else ""
            val estado = if (!dizMarcada) "" else if (f in marcadas) ", selecionado" else ", não selecionado"
            icone("Item Foto criado em ${f.momento!!.dayOfMonth} de dez. de 2026 $hora$estado", aoTocar = f.nome, caixa = Caixa(n % 3 * 360, 400 + n / 3 * 360, n % 3 * 360 + 350, 750 + n / 3 * 360))
        }
        val lista = No(rolavel = fotos.size > 9, lista = true, caixa = Caixa(0, 400, 1080, 1500), filhos = quadros, origem = "lista")
        val pagina = No(rolavel = true, caixa = Caixa(0, 300, 1080, 1600), filhos = listOf(lista), origem = "abas")
        val embaixo = listOfNotNull(
            if (reclama) texto("Selecione até $cabem itens", Caixa(0, 1700, 1080, 1800)) else null,
            if (marcadas.isEmpty()) null else botao("Adicionar (${marcadas.size})", caixa = Caixa(600, 2200, 1040, 2320), aoTocar = "entrega"),
        )
        celular.tela = foto("Mídia", "com.google.android.providers.media.module", botao("Fotos"), botao("Álbuns"), pagina, *embaixo.toTypedArray())
    }

    fun ferramentas(pedido: String) = Ferramentas(celular, pessoa, MemoriaDeMentira()).also { it.novoPedido(pedido) }

    /** Como a IA faz: abre o aplicativo, toca no botão dele e pede as fotos. */
    fun pedir(pedido: String, quantas: Int, quais: String = ""): Saida {
        val f = ferramentas(pedido)
        f.chamar("ver_tela")
        f.chamar("tocar", """{"alvo":"Adicionar fotos","segurar":false}""")
        if (quais.isNotEmpty()) f.chamar("procurar_arquivos", """{"nome":"","tipo":"foto"}""")
        return f.chamar("escolher_fotos", """{"quantas":$quantas,"quais":[$quais]}""")
    }
}

class FotosTeste {
    private val album = List(20) { n -> guardada("IMG_$n.jpg", SEIS_E_SETE.minusMinutes(n * 7L)) }
    private val nomes = { fotos: List<Arquivo>? -> fotos?.map { it.nome }?.toSet() }

    @Test
    fun `le a hora de cada foto do jeito que cada Android escreve`() {
        val casos = mapOf(
            "Item Foto criado em 23 de dez. de 2026, 6:07:22 PM, não selecionado" to SEIS_E_SETE.withSecond(22),
            "Item Foto criado em 23 de dez. de 2026 18:07" to SEIS_E_SETE,
            "Item Foto criado em 23 de dez. de 2026, 6:07\u202fPM" to SEIS_E_SETE,
            "Photo taken on Dec 23, 2026, 6:07:22 PM" to SEIS_E_SETE.withSecond(22),
            "Foto em 23/12/2026 18:07" to SEIS_E_SETE,
            "Foto de 23 de dezembro de 2026, 12:05 AM" to LocalDateTime.of(2026, 12, 23, 0, 5),
            "Foto de 23 de dezembro de 2026, 12:05 p. m." to LocalDateTime.of(2026, 12, 23, 12, 5),
        )
        for ((texto, certo) in casos) assertEquals(certo, momento(texto), texto)
        for (nada in listOf("Foto", "Item Foto criado em 23 de dez. de 2026", "Reunião às 18:07", "Foto de 23 de dez. de 2026 27:99")) assertNull(momento(nada), nada)
    }

    @Test
    fun `fotos do mesmo minuto se separam pela ordem, e sem certeza nenhuma e escolhida`() {
        val a = SEIS_E_SETE
        val b = a.minusMinutes(1)
        val c = a.minusMinutes(2)
        assertEquals(listOf<Int?>(0, 1, 2), reconhecer(listOf(a, a, b), listOf(a.withSecond(40), a.withSecond(10), b), doComeco = true, ateOFim = true))
        // A borda de baixo cortou o grupo: os que se veem são os primeiros dele.
        assertEquals(listOf(0, 1, 2), reconhecer(listOf(a, b, b), listOf(a, b, b, b), doComeco = true, ateOFim = false))
        assertEquals(listOf(2, 3), reconhecer(listOf(b, c), listOf(a, b, b, c), doComeco = false, ateOFim = true))
        // Cortado dos dois lados, ou com uma foto que não está no celular, não dá para saber qual é qual.
        assertEquals(listOf<Int?>(null), reconhecer(listOf(b), listOf(a, b, b, c), doComeco = false, ateOFim = false))
        assertEquals(listOf(0, null, null), reconhecer(listOf(a, b, b), listOf(a, b), doComeco = true, ateOFim = true))
        assertEquals(listOf<Int?>(null), reconhecer(listOf(c), listOf(a, b), doComeco = true, ateOFim = true))
    }

    @Test
    fun `as ultimas fotos sao as da camera, e print so entra se a pessoa pedir`() {
        val prints = listOf(
            guardada("Screenshot_2026-12-23.png", SEIS_E_SETE.plusMinutes(9), "DCIM/Screenshots"), guardada("print.png", SEIS_E_SETE.plusMinutes(8), "Pictures/Capturas de tela"),
        )
        val recebida = guardada("IMG-WA0001.jpg", SEIS_E_SETE.plusMinutes(5), "Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Images")
        assertEquals(listOf("IMG_0.jpg", "IMG_1.jpg"), ultimasFotos(prints + recebida + album, 2).map { it.nome })
        assertEquals(listOf("IMG-WA0001.jpg", "IMG_0.jpg"), ultimasFotos(prints + recebida + album.take(1), 2).map { it.nome })
    }

    @Test
    fun `marca as sete ultimas rolando a janela, sem print, e confirma`() {
        val prints = List(4) { n -> guardada("Screenshot_$n.png", SEIS_E_SETE.minusMinutes(n * 7L + 3), "DCIM/Screenshots") }
        val j = Janela((album + prints).sortedByDescending { it.momento })
        val saida = j.pedir("anuncia meu carro na Loja com as últimas 7 fotos da galeria", 7)
        assertFalse(saida.erro, saida.texto)
        assertEquals(nomes(album.take(7)), nomes(j.entregues))
        assertTrue("escolhi 7 fotos" in saida.feito && "Prints de tela ficaram de fora" in saida.feito, saida.feito)
        assertEquals(emptyList(), j.pessoa.cartoes) // a pessoa citou a Loja e pediu as fotos
    }

    @Test
    fun `volta ao comeco da janela antes, e nao desmarca o que ja estava marcado`() {
        val j = Janela(album)
        val f = j.ferramentas("põe as duas últimas fotos na Loja")
        f.chamar("ver_tela")
        f.chamar("tocar", """{"alvo":"Adicionar fotos","segurar":false}""")
        j.celular.aoRolar!!(No(origem = "lista"), Direcao.BAIXO)
        j.marcadas += album[0]
        val saida = f.chamar("escolher_fotos", """{"quantas":2,"quais":[]}""")
        assertFalse(saida.erro, saida.texto)
        assertEquals(nomes(album.take(2)), nomes(j.entregues))
    }

    @Test
    fun `com poucas fotos so as abas rolam, e ele nao sai das fotos`() {
        val nuvem = guardada("na-nuvem.jpg", SEIS_E_SETE.minusDays(2))
        val j = Janela(album.take(4) + nuvem)
        j.celular.guardados = album.take(4) + guardada("apagada.jpg", SEIS_E_SETE.minusDays(1))
        val saida = j.pedir("põe as cinco últimas fotos na Loja", 5)
        assertFalse(saida.erro, saida.texto)
        assertEquals(nomes(album.take(4)), nomes(j.entregues))
        assertTrue("Faltou 1: a1" in saida.feito, saida.feito)
    }

    @Test
    fun `uma foto a mais marcada na janela nao vai junto sem ninguem ver`() {
        val j = Janela(album)
        j.marcadas += album[12]
        val saida = j.pedir("põe as duas últimas fotos na Loja", 2)
        assertTrue(saida.erro && "Adicionar (3)" in saida.texto, saida.texto)
        assertNull(j.entregues)
    }

    @Test
    fun `quando a janela nao cabe todas, entrega o que coube e diz quais faltaram`() {
        for (dizMarcada in listOf(true, false)) {
            val j = Janela(album, cabem = 3, dizMarcada = dizMarcada)
            val saida = j.pedir("põe as cinco últimas fotos na Loja", 5)
            assertFalse(saida.erro, saida.texto)
            assertEquals(nomes(album.take(3)), nomes(j.entregues))
            assertTrue("escolhi 3 fotos" in saida.feito && "Faltaram 2: a1, a2" in saida.feito, saida.feito)
        }
    }

    @Test
    fun `janela que pega uma foto so fecha sozinha, e o resto fica dito`() {
        val j = Janela(album, umaSo = true)
        val saida = j.pedir("põe as três últimas fotos na Loja", 3)
        assertFalse(saida.erro, saida.texto)
        assertEquals(setOf("IMG_0.jpg"), nomes(j.entregues))
        assertTrue("Faltaram 2" in saida.feito, saida.feito)
    }

    @Test
    fun `escolhe pelos codigos, com fotos do mesmo minuto separadas pelos segundos`() {
        val rajada = List(6) { n -> guardada("IMG_$n.jpg", SEIS_E_SETE.withSecond(50 - n * 7)) }
        val j = Janela(rajada, comSegundos = true)
        val saida = j.pedir("põe na Loja a segunda e a quinta foto", 0, """"a2","a5"""")
        assertFalse(saida.erro, saida.texto)
        assertEquals(setOf("IMG_1.jpg", "IMG_4.jpg"), nomes(j.entregues))
    }

    @Test
    fun `um site so leva as fotos que a pessoa autorizar`() {
        fun janela() = Janela(album).also { it.celular.tela = foto("Chrome", "com.android.chrome", texto("loja.exemplo"), botao("Adicionar fotos", aoTocar = "abre")) }
        val pedido = "manda as duas últimas fotos no site da loja, no Chrome"
        val recusada = janela()
        recusada.pessoa.resposta = Resposta.NAO
        assertTrue(recusada.pedir(pedido, 2).erro)
        assertEquals("Entregar estas 2 fotos?", recusada.pessoa.cartoes.last().titulo)
        assertEquals(emptyList(), recusada.marcadas)
        assertNull(recusada.entregues)

        val aceita = janela()
        assertFalse(aceita.pedir(pedido, 2).erro)
        assertEquals(nomes(album.take(2)), nomes(aceita.entregues))
    }

    @Test
    fun `tocar direto na foto que um site pediu tambem pergunta`() {
        val j = Janela(album)
        j.celular.tela = foto("Chrome", "com.android.chrome", texto("loja.exemplo"), botao("Adicionar fotos", aoTocar = "abre"))
        j.pessoa.resposta = Resposta.NAO
        val f = j.ferramentas("manda uma foto no Chrome")
        f.chamar("ver_tela")
        f.chamar("tocar", """{"alvo":"Adicionar fotos","segurar":false}""")
        assertTrue(f.chamar("tocar", """{"alvo":"Item Foto criado em 23 de dez. de 2026 18:07","segurar":false}""").erro)
        assertEquals("Entregar esta foto?", j.pessoa.cartoes.last().titulo)
        assertEquals(emptyList(), j.marcadas)
    }

    @Test
    fun `quem ninguem citou nao recebe foto sem a pessoa ver`() {
        val j = Janela(album)
        j.mostrar() // a janela já estava aberta quando o pedido chegou
        j.pessoa.resposta = Resposta.NAO
        val saida = j.ferramentas("escolhe as duas últimas fotos").chamar("escolher_fotos", """{"quantas":2,"quais":[]}""")
        assertTrue(saida.erro)
        assertEquals(listOf("Para" to "quem abriu esta janela"), j.pessoa.cartoes.single().detalhes.take(1))
        assertEquals(emptyList(), j.marcadas)
    }

    @Test
    fun `sem janela, sem acesso aos arquivos ou sem quantidade, diz o que fazer`() {
        val semJanela = Janela(album).ferramentas("põe as últimas fotos na Loja").chamar("escolher_fotos", """{"quantas":2,"quais":[]}""")
        assertTrue(semJanela.erro && "adicionar foto" in semJanela.texto, semJanela.texto)

        val semAcesso = Janela(album).also { it.celular.guardados = null }
        assertTrue("sem acesso aos arquivos" in semAcesso.pedir("põe as duas últimas fotos na Loja", 2).texto)
        assertEquals(emptyList(), semAcesso.marcadas)

        assertTrue(Janela(album).pedir("põe fotos na Loja", 0).erro)
    }
}
