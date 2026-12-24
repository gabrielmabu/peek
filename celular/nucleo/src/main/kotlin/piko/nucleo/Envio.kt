package piko.nucleo

/** O nome inteiro do botão. “Enviar para”, que fica ao lado na tela do Claude, leva o pedido a outro lugar. */
private val ENVIA = Regex("(?:enviar|envie|mandar|send)(?: (?:a |o |sua |seu |the |your )?(?:mensagem|pedido|message|prompt))?")

private fun No.todos(): Sequence<No> = sequenceOf(this) + filhos.asSequence().flatMap { it.todos() }

/** O que o botão diz, nele mesmo ou no desenho que está dentro dele. */
private fun No.rotulo() = normalizar(todos().flatMap { sequenceOf(it.descricao, it.texto) }.filter { it.isNotBlank() }.distinct().joinToString(" "))

private fun Foto.campos() = raizes.asSequence().flatMap { it.todos() }.filter { it.editavel && it.visivel && it.texto.isNotBlank() }

/** O pedido está escrito no aplicativo do Claude, e só ele? Com mais alguma coisa junto, há um rascunho da pessoa ali. */
private fun Foto.campoCom(pedido: String) =
    if (pacote == CLAUDE_DO_CELULAR && !bloqueado) campos().firstOrNull { numaLinha(it.texto) == numaLinha(pedido) } else null

/**
 * O botão que envia ao Claude o que a pessoa acabou de falar com o Piko. Null se a tela ainda não chegou, se o texto não é exatamente o
 * dela ou se não há um botão só com esse nome: aí quem envia é ela. A IA não alcança isto.
 */
fun botaoDeEnviar(foto: Foto, pedido: String): No? {
    val campo = foto.campoCom(pedido) ?: return null
    return foto.botoesPertoDe(campo).filter { it.ligado && ENVIA.matches(it.rotulo()) }.singleOrNull()
}

private fun Foto.botoesPertoDe(campo: No) =
    raizes.asSequence().flatMap { it.todos() }.filter { it.clicavel && it.visivel && !it.editavel && it.caixa.base > campo.caixa.topo }

/** Para o registro, quando não enviei: só o nome dos botões do campo para baixo. A conversa e o que está escrito ficam de fora. */
fun porQueNaoEnviei(foto: Foto, pedido: String): String {
    if (foto.pacote != CLAUDE_DO_CELULAR) return "o Claude não ficou na frente"
    val campo = foto.campoCom(pedido) ?: return "o pedido não estava sozinho no campo"
    val nomes = foto.botoesPertoDe(campo).map { cortar(it.rotulo(), 30).ifEmpty { "sem nome" } + if (it.ligado) "" else " (apagado)" }
    return "não reconheci o botão de enviar. Botões: ${nomes.take(15).joinToString(", ").ifEmpty { "nenhum" }}"
}

/** O pedido saiu do campo, e a pessoa continua no Claude. */
fun foiEnviado(foto: Foto, pedido: String) = foto.pacote == CLAUDE_DO_CELULAR && !foto.bloqueado && foto.campoCom(pedido) == null
