package piko.nucleo

import java.time.LocalDate
import java.time.YearMonth
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

/** Preencher uma página: listas suspensas, datas e o que fazer quando nada muda. */
class CamposTeste {
    private val pessoa = PessoaDeMentira()
    private var tipo = "Troca de peça"
    private var prazo = ""
    private var quantidade = ""

    private fun abre(como: Abre, nome: String, valor: String) = No(dica = nome, texto = valor, clicavel = true, abre = como, caixa = Caixa(-1, -1, -1, -1), origem = nome)

    private fun pagina() = foto(
        "Chrome", "com.android.chrome",
        texto("Pedido de material"), abre(Abre.OPCOES, "Tipo", tipo), campo("Quantidade", quantidade), abre(Abre.CALENDARIO, "Prazo", prazo),
        *(1..14).map { texto("Aviso número $it") }.toTypedArray(), botao("Enviar pedido"),
    )

    private val celular = CelularDeMentira(pagina())
    private val f = Ferramentas(celular, pessoa, MemoriaDeMentira()).also { it.novoPedido("preenche a página do chrome") }

    private fun escrever(alvo: String, texto: String) = f.chamar("escrever", """{"alvo":"$alvo","texto":"$texto","enter":false}""")

    private fun tocar(alvo: String) = f.chamar("tocar", """{"alvo":"$alvo","segurar":false}""")

    private fun opcao(t: String) = No(texto = t, clicavel = true, marcavel = true, marcado = t == tipo, caixa = Caixa(-1, -1, -1, -1), origem = "opção $t")

    /** Uma janela por cima, com as opções de uma vez ou em pedaços que aparecem ao rolar. */
    private fun lista(vararg pedacos: List<String>) {
        var n = 0
        fun janela() = foto("Chrome", "com.android.chrome", No(caixa = Caixa(100, 300, 980, 1900), rolavel = pedacos.size > 1, lista = true, filhos = pedacos[n].map(::opcao)))
        celular.efeitos["Tipo"] = { n = 0; celular.tela = janela() }
        celular.efeitos["rolar"] = { n = minOf(n + 1, pedacos.lastIndex); celular.tela = janela() }
        celular.efeitos["VOLTAR"] = { celular.tela = pagina() }
        pedacos.toList().flatten().forEach { nome ->
            celular.efeitos["opção $nome"] = { tipo = nome; celular.tela = pagina() }
        }
    }

    @Test
    fun `escolhe na lista suspensa num pedido so`() {
        lista(listOf("Troca de peça", "Retirada", "Devolução"))
        val saida = escrever("Tipo", "devolucao")
        assertFalse(saida.erro, saida.texto)
        assertEquals("escolhi “Devolução”", saida.feito)
        assertEquals("Devolução", tipo)
        assertEquals("já estava em “Devolução”", escrever("Tipo", "Devolução").feito)
    }

    @Test
    fun `rola a lista ate achar, e diz as opcoes quando nao acha`() {
        lista(listOf("Troca de peça", "Retirada"), listOf("Devolução", "Conserto"))
        assertEquals("escolhi “Conserto”", escrever("Tipo", "Conserto").feito)
        val falha = escrever("Tipo", "Aluguel")
        assertTrue("não está na lista" in falha.erroDito && "Retirada" in falha.erroDito && "Devolução" in falha.erroDito, falha.erroDito)
        assertEquals("tecla VOLTAR", celular.feitos.last())
        assertEquals(ler(pagina()).forma, ler(celular.tela).forma)
        assertEquals("Conserto", tipo)
    }

    @Test
    fun `lista que demora a rolar tambem e lida ate o fim`() {
        lista(listOf("Troca de peça", "Retirada"), listOf("Devolução", "Conserto"))
        val rolou = celular.efeitos.getValue("rolar")
        celular.efeitos["rolar"] = { celular.aoDormir = { rolou(); celular.aoDormir = {} } }
        assertEquals("escolhi “Conserto”", escrever("Tipo", "Conserto").feito)
    }

    @Test
    fun `lista que nao abre pede a pessoa, sem repetir para sempre`() {
        val saida = escrever("Tipo", "Retirada")
        assertTrue("nada abriu" in saida.erroDito && "esperar_pessoa" in saida.erroDito, saida.erroDito)
        assertEquals(2, celular.feitos.size) // um toque comum e um com o dedo
    }

    @Test
    fun `lista que so abre com o dedo tambem funciona`() {
        lista(listOf("Troca de peça", "Retirada"))
        val abrir = celular.efeitos.remove("Tipo")!!
        val campo = ler(celular.tela).itens.first { it.tipo == Tipo.ESCOLHA }.no.caixa
        celular.efeitos["${campo.x},${campo.y}"] = abrir
        assertEquals("escolhi “Retirada”", escrever("Tipo", "Retirada").feito)
    }

