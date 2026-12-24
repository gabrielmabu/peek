package piko.nucleo

/**
 * Uma notificação que está no celular. `de` é o título: numa conversa, quem escreveu. `responde`: ela aceita resposta ali mesmo. `minha`: a última
 * mensagem é da própria pessoa.
 */
class Notificacao(
    val app: App, val de: String, val textos: List<String>, val responde: Boolean, val origem: Any, val grupo: Boolean = false, val minha: Boolean = false,
    /** Quando a última mensagem foi escrita, em milissegundos, ou 0. */
    val quando: Long = 0,
)

private val CODIGO = Regex("\\b(?:codigos?|token|senhas?|pin|otp|verificacao|verification|code|autenticacao)\\b")

/** O que a IA pode ler. Banco, guardador de senhas e código de acesso ficam de fora, como nas telas. */
fun podeLer(n: Notificacao) = !Regras.banco(n.app.nome, n.app.pacote) && !Regras.cofre(n.app.nome, n.app.pacote) &&
    (n.textos + n.de).none { t -> CODIGO.containsMatchIn(normalizar(t)) && t.any { it.isDigit() } }

/**
 * Responder pela notificação é o mesmo que escrever na conversa e tocar em enviar: monto essa tela, e quem julga é a mesma regra. Só o título
 * da notificação diz para quem vai.
 */
fun comoConversa(n: Notificacao, mensagem: String): Foto {
    fun peca(nome: String, esquerda: Int, topo: Int, direita: Int) = No(texto = nome, caixa = Caixa(esquerda, topo, direita, topo + 100), clicavel = nome != n.de)
    val campo = No(dica = "Mensagem", texto = mensagem, editavel = true, caixa = Caixa(0, 2200, 900, 2300))
    val nos = listOf(peca("Voltar", 0, 80, 100), peca(n.de, 120, 80, 1000), campo, peca("Enviar", 920, 2200, 1080))
    return Foto(n.app.pacote, n.app.nome, listOf(No(caixa = Caixa(0, 0, 1080, 2400), filhos = nos)), 2400)
}
