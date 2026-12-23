package piko.nucleo

import java.time.LocalDateTime
import java.time.temporal.ChronoUnit

// A janela de escolher fotos só diz, de cada uma, o dia e a hora. É por aí que se sabe qual foto do celular é cada quadrinho.

private val FOTO = Regex("\\b(?:fotos?|photos?|imagem|imagens|image|picture|selfie|gif)\\b")
private val PRINT = Regex("\\b(?:screenshots?|capturas?(?: de tela| de ecra)?|prints?)\\b")
private val MARCADA = Regex("(?<!\\bnao )(?<!\\bnot )\\b(?:selecionad[oa]|marcad[oa]|selected|checked)\\b")
private val CONFIRMA = Regex(
    "(?:adicionar|add|concluir|concluid[oa]|pronto|done|ok|selecionar|select|confirmar|confirm|anexar|usar|avancar)(?: \\d+)?(?: (?:itens|item|items|fotos?|photos?))?",
)
private val LIMITE = Regex("\\b(?:selecione|selecionar|select|escolha) (?:apenas |somente |only )?(?:ate|no maximo|up to)\\b")

/** Um quadrinho da janela. Vídeo não conta: quem pede foto quer foto. */
fun ehFoto(item: Item) = (item.tipo == Tipo.BOTAO || item.tipo == Tipo.CHAVE) && FOTO.containsMatchIn(normalizar(item.nome)) && momento(item.nome) != null

fun marcada(item: Item) = item.no.selecionado || item.no.marcado || item.valor == "sim" || MARCADA.containsMatchIn(normalizar(item.nome))

/** O botão que entrega as fotos marcadas. Ele fica embaixo, e costuma dizer quantas são. */
fun confirmaFotos(tela: Tela) = tela.itens.filter { it.tipo == Tipo.BOTAO && it.no.ligado && CONFIRMA.matches(normalizar(it.nome)) }.maxByOrNull { it.no.caixa.topo }

fun naoCabeMais(tela: Tela) = LIMITE.containsMatchIn(tela.normal)

/** Quantas o botão de confirmar diz que vão, quando ele diz. */
fun quantasVao(botao: Item) = Regex("\\d+").find(botao.nome)?.value?.toIntOrNull()

private fun ehPrint(foto: Arquivo) = PRINT.containsMatchIn(normalizar("${foto.pasta} ${foto.nome}".replace('_', ' ')))

/** O celular da Xiaomi guarda os prints dentro da pasta da câmera. */
fun daCamera(foto: Arquivo) = normalizar(foto.pasta).startsWith("dcim") && !ehPrint(foto)

/** As últimas que a pessoa tirou. Um print é imagem, mas ninguém o chama de foto: ele só entra quando ela pede. */
fun ultimasFotos(todas: List<Arquivo>, quantas: Int): List<Arquivo> {
    val dela = todas.filter(::daCamera)
    return (if (dela.size >= quantas) dela else todas.filterNot(::ehPrint)).take(quantas)
}

/**
 * De cada quadrinho, a posição da foto dele em `fotos`, ou null sem certeza. Os dois vêm da mais nova para a mais velha. Várias fotos
 * da mesma hora se separam pela ordem, desde que dê para saber onde o grupo começa ou acaba: a borda da tela pode cortar.
 */
fun reconhecer(quadros: List<LocalDateTime>, fotos: List<LocalDateTime>, doComeco: Boolean, ateOFim: Boolean): List<Int?> {
    val comSegundos = quadros.any { it.second != 0 } // há janela que só mostra os minutos
    val onde = fotos.indices.groupBy { fotos[it].truncatedTo(if (comSegundos) ChronoUnit.SECONDS else ChronoUnit.MINUTES) }
    val saida = mutableListOf<Int?>()
    while (saida.size < quadros.size) {
        val hora = quadros[saida.size]
        val juntos = quadros.drop(saida.size).takeWhile { it == hora }.size
        val iguais = onde[hora].orEmpty()
        val cortaEmCima = saida.isEmpty() && !doComeco
        val cortaEmbaixo = saida.size + juntos == quadros.size && !ateOFim
        saida += when {
            iguais.size == juntos -> iguais
            iguais.size > juntos && cortaEmbaixo && !cortaEmCima -> iguais.take(juntos)
            iguais.size > juntos && cortaEmCima && !cortaEmbaixo -> iguais.takeLast(juntos)
            else -> List(juntos) { null }
        }
    }
    return saida
}