    @Test
    fun `opcao que nao pegou conta como erro`() {
        lista(listOf("Troca de peça", "Retirada"))
        celular.efeitos["opção Retirada"] = { celular.tela = pagina() }
        assertTrue("mas o campo mostra “Troca de peça”" in escrever("Tipo", "Retirada").erroDito)
    }

    /** O calendário antigo do Android diz o dia, o mês e o ano. O novo, do Chrome, diz o ano só no título. */
    private fun calendario(novo: Boolean, inicio: LocalDate = LocalDate.of(2026, 12, 23)) {
        var mes = inicio.withDayOfMonth(1)
        var escolhido = inicio
        val meses = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(" ")
        fun nome(d: LocalDate) = meses[d.monthValue - 1]
        fun janela(): Foto {
            val dias = (1..mes.lengthOfMonth()).map { n ->
                No(texto = "$n", descricao = if (novo) "Quarta-feira, $n de ${nome(mes)}" else "%02d ${nome(mes)} ${mes.year}".format(n), clicavel = true, caixa = Caixa(-1, -1, -1, -1), origem = "dia $n")
            }
            val cabeca = if (novo) {
                listOf(texto("Seleção atual: ${escolhido.dayOfMonth} de ${nome(escolhido).take(3)}. de ${escolhido.year}"), botao("${nome(mes)} de ${mes.year}"), botao("Alterar para o mês anterior", aoTocar = "antes"), botao("Alterar para o próximo mês", aoTocar = "depois"))
            } else {
                listOf(botao("${escolhido.year}"), botao("Qua., ${escolhido.dayOfMonth} de ${nome(escolhido).take(3)}."), icone("Mês passado", "android:id/prev", "antes"), icone("Próximo mês", "android:id/next", "depois"))
            }
            return foto("Chrome", "com.android.chrome", *cabeca.toTypedArray(), *dias.toTypedArray(), botao(if (novo) "OK" else "DEFINIR", aoTocar = "confirma"), botao("CANCELAR"))
        }
        celular.efeitos["Prazo"] = { celular.tela = janela() }
        celular.efeitos["antes"] = { mes = mes.minusMonths(1); celular.tela = janela() }
        celular.efeitos["depois"] = { mes = mes.plusMonths(1); celular.tela = janela() }
        (1..31).forEach { n -> celular.efeitos["dia $n"] = { escolhido = mes.withDayOfMonth(n); celular.tela = janela() } }
        celular.efeitos["confirma"] = { prazo = if (novo) escreverDia(escolhido) else "$escolhido"; celular.tela = pagina() }
    }

    @Test
    fun `marca o dia nos dois calendarios, neste mes e em outros`() {
        for (novo in listOf(false, true)) for (quando in listOf("2026-12-30", "2026-12-23", "2027-02-03", "2026-10-31")) {
            prazo = ""
            celular.tela = pagina()
            calendario(novo)
            val saida = escrever("Prazo", quando)
            assertFalse(saida.erro, "$novo $quando ${saida.texto}")
            assertEquals(LocalDate.parse(quando), dia(prazo), "$novo $quando")
            assertEquals("marquei ${escreverDia(LocalDate.parse(quando))}", saida.feito)
        }
    }

    @Test
    fun `calendario que so abre pelo desenho da ponta tambem e marcado`() {
        calendario(novo = true)
        val abrir = celular.efeitos.getValue("Prazo")
        // O toque só escolhe o campo: algo muda na página, que tem até umas datas, e o calendário não vem.
        celular.efeitos["Prazo"] = { celular.tela = foto("Chrome", "com.android.chrome", *pagina().raizes.single().filhos.toTypedArray(), texto("Entregar até 24/12/2026")) }
        val campo = ler(celular.tela).itens.first { it.tipo == Tipo.DATA }.no.caixa
        celular.efeitos["${campo.direita - minOf(campo.altura, campo.largura) / 2},${campo.y}"] = abrir
        assertEquals("marquei 30/12/2026", escrever("Prazo", "2026-12-30").feito)
    }

    @Test
    fun `calendario sem o ano escrito e o mais perto de hoje`() {
        val dias = (1..31).map { "Hoje Quinta-feira, $it de dezembro" }
        assertEquals(YearMonth.of(2026, 12), mesMostrado(dias, LocalDate.of(2026, 12, 24)))
        assertEquals(YearMonth.of(2027, 1), mesMostrado((1..31).map { "$it de janeiro" }, LocalDate.of(2026, 12, 24)))
        assertTrue(mostraCalendario(dias) && mostraCalendario((1..31).map { "$it" }))
        assertFalse(mostraCalendario(listOf("Executar até: 24/12/2026", "50", "7", "Aprovar")))
    }

    @Test
    fun `o que esta mais abaixo aparece ao rolar, e o que aprova so e tocado depois de visto`() {
        fun com(vararg mais: No) = foto("Chrome", "com.android.chrome", No(caixa = Caixa(0, 0, 1080, 2000), rolavel = true, lista = true, filhos = listOf(texto("Início"), *mais)))
        for ((nome, toca) in listOf("Ver detalhes" to true, "Aprovar" to false)) {
            celular.feitos.clear()
            celular.tela = com()
            celular.efeitos["rolar"] = { celular.tela = com(texto("Pedido 12"), botao(nome)) }
            val saida = tocar(nome)
            assertEquals(!toca, saida.erro, saida.texto)
            assertEquals(toca, celular.feitos.any { it.startsWith("tocar") })
            if (!toca) assertTrue("sem tocar" in saida.erroDito && "Pedido 12" in saida.texto)
        }
    }

    @Test
    fun `campo atras do teclado aparece ao rolar`() {
        fun com(vararg mais: No) = foto("Chrome", "com.android.chrome", No(caixa = Caixa(0, 0, 1080, 2000), rolavel = true, lista = true, filhos = listOf(texto("Quantidade"), *mais)))
        celular.tela = com()
        celular.efeitos["rolar"] = { celular.tela = com(campo("Quantidade", quantidade)) }
        celular.efeitos["escrever Quantidade"] = { quantidade = "50"; celular.tela = com(campo("Quantidade", quantidade)) }
        val saida = escrever("Quantidade", "50")
        assertFalse(saida.erro, saida.texto)
        assertTrue("escrever 50" in celular.feitos)
    }

    @Test
    fun `data que nao e data e calendario estranho viram erro claro`() {
        assertTrue("escreva como 2026-12-31" in escrever("Prazo", "semana que vem").erroDito)
        celular.efeitos["Prazo"] = { celular.tela = foto("Chrome", "com.android.chrome", texto("Escolha"), botao("Hoje")) }
        assertTrue("não entendi o calendário" in escrever("Prazo", "2026-12-31").erroDito)
    }

    @Test
    fun `dias escritos de todo jeito`() {
        val certo = LocalDate.of(2026, 12, 3)
        for (t in listOf("2026-12-03", "03/12/2026", "3/12/26", "3 de dez. de 2026", "Quinta-feira, 3 de dezembro de 2026", "03 dezembro 2026", "Dec 3, 2026", "3 (03 dezembro 2026)")) {
            assertEquals(certo, dia(t), t)
        }
        assertEquals(certo, dia("Hoje Quinta-feira, 3 de dezembro", 2026))
        for (t in listOf("3 de dezembro", "31/02/2026", "5 peças", "R$ 12,50", "")) assertNull(dia(t), t)
    }

    @Test
    fun `o mesmo toque na mesma tela para na terceira vez`() {
        assertFalse(tocar("Enviar pedido").erro)
        assertFalse(tocar("Enviar pedido").erro)
        val terceira = tocar("Enviar pedido")
        assertTrue("já fiz isso duas vezes" in terceira.erroDito, terceira.texto)
        assertEquals(2, celular.feitos.size)
        quantidade = "5" // a tela mudou: agora faz sentido tentar
        celular.tela = pagina()
        assertFalse(tocar("Enviar pedido").erro)
    }

    @Test
    fun `quando pouca coisa muda, so vai o que mudou`() {
        assertTrue(f.situacao(inteira = true).toString().contains("Aviso número 9"))
        celular.efeitos["escrever Quantidade"] = { quantidade = "50"; celular.tela = pagina() }
        val saida = escrever("Quantidade", "50")
        assertEquals(1, saida.linhas.size, saida.texto)
        assertTrue(saida.linhas.single().endsWith("campo Quantidade = 50") && "só o que mudou" in saida.texto)
        celular.efeitos["Enviar pedido"] = { celular.tela = foto("Chrome", "com.android.chrome", texto("Pedido recebido"), botao("Fazer outro")) }
        assertEquals("Pedido recebido", tocar("Enviar pedido").linhas.first())
        // Uma conversa nova não lembra de nada, e recebe a tela inteira.
        assertTrue(f.situacao(inteira = true).toString().contains("Fazer outro"))
    }

    @Test
    fun `tela que nunca muda avisa, e ele para`() {
        repeat(5) { f.chamar("ver_tela") }
        assertFalse(f.empacou)
        assertTrue("mude de caminho" in f.chamar("ver_tela").texto)
        f.chamar("ver_tela")
        assertTrue(f.empacou)
    }

    @Test
    fun `aplicativo que nao aparece nao conta como aberto`() {
        assertTrue("não apareceu" in f.chamar("abrir_app", """{"nome":"Loja"}""").erroDito)
    }
}
