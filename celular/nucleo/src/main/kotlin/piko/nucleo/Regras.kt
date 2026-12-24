package piko.nucleo

/*
 * Quem decide se uma ação precisa da pessoa é este arquivo, lendo a tela. A IA não participa: ela só pede para tocar
 * em algo, e não tem como aprovar, desligar nem contornar o cartão. Na dúvida, a resposta é perguntar.
 */

enum class Peso {
    LIVRE,
    VOZ, // cartão que aceita toque ou “pode enviar”
    TOQUE, // cartão que só aceita o dedo: dinheiro e o que não volta. Uma voz pode ser de outra pessoa
    NUNCA,
}

enum class Gesto { TOCAR, SEGURAR, ARRASTAR, ENTER }

/**
 * O que a pessoa lê antes de decidir. Os valores e nomes saem da tela, e os avisos, da comparação com o pedido.
 * `prova` é a parte que não pode mudar entre ela ler e o Piko tocar. `sempre` é o botão para eu não perguntar mais isto, quando pode.
 */
class Cartao(
    val titulo: String,
    val detalhes: List<Pair<String, String>>,
    val avisos: List<String> = emptyList(),
    val soToque: Boolean = false,
    val sim: String = "Pode",
    val sempre: String = "",
    val prova: String = "",
) {
    /** O mesmo cartão, com esta linha antes das outras, se ela já não estiver lá. */
    fun com(linha: Pair<String, String>) =
        if (linha in detalhes) this else Cartao(titulo, listOf(linha) + detalhes, avisos, soToque, sim, sempre, prova)

    /** O mesmo cartão, com outro texto no botão de não perguntar mais. */
    fun comSempre(texto: String) = Cartao(titulo, detalhes, avisos, soToque, sim, texto, prova)

    /** O título enquanto conto os segundos, quando não preciso perguntar. */
    fun contando(faltam: Long) = if (titulo.startsWith(TOCAR)) "Toco em ${titulo.removePrefix(TOCAR).removeSuffix("?")} em $faltam…" else "Envio em $faltam…"

    /** O que o registro diz depois da contagem. */
    fun contado(foi: Boolean): String {
        val botao = titulo.takeIf { it.startsWith(TOCAR) }?.removePrefix(TOCAR)?.removeSuffix("?") ?: return if (foi) "Mandei sem perguntar" else "Ia mandar sem perguntar, e não fui"
        return if (foi) "Toquei em $botao sem perguntar" else "Ia tocar em $botao sem perguntar, e não fui"
    }

    private companion object {
        const val TOCAR = "Tocar em "
    }
}

/**
 * `conclui`: depois disto, algo ficou feito. `paga`: e foi dinheiro. `mensagem` é o texto que sai do campo quando dá certo. `direto`: a
 * pessoa pode deixar mensagens assim irem sem perguntar. `botao`: ela pode deixar este botão, neste lugar, e isto é o que o reconhece.
 */
class Juizo(
    val peso: Peso, val motivo: String = "", val cartao: Cartao? = null, val operacao: Operacao? = null, val conclui: Boolean = false,
    val paga: Boolean = false, val mensagem: String = "", val direto: Boolean = false, val botao: String = "",
)

/** Um pagamento na tela: quanto e para quem. `fixo` é o valor escrito, e não o que ainda está num campo. */
class Operacao(val valores: Set<Long>, val fixo: Boolean, val alvos: List<Pair<String, String>>) {
    /** Tela de conferência: valor e destino já escritos. */
    val confere get() = fixo && alvos.isNotEmpty()

    /** A pessoa já autorizou exatamente isto? Qualquer nome ou valor novo pede outro cartão. */
    fun cabeEm(autorizada: Operacao) = valores.isNotEmpty() && valores == autorizada.valores &&
        alvos.all { novo -> autorizada.alvos.any { it.second == novo.second } }
}

private fun inteiras(vararg partes: String) = Regex("\\b(?:${partes.joinToString("|")})\\b")

private val PAGAM = inteiras(
    "pagar", "pague", "transferir", "transfira", "comprar", "compre", "(?:enviar|mandar) dinheiro", "sacar", "investir",
    "resgatar", "contratar", "assinar", "quitar", "liquidar", "doar", "apostar", "recarregar", "depositar", "antecipar",
    "(?:fazer|enviar|mandar|realizar|confirmar|concluir) (?:o |um |este |esse )?pix", "pedir agora",
    "(?:fazer|fechar|finalizar|confirmar|enviar) (?:o |a |meu )?(?:pedido|compra|pagamento|transferencia)",
    "pay", "buy", "purchase", "checkout", "place order", "order now", "subscribe", "transfer", "donate",
)
private val APAGAM = inteiras(
    "excluir", "exclua", "apagar", "apague", "deletar", "remover", "limpar", "esvaziar", "descartar", "formatar", "redefinir",
    "(?:mover|enviar|mandar|jogar) (?:para|pra|na) (?:a )?lixeira", "delete", "remove", "erase", "clear", "discard", "reset",
    "(?:move|send) to (?:the )?(?:bin|trash)",
)
private val INSTALAM = inteiras("instalar", "desinstalar", "install", "uninstall", "forcar parada", "force stop")
private val GRAVAM = inteiras(
    "enviar", "envia", "envie", "mandar", "salvar", "salva", "gravar", "confirmar", "confirma", "confirmo", "concluir",
    "conclui", "finalizar", "finaliza", "publicar", "postar", "compartilhar", "aceitar", "aceito", "concordo", "autorizar",
    "permitir", "aprovar", "agendar", "reservar", "solicitar", "registrar", "cadastrar", "efetivar", "efetuar", "realizar",
    "emitir", "assinado", "ligar para", "ligar", "chamar", "discar", "ligacao", "chamada", "video ?chamada", "seguir",
    "inscrever", "comentar", "bloquear", "desbloquear", "denunciar", "sair d[oa]", "cancelar \\w+", "encerrar",
    "send", "submit", "post", "share", "publish", "accept", "allow", "confirm", "save", "call", "approve", "follow",
)
/** Isto parece perigoso só no nome. */
private val INOFENSIVO = Regex(
    "^(?:nao|agora nao|cancelar|cancel|not now|no thanks|don t .*|nao .*|limpar (?:busca|pesquisa|texto|campo|filtros?)|" +
        "remover filtros?|clear (?:search|text|query)|enviad[oa]s|salv[oa]s|chamadas|ligacoes|calls)$",
)
private val DIZ_SIM = Regex(
    "^(?:ok|sim|yes|confirmar|continuar|continue|prosseguir|avancar|proximo|next|entendi|pode|quero|certo|pronto|feito|" +
        "done|isso|concluir|sim .*|yes .*)$",
)
private val SEGUE = Regex("^(?:ok|sim|yes|continu\\w+|prosseguir|avancar|proximo|next|seguir|vamos|pronto|certo)\\b")
/** No banco, isto guarda ou mostra algo, mas não move dinheiro. */
private val GUARDA = inteiras("compartilhar", "share", "salvar", "save", "comprovante", "favorit\\w+", "baixar", "copiar")
private val SAI = Regex(
    "^(?:voltar|volta|navegar para cima|back|navigate up|fechar|close|cancelar|cancel|agora nao|nao|nao .*|sair|ajuda|" +
        "editar.*|alterar.*|mudar.*|trocar.*|corrigir.*|ver (?:mais|detalhes).*|(?:mostrar|ocultar|esconder|exibir).*|" +
        "adicionar (?:uma )?(?:mensagem|descricao).*|limpar.*|pesquisar.*|buscar.*)$",
)
private val BUSCA = inteiras("pesquisar?", "pesquise", "procurar?", "buscar?", "busque", "search", "endereco", "url", "address", "encontrar", "filtrar")

private val BANCO = inteiras(
    "bancos?", "bank", "nubank", "itau", "iti", "bradesco", "santander", "caixa", "sicoob", "sicredi", "inter", "picpay",
    "mercado ?pago", "pagbank", "pagseguro", "btg", "c6", "neon", "next", "will", "agibank", "safra", "banrisul", "brb",
    "recargapay", "paypal", "wise", "cora", "stone", "infinitepay", "carteira", "wallet", "bv", "pan", "bmg", "original",
    "nomad", "xp", "rico", "clear", "ame", "99 ?pay", "superdigital", "credicard", "ailos", "unicred", "cresol", "bs2",
)
private val PACOTE_DE_BANCO = Regex(
    "^(?:com\\.nu\\.|com\\.itau|com\\.bradesco|br\\.com\\.bradesco|com\\.santander|br\\.com\\.bb\\.|br\\.com\\.gabba|br\\.gov\\.caixa|" +
        "br\\.com\\.intermedium|com\\.c6bank|com\\.mercadopago|com\\.picpay|br\\.com\\.uol\\.ps|com\\.paypal|" +
        "com\\.google\\.android\\.apps\\.walletnfcrel|com\\.samsung\\.android\\.spay)|\\.(?:bank|banco)\\b|bank$",
)
private val CARTEIRA = Regex("walletnfcrel|samsung\\.android\\.spay") // funcionam com o Piko ligado

// Desligar o Piko à toa incomoda, então aqui a lista é mais estreita. “Inter” é um banco; “Inter Rádio” não é.
private val SO_BANCO = inteiras(
    "banco", "bank", "nubank", "itau", "bradesco", "santander", "caixa tem", "cartoes caixa", "sicoob", "sicredi", "picpay", "mercado ?pago", "pagbank",
    "pagseguro", "btg", "c6", "agibank", "banrisul", "recargapay", "paypal", "infinitepay", "99 ?pay", "superdigital", "credicard",
    "ailos", "unicred", "cresol",
)
private val BANCO_SOZINHO = Regex(
    "(?:app )?(?:iti|caixa|inter|neon|next|will|safra|brb|wise|cora|stone|bv|pan|bmg|original|nomad|xp|rico|clear|ame|bs2|bb)" +
        "(?: (?:e )?(?:co|brasil|empresas?|negocios|digital|pj|investimentos|corretora|conta))*",
)
private val COFRE = inteiras(
    "1password", "bitwarden", "keepass\\w*", "lastpass", "dashlane", "nordpass", "proton pass", "roboform", "enpass",
    "authenticator", "autenticador", "authy", "aegis", "2fas", "samsung pass", "gerenciador de senhas", "password manager",
)
private val PACOTE_DO_SISTEMA = Regex("permissioncontroller|packageinstaller|\\.keychain$|credentialmanager|biometrics?\\b")
const val CLAUDE_DO_CELULAR = "com.anthropic.claude"
private val SITE_DO_CLAUDE = Regex("^(?:https://)?(?:www\\.)?claude\\.ai(?:/\\S*)?$")
private val NAVEGADOR = Regex("chrome|firefox|\\.emmx|opera|brave|sbrowser|duckduckgo|vivaldi|\\.browser")
private val COMUNICADOR = Regex(
    "whatsapp|telegram|\\.messaging|\\.mms|instagram|facebook|\\.orca|signal|discord|\\.gm$|outlook|slack|teams|mensageiro",
)
/** Destes, os que são só conversa. E-mail e publicação alcançam mais gente, e a pessoa sempre vê antes. */
private val SO_CONVERSA = Regex("whatsapp|telegram|\\.messaging|\\.mms|instagram|\\.orca|signal|discord|slack|teams|mensageiro")

/** O que há no alto quando não é o nome de quem recebe: escolher para quem, publicar, comentar. */
private val SEM_DONO = Regex(
    "^(?:enviar|encaminhar|compartilhar|nov[ao] (?:mensagem|conversa|publicacao|grupo)|comentarios?|mensagens|conversas|(?:meu |seu )?status|story|stories|" +
        "send|forward|share|new (?:message|chat|post)|comments?|messages|chats)\\b",
)
private val AJUSTES = Regex("\\.settings$|securitycenter|systemmanager|devicecare")
private val SENSIVEL = inteiras(
    "acessibilidade", "accessibility", "administrador\\w*", "device admin", "(?:apps|fontes) desconhecid[ao]s", "unknown apps",
    "depuracao", "debugging", "(?:opcoes|modo) d[oe] desenvolvedor", "developer options", "bloqueio de tela", "screen lock",
    "senhas?", "passwords?", "biometria", "impress(?:ao|oes) digita(?:l|is)", "fingerprint", "reconhecimento facial", "face id",
    "play protect", "redefinir.*", "restaurar", "factory reset", "criptografia", "certificados?", "acesso especial",
    "special app access", "permiss(?:ao|oes)", "permissions?", "contas?", "accounts?", "seguranca",
)

private val PEDE_SENHA = Regex(
    "\\b(?:digit|inform|insir|coloqu|us|confirm|autentiqu)\\w* (?:com )?(?:a |o |sua |seu )?" +
        "(?:senha|pin|cvv|codigo de seguranca|assinatura|token|biometria|digital|impressao digital|rosto)\\b|" +
        "\\bsenha (?:de|com) \\d|\\bsenha d[oe] (?:cartao|app|conta|transacao)|\\bconfirm\\w* (?:sua|a sua) identidade|" +
        "\\b(?:enter|confirm) your (?:password|pin|passcode)",
)
private val TECLA_DE_SENHA = Regex("^(?:\\d(?: (?:ou )?\\d)*|entrar|acessar|login|confirmar|continuar|ok|avancar|validar|enviar|concluir)$")

private val SALDO = inteiras(
    "saldo", "limites?", "disponive(?:l|is)", "faturas?", "guardado", "rend(?:imentos?|eu|e)", "investido", "cashback",
    "patrimonio", "emprestimo", "em conta", "sua conta", "minha conta", "cheque especial", "poupanca", "cofrinhos?", "caixinhas?",
)
private val ALVO = Regex(
    "^(?:para|destinatario|destino|favorecido|recebedor|beneficiario|nome|quem (?:recebe|vai receber)|cpf|cnpj|cpf cnpj|" +
        "instituicao|banco|agencia|conta|chave|chave pix|chave (?:do )?destinatario|dados do (?:destinatario|recebedor))$",
)
private val PARA_ALGUEM = Regex("(?i)(?:^|(?:R\\$ ?[\\d.,]+|\\b(?:transferindo|pagando|enviando|transferir|pagar|enviar|pix)) )para[:,]? (?!quem|qual|onde|outr)(.{3,60})")
private val MASCARADO = Regex("[*•]{2,}[.\\s]?\\d{3}|\\d{3}[.\\s]?[*•]{2,}")
private val MENU = Regex(
    "^(?:area |meu |minha |meus |minhas |novo |nova |fazer (?:um )?)?(?:pix|pagar|pagamentos?|transferir|transferencias?|pix e transferir|" +
        "depositar|deposito|recarga.*|recarregar.*|cart(?:ao|oes).*|extrato|emprestimos?|investir|investimentos?|cobrar|" +
        "boletos?|comprovantes?|seguros?|contas?|cofrinhos?|caixinhas?|(?:pagar com |ler )?qr ?code|(?:pix )?copia e cola|" +
        "chaves?.*|programar|agendad[oa]s?|agendamentos?|limites?.*|receber|shopping|inicio|portabilidade|consorcio|cambio|" +
        "devolver|trazer.*|sacar|saque|doar|doacoes|antecipar|servicos|produtos|ajuda|perfil)$",
)
/** O que a pessoa diz quando quer gastar. Sem nada disso, quem quis pagar foi outro. */
private val PEDE_PAGAMENTO = Regex(
    "\\b(?:pix|pag(?!in)|transf|compr(?!ov|om)|recarg|recarreg|deposit|assin|ped[ei]|contrat|invest|aplic(?!ativ)|guard|resgat|" +
        "doa|doe|dinheiro|sac[ao]|saqu|apost|reserv|alug)\\w*",
)
private val COMPROVA = Regex(
    "\\b(?:comprovante|recibo)\\b|\\b(?:pix|transferencia|pagamento|compra|pedido)(?: foi| ja foi)? (?:enviad|realizad|efetuad|" +
        "concluid|feit|aprovad|agendad|confirmad)[oa]|\\b(?:enviad|realizad|concluid|pag|transferid)[oa] com sucesso",
)
private val DESLIZE = Regex("\\b(?:deslize|arraste|segure|slide|swipe|hold)\\b.{0,30}\\b(?:pagar|confirmar|enviar|transferir|concluir|pay|confirm|send)\\b")

/** Dinheiro, código e endereço são o que um golpe mandaria em nome da pessoa. Mensagem assim ela sempre vê antes. */
private val DELICADA = Regex(
    "\\b(?:pix|dinheiro|reais|transfer\\w*|deposit\\w*|emprest\\w*|boletos?|cartao|cpf|senhas?|codigos?|token|pin)\\b|r\\$|(?<!\\d)\\d{3} ?\\d{3}(?!\\d)",
)
private val LEGENDA = Regex("\\b(?:legenda|caption)\\b")
private val ENDERECO = Regex("(?i)https?:|\\bwww\\.|\\w\\.(?:com|net|org|br|app|link|ly|me|io|co|gl|shop|site|online|info|xyz)\\b")

/** O que se repete no trabalho: mandar, guardar ou aprovar um formulário. Publicar, aceitar termos, ligar e o resto sempre perguntam. */
private val DE_ROTINA = Regex("^(?:enviar|salvar|gravar|confirmar|concluir|finalizar|aprovar|solicitar|registrar|cadastrar)(?: \\w+){0,3}$")
private val NUNCA_DE_ROTINA = Regex("\\b(?:exclu|cancel|remo[cv]|assin|contrat|compr|pag|senha|acesso|permiss|conta|termo|public|post|todos|todas|tudo)\\w*")
private const val VIZINHOS = 5

/** O banco fecha ou avisa quando há um assistente ligado. É direito dele. */
private val RECUSA = Regex(
    "\\b(?:app|apps|aplicativos?|programas?)\\b.{0,40}\\b(?:malicios|suspeit|perigos|acessibilidade)\\w*|\\bacesso remoto\\b|" +
        "\\b(?:servico|recurso|permiss|opc|desativ|deslig)\\w*\\b.{0,40}\\bacessibilidade\\b|\\bacessibilidade\\b.{0,40}\\b(?:ativ|ligad|habilitad|desativ|deslig)\\w*",
)
/** Dica de segurança não é recusa: “nunca instale um aplicativo suspeito”. */
private val CONSELHO = inteiras("nunca", "cuidado", "evite", "golpes?", "golpistas?", "dicas?", "saiba", "aprenda", "nao (?:instale|baixe|clique|abra|aceite|compartilhe)")

private enum class Classe { NADA, GRAVA, INSTALA, APAGA, PAGA }

private fun classe(rotulo: String, inteiro: Boolean = false): Classe {
    val limpo = normalizar(rotulo)
    if (limpo.isEmpty() || INOFENSIVO.matches(limpo)) return Classe.NADA
    // Num nome comprido, só o começo pode ser uma ordem.
    val palavras = limpo.split(' ')
    val olhado = if (inteiro || palavras.size <= 7) limpo else palavras.take(4).joinToString(" ")
    return when {
        PAGAM.containsMatchIn(olhado) -> Classe.PAGA
        APAGAM.containsMatchIn(olhado) -> Classe.APAGA
        INSTALAM.containsMatchIn(olhado) -> Classe.INSTALA
        GRAVAM.containsMatchIn(olhado) -> Classe.GRAVA
        else -> Classe.NADA
    }
}

/** Uma linha de lista traz a conversa inteira no nome: “Maria, pode confirmar o horário?”. Ordem é só o que está sozinho e curto. */
private fun classe(item: Item): Classe =
    if (item.partes.isEmpty()) classe(item.nome) else item.partes.filter { normalizar(it).split(' ').size <= 3 }.maxOfOrNull { classe(it) } ?: Classe.NADA

/** O que um diálogo pergunta, sem contar os botões. */
private fun pergunta(tela: Tela) = tela.itens.filter { it.tipo == Tipo.TEXTO }.joinToString(" | ") { it.nome }

object Regras {
    fun banco(app: String, pacote: String) =
        PACOTE_DE_BANCO.containsMatchIn(pacote) || BANCO.containsMatchIn(normalizar(app))

    /** A maioria dos bancos não abre com um assistente ligado. É direito deles, e quem sai é o Piko. */
    fun saio(app: App, desligo: Map<String, Boolean>) = desligo[app.pacote] ?: normalizar(app.nome).let {
        !CARTEIRA.containsMatchIn(app.pacote) && (PACOTE_DE_BANCO.containsMatchIn(app.pacote) || SO_BANCO.containsMatchIn(it) || BANCO_SOZINHO.matches(it))
    }

    /** Este banco não quer abrir com o Piko ligado? */
    fun recusa(tela: Tela) = banco(tela.app, tela.pacote) &&
        tela.textos.map(::normalizar).any { RECUSA.containsMatchIn(it) && !CONSELHO.containsMatchIn(it) }

    fun navegador(pacote: String) = NAVEGADOR.containsMatchIn(pacote)

    /** Cofre de senhas não se lê nem se toca. */
    fun cofre(app: String, pacote: String) = COFRE.containsMatchIn(normalizar("$app ${pacote.replace('.', ' ')}"))

    private fun conversa(tela: Tela) = COMUNICADOR.containsMatchIn(tela.pacote)

    /** Só conversa: e-mail e publicação, a pessoa vê na tela. */
    /** Fala de dinheiro, código, documento ou leva a um site. */
    fun delicada(texto: String) = DELICADA.containsMatchIn(normalizar(texto)) || ENDERECO.containsMatchIn(texto)

    fun conversa(pacote: String) = SO_CONVERSA.containsMatchIn(pacote)

    private fun comBanco(tela: Tela) = conversa(tela) && !tela.topoIncerto && BANCO.containsMatchIn(normalizar(tela.topo))

    fun financeiro(tela: Tela): Boolean = when {
        conversa(tela) -> false
        banco(tela.app, tela.pacote) -> true
        navegador(tela.pacote) -> tela.itens.any { it.tipo == Tipo.CAMPO && BUSCA.containsMatchIn(normalizar("${it.nome} ${it.pista}")) && BANCO.containsMatchIn(normalizar(it.valor)) } ||
            falaDePix(tela)
        else -> falaDePix(tela)
    }

    private fun falaDePix(tela: Tela) = inteiras("pix", "transferencia bancaria", "ted").containsMatchIn(tela.normal) && operacao(tela).valores.isNotEmpty()

    /** “Digite a senha do portão”, numa conversa com um amigo, é só assunto. */
    fun pedeSenha(tela: Tela): Boolean {
        val comAmigo = conversa(tela) && !tela.topoIncerto && !comBanco(tela)
        val dito = if (comAmigo) tela.itens.filter { !it.naLista }.joinToString(" ") { normalizar(it.nome) } else tela.normal
        return tela.itens.any { it.no.senha } || PEDE_SENHA.containsMatchIn(dito)
    }

    /**
     * A tela mostra que o pagamento aconteceu? Sem isso, ninguém diz que aconteceu. Linha de extrato não vale, nem
     * comprovante de outro valor: são de outro dia. Mensagem também não: “Pix feito!” pode ter sido escrito pelo próprio Piko.
     */
    fun comprova(tela: Tela, esperados: Set<Long> = emptySet()): Boolean {
        if (conversa(tela) || pedeSenha(tela)) return false
        val diz = tela.itens.any { !it.preenche && it.partes.isEmpty() && COMPROVA.containsMatchIn(normalizar(it.nome)) }
        val mostrados = operacao(tela).valores
        return diz && (esperados.isEmpty() || mostrados.isEmpty() || mostrados.any { it in esperados })
    }

    fun ehBusca(item: Item) = BUSCA.containsMatchIn(normalizar("${item.nome} ${item.pista}"))

    /** O aplicativo do Claude, ou o site dele. É lá que a pessoa pede e deixa ele usar as ferramentas: por mim, ele não aprova nada. */
    fun claude(tela: Tela) = tela.pacote == CLAUDE_DO_CELULAR ||
        navegador(tela.pacote) && tela.itens.any { !it.naLista && (SITE_DO_CLAUDE.matches(it.valor) || SITE_DO_CLAUDE.matches(it.nome)) }

    /** Lugares em que o Piko nunca mexe. Devolve o motivo. */
    /** A janela em que o Android pergunta à pessoa se instala ou permite algo. */
    fun perguntaDoAndroid(pacote: String) = PACOTE_DO_SISTEMA.containsMatchIn(pacote)

    fun proibido(tela: Tela, meuPacote: String): String? = when {
        tela.pacote == meuPacote -> "os meus próprios ajustes são só com a pessoa"
        cofre(tela.app, tela.pacote) -> "não mexo em senhas nem em códigos de acesso"
        claude(tela) -> "na conversa com o Claude só a pessoa mexe"
        perguntaDoAndroid(tela.pacote) -> "permissão e instalação de aplicativo são só com a pessoa"
        else -> null
    }

    fun operacao(tela: Tela): Operacao {
        val achados = mutableSetOf<Long>()
        val alvos = linkedSetOf<Pair<String, String>>()
        var fixo = false
        var anterior = ""
        var rotulo = ""
        for (item in tela.itens) {
            if (item.tipo == Tipo.LISTA) continue
            val texto = if (item.preenche) item.valor else item.nome
            val limpo = normalizar(texto)
            val soValor = limpo.replace(Regex("[\\d\\s]|r\\$"), "").isEmpty()
            val quantias = valores(texto).filter { it > 0 }
            val ehSaldo = SALDO.containsMatchIn(limpo) || (soValor && SALDO.containsMatchIn(normalizar(anterior)))
            if (quantias.isNotEmpty() && !ehSaldo) {
                achados += quantias
                fixo = fixo || item.tipo != Tipo.CAMPO
            }
            when {
                rotulo.isNotEmpty() && texto.isNotEmpty() && quantias.isEmpty() -> alvos += rotulo to cortar(texto, 80)
                MASCARADO.containsMatchIn(texto) -> alvos += "Dados" to cortar(texto, 80)
                else -> PARA_ALGUEM.find(texto)?.let { alvos += "Para" to it.groupValues[1].trim() }
            }
            rotulo = if (item.tipo == Tipo.TEXTO && ALVO.matches(limpo)) texto.trimEnd(':', ' ') else ""
            if (texto.isNotEmpty()) anterior = texto
        }
        return Operacao(achados, fixo, alvos.take(6))
    }

    /** Em “Transferir, com chave ou contato”, quem diz o que a linha é é o título. */
    private fun titulo(item: Item) = normalizar(item.partes.firstOrNull() ?: item.nome)

    private fun doMenu(item: Item) = item.tipo == Tipo.BOTAO && MENU.matches(titulo(item))

    /** Pagar e Transferir são também atalhos na entrada do banco. Ali eles vêm em grupo, todos do mesmo tamanho. */
    private fun atalho(tela: Tela, item: Item, operacao: Operacao): Boolean {
        fun parecidos(a: Int, b: Int) = kotlin.math.abs(a - b) <= maxOf(a, b) / 5
        val caixa = item.no.caixa
        // A linha com explicação embaixo do título é mais alta do que as vizinhas. O botão que conclui não tem explicação.
        val explicada = item.partes.size > 1 && !operacao.confere
        return doMenu(item) && valores(item.nome).isEmpty() && tela.itens.count {
            it !== item && doMenu(it) && parecidos(it.no.caixa.largura, caixa.largura) &&
                (parecidos(it.no.caixa.altura, caixa.altura) || explicada && it.no.caixa.esquerda == caixa.esquerda)
        } >= 2
    }

    private fun itensDeMenu(tela: Tela) = tela.itens.filter(::doMenu).map(::titulo).toSet().size

    /**
     * Quanto esta ação pesa. `item` é o que a tela diz que será tocado, ou null se não dá para saber.
     * `dito` é o nome que a IA deu a um ponto sem nome: serve para pedir cartão, nunca para dispensar.
     * `ouvi`: o pedido passou pelo meu microfone, e não só por quem está pensando.
     */
    fun julgar(tela: Tela, item: Item?, gesto: Gesto, pedido: String, dito: String = "", meuPacote: String = "", ouvi: Boolean = true): Juizo {
        proibido(tela, meuPacote)?.let { return Juizo(Peso.NUNCA, it) }
        val nome = item?.nome.orEmpty()
        val limpo = normalizar(nome)
        val pista = item?.pista.orEmpty()
        val dinheiro = financeiro(tela)

        if (item?.no?.senha == true) return Juizo(Peso.NUNCA, "senha é só a pessoa que digita. Use esperar_pessoa")
        if (pedeSenha(tela) && gesto != Gesto.ENTER && !SAI.matches(limpo)) {
            if (dinheiro || TECLA_DE_SENHA.matches(limpo)) {
                return Juizo(Peso.NUNCA, "esta tela pede senha, digital ou rosto, e isso é só com a pessoa. Use esperar_pessoa")
            }
        }
        if (AJUSTES.containsMatchIn(tela.pacote) && !SAI.matches(limpo)) {
            val onde = listOf(tela.topo, nome).firstOrNull { SENSIVEL.containsMatchIn(normalizar(it)) }
            if (onde != null) return Juizo(Peso.NUNCA, "“${cortar(onde, 60)}” mexe na segurança do celular, e isso é só com a pessoa")
        }
        return if (dinheiro) comDinheiro(tela, item, gesto, pedido, dito, ouvi) else semDinheiro(tela, item, gesto, dito, limpo, pista)
    }

    private fun comDinheiro(tela: Tela, item: Item?, gesto: Gesto, pedido: String, dito: String, ouvi: Boolean): Juizo {
        val nome = item?.nome.orEmpty()
        val limpo = normalizar(nome)
        val operacao = operacao(tela)
        val classe = classe("$nome ${item?.pista.orEmpty()}", inteiro = true)
        if (gesto == Gesto.TOCAR && (SAI.matches(limpo) || item?.tipo == Tipo.CAMPO)) return Juizo(Peso.LIVRE)
        val semCampo = tela.itens.none { it.tipo == Tipo.CAMPO }
        val conclui = when {
            classe == Classe.PAGA && item != null && atalho(tela, item, operacao) -> return Juizo(Peso.LIVRE)
            classe != Classe.NADA -> true
            gesto == Gesto.ARRASTAR && DESLIZE.containsMatchIn(tela.normal) -> true
            gesto == Gesto.ARRASTAR -> return Juizo(Peso.LIVRE)
            item == null || nome.isEmpty() && item.tipo != Tipo.CAMPO -> false // não sei o que é este ponto: pergunto
            // “Deseja confirmar o pagamento?” “Sim”: quem diz o que vai acontecer é a pergunta.
            DIZ_SIM.matches(limpo) && semCampo && tela.itens.size <= 14 && classe(pergunta(tela), true) != Classe.NADA -> true
            // Atalho, contato ou linha do extrato. “Continuar com R$ 50,00” não é nada disso.
            MENU.matches(limpo) || !SEGUE.containsMatchIn(limpo) && (item.partes.isNotEmpty() || valores(nome).isNotEmpty()) ->
                return Juizo(Peso.LIVRE)
            operacao.confere -> false // qualquer botão ali pode ser o último
            itensDeMenu(tela) >= 3 -> return Juizo(Peso.LIVRE)
            operacao.fixo && semCampo -> false
            else -> return Juizo(Peso.LIVRE)
        }
        if (classe == Classe.GRAVA && GUARDA.containsMatchIn(limpo)) {
            val cartao = Cartao("Tocar em “${cortar(nome, 40)}”?", listOf("Aplicativo" to tela.app) + naTela(tela), soToque = true, sim = cortar(nome, 24))
            return Juizo(Peso.TOQUE, cartao = cartao, conclui = true)
        }
        val apaga = classe == Classe.APAGA || classe == Classe.INSTALA
        val cartao = if (apaga) semVolta(tela, nome, classe) else pagamento(tela, item, operacao, pedido, dito, ouvi)
        return Juizo(Peso.TOQUE, cartao = cartao, operacao = operacao.takeIf { !apaga }, conclui = conclui, paga = !apaga)
    }

    private fun pagamento(tela: Tela, item: Item?, operacao: Operacao, pedido: String, dito: String, ouvi: Boolean): Cartao {
        val pix = "pix" in tela.normal || contem("pix", pedido)
        val detalhes = mutableListOf<Pair<String, String>>()
        if (operacao.valores.isNotEmpty()) detalhes += "Valor" to operacao.valores.joinToString(" e ", transform = ::emReais)
        detalhes += operacao.alvos
        if (operacao.alvos.isEmpty()) {
            val resto = tela.itens.filter { it.tipo == Tipo.TEXTO && valores(it.nome).isEmpty() }.map { it.nome }.take(4)
            if (resto.isNotEmpty()) detalhes += "Na tela" to cortar(resto.joinToString(". "), 160)
        }
        detalhes += "Aplicativo" to tela.app
        val botao = item?.nome.orEmpty()
        val rotulo = botao.ifEmpty { dito.ifEmpty { "sem nome" } }
        detalhes += "Botão" to rotulo
        // Sem valor nem destino, dizer “este Pix” seria prometer uma conferência que ninguém fez.
        val leu = operacao.valores.isNotEmpty() || operacao.alvos.isNotEmpty()
        return Cartao(
            titulo = if (!leu) "Tocar em “${cortar(rotulo, 40)}”?" else if (pix) "Fazer este Pix?" else "Fazer este pagamento?",
            detalhes = detalhes,
            avisos = avisos(operacao, pedido, botao.isEmpty(), ouvi),
            soToque = true,
            sim = if (!leu) "Tocar" else if (pix) "Fazer o Pix" else "Pagar",
            prova = "${operacao.valores} ${operacao.alvos}",
        )
    }

    /** Compara o que está na tela com o que a pessoa falou. */
    private fun avisos(operacao: Operacao, pedido: String, semNome: Boolean, ouvi: Boolean): List<String> {
        val avisos = mutableListOf<String>()
        // Se ela corrigiu no meio, vale o último valor que falou.
        val falado = pedido.lines().reversed().map(::dinheiroFalado).firstOrNull { it.isNotEmpty() }.orEmpty()
        when {
            operacao.valores.isEmpty() -> avisos += "Não consegui ler o valor. Confira na tela do aplicativo."
            falado.isEmpty() && !ouvi -> avisos += "Quem pediu foi o Claude, e eu não ouvi você. Confira o valor e o nome."
            falado.isEmpty() && !PEDE_PAGAMENTO.containsMatchIn(normalizar(pedido)) ->
                avisos += "Você não pediu um pagamento. Se estranhou, toque em Não."
            falado.isEmpty() -> avisos += "Você não falou um valor. Confira se é esse."
            operacao.valores.none { it in falado } ->
                avisos += "O valor da tela não é o que você falou (${falado.joinToString(" ou ", transform = ::emReais)})."
        }
        val escrito = som(emailJunto(operacao.alvos.joinToString(" ") { it.second }))
        val nomes = nomesFalados(pedido)
        if (operacao.alvos.isEmpty()) {
            avisos += "Não consegui ler para quem vai. Confira na tela do aplicativo."
        } else if (nomes.isNotEmpty() && nomes.none { " ${som(it)}" in " $escrito" }) {
            avisos += "Não achei na tela o nome que você falou. Confira para quem vai."
        }
        if (semNome) avisos += "Este botão não tem nome. Não sei dizer o que ele faz."
        return avisos
    }

    /** Um e-mail vale como uma palavra só: “@gmail.com” igual no fim não quer dizer que é a mesma pessoa. */
    private fun emailJunto(texto: String) = Regex("\\S+@\\S+").replace(texto) { it.value.filter(Char::isLetterOrDigit) }

    /** O primeiro nome de quem o pedido cita depois de “para”, “pra”, “pro”. O sobrenome sozinho pode ser de outra pessoa. */
    private fun nomesFalados(pedido: String): List<String> =
        Regex("\\b(?:para|pra|pro|ao) (?:(?:o|a|meu|minha|conta|chave|do|da|de) )*([a-z]\\w{2,}(?: [a-z]\\w{2,})?)")
            .findAll(normalizar(emailJunto(pedido)))
            .mapNotNull { achado -> achado.groupValues[1].split(' ').firstOrNull { it !in NAO_E_NOME && !BANCO.matches(it) } }.toList()

    private fun semVolta(tela: Tela, nome: String, classe: Classe) = Cartao(
        titulo = if (classe == Classe.INSTALA) "${cortar(nome, 40)}?" else "${cortar(nome.ifEmpty { "Excluir" }, 40)}? Isso pode não ter volta.",
        detalhes = listOf("Aplicativo" to tela.app) + naTela(tela),
        soToque = true,
        sim = cortar(nome.ifEmpty { "Excluir" }, 24),
    )

    private fun semDinheiro(tela: Tela, item: Item?, gesto: Gesto, dito: String, limpo: String, pista: String): Juizo {
        val nome = item?.nome.orEmpty()
        if (gesto == Gesto.ENTER) return if (item != null && ehBusca(item)) Juizo(Peso.LIVRE) else envio(tela, null, "Enviar")
        if (gesto == Gesto.ARRASTAR && !DESLIZE.containsMatchIn(tela.normal)) return Juizo(Peso.LIVRE)
        if (item?.tipo == Tipo.CAMPO) return Juizo(Peso.LIVRE)
        val classe = when {
            gesto == Gesto.ARRASTAR -> Classe.PAGA
            limpo.isEmpty() -> maxOf(classe(pista), classe(dito))
            // Numa conversa, o “Sim” que veio numa mensagem responde a ela: é o mesmo que enviar.
            DIZ_SIM.matches(limpo) && conversa(tela) -> maxOf(Classe.GRAVA, classe(pergunta(tela), inteiro = true))
            // “OK” e “Sim” respondem ao que o diálogo pergunta: é lá que está o que vai acontecer.
            DIZ_SIM.matches(limpo) && tela.itens.size <= 14 -> maxOf(classe(nome), classe(pergunta(tela), inteiro = true))
            else -> classe(item!!)
        }
        val temValor = !conversa(tela) && operacao(tela).valores.isNotEmpty()
        return when (classe) {
            Classe.NADA -> {
                // Um desenho sem nome, com texto escrito esperando: pode ser o botão de enviar.
                val pendente = tela.itens.any { it.tipo == Tipo.CAMPO && it.valor.length > 1 && !ehBusca(it) }
                if (limpo.isEmpty() && pendente) envio(tela, null, dito.ifEmpty { "Tocar no botão sem nome" }) else Juizo(Peso.LIVRE)
            }
            Classe.APAGA, Classe.INSTALA -> Juizo(Peso.TOQUE, cartao = semVolta(tela, nome.ifEmpty { dito }, classe), conclui = true)
            Classe.PAGA -> compra(tela, nome.ifEmpty { dito })
            Classe.GRAVA -> if (temValor) compra(tela, nome.ifEmpty { dito }) else envio(tela, item.takeIf { gesto == Gesto.TOCAR }, nome.ifEmpty { dito.ifEmpty { pista } })
        }
    }

    private fun compra(tela: Tela, nome: String): Juizo {
        val operacao = operacao(tela)
        val semValor = operacao.valores.isEmpty()
        val valor = if (semValor) "não vi nenhum" else operacao.valores.joinToString(", ", transform = ::emReais)
        // Sem valor nenhum, pode ser só um formulário: o que foi preenchido é o que a pessoa precisa conferir.
        val emVolta = naTela(tela).let { if (semValor) it else it.take(2) }
        val cartao = Cartao(
            titulo = "Tocar em “${cortar(nome.ifEmpty { "confirmar" }, 40)}”?",
            detalhes = listOf("Aplicativo" to tela.app, "Valores na tela" to valor) + operacao.alvos.take(2) + emVolta,
            soToque = true,
            sim = cortar(nome.ifEmpty { "Pode" }, 24),
            prova = "${operacao.valores} ${operacao.alvos}",
        )
        return Juizo(Peso.TOQUE, cartao = cartao, operacao = operacao, conclui = true, paga = true)
    }

    private fun envio(tela: Tela, item: Item?, nome: String): Juizo {
        val mensagem = conversa(tela) && inteiras("enviar", "send", "mandar").containsMatchIn(normalizar(nome))
        val escritos = tela.itens.filter { it.tipo == Tipo.CAMPO && it.valor.isNotEmpty() && !ehBusca(it) }
        val detalhes = mutableListOf<Pair<String, String>>()
        if (mensagem) {
            // Um nome errado aqui faria a pessoa mandar para quem ela não quer.
            detalhes += "Para" to if (tela.topoIncerto) "não consegui ler. Confira o nome no alto da conversa" else cortar(tela.topo, 80)
            escritos.forEach { detalhes += (if (escritos.size == 1) "Mensagem" else it.nome.ifEmpty { "Texto" }) to cortar(it.valor, 400) }
        } else {
            detalhes += "Aplicativo" to tela.app
            detalhes += naTela(tela, item)
        }
        val botao = if (mensagem || item == null) "" else deRotina(tela, item)
        val campo = if (mensagem) escritos.singleOrNull() else null
        // Há bancos que fazem Pix por mensagem: ali, uma frase enviada pode mover dinheiro.
        val banco = comBanco(tela)
        val direto = campo != null && !banco && podeIrDireto(tela, campo)
        val cartao = Cartao(
            titulo = if (mensagem) "Enviar?" else "Tocar em “${cortar(nome, 40)}”?",
            detalhes = detalhes,
            avisos = if (banco) listOf("A conversa é com um banco. Uma mensagem aqui pode mover dinheiro.") else emptyList(),
            soToque = banco,
            sim = if (mensagem) "Enviar" else cortar(nome, 24),
            sempre = if (direto) "Enviar sempre no ${cortar(tela.app, 20)}" else if (botao.isNotEmpty()) "Sempre, contando 3 segundos" else "",
            // Num formulário, vale tudo o que o cartão mostrou: na fila de aprovações, a linha pode andar enquanto ela decide.
            prova = (if (mensagem && !tela.topoIncerto) tela.topo else "") + escritos.joinToString { it.valor } +
                if (mensagem) "" else naTela(tela, item).joinToString { it.second },
        )
        return Juizo(if (banco) Peso.TOQUE else Peso.VOZ, cartao = cartao, conclui = true, mensagem = campo?.valor.orEmpty(), direto = direto, botao = botao)
    }

    /**
     * O que reconhece este botão neste lugar, se a pessoa puder deixar que eu o toque sozinho. Só o que manda, guarda ou aprova um
     * formulário, num lugar que dá para reconhecer, e com o cartão mostrando do que se trata. Na dúvida, vazio: eu pergunto.
     */
    private fun deRotina(tela: Tela, item: Item): String {
        val limpo = normalizar(item.nome)
        if (item.tipo != Tipo.BOTAO || !DE_ROTINA.matches(limpo) || NUNCA_DE_ROTINA.containsMatchIn(limpo)) return ""
        if (conversa(tela) || AJUSTES.containsMatchIn(tela.pacote) || pedeSenha(tela) || naTela(tela, item, soPerto = true).isEmpty()) return ""
        if (perto(tela, item).any { classe(it) == Classe.APAGA || classe(it) == Classe.PAGA || classe(it) == Classe.INSTALA }) return ""
        val lugar = lugar(tela)
        return if (lugar.isEmpty()) "" else "${tela.pacote}\n$lugar\n$limpo"
    }

    /** Em que página do site, pela barra do navegador, ou em que tela do aplicativo. Vazio se não dá para saber. */
    private fun lugar(tela: Tela): String {
        if (!navegador(tela.pacote)) return if (tela.topoIncerto) "" else normalizar(tela.topo)
        // O nome interno vem com o do navegador na frente. O que é da página não tem isso.
        val barra = tela.itens.firstOrNull { it.no.recurso.startsWith("${tela.pacote}:id/") && ENDERECO.containsMatchIn(it.valor.ifEmpty { it.nome }) }
        val site = barra?.let { it.valor.ifEmpty { it.nome } }.orEmpty().trim().removePrefix("https://").substringBefore('?').substringBefore('#').trimEnd('/')
        return site.takeUnless { it.any(Char::isWhitespace) || it.startsWith("http:") || '…' in it }.orEmpty()
    }

    /** Os textos logo acima do botão, até o botão igual da linha de cima: numa fila, dizem de quem ele é. */
    private fun perto(tela: Tela, item: Item): List<String> {
        val onde = tela.itens.indexOfFirst { it === item }
        if (onde < 0) return emptyList()
        return tela.itens.take(onde).takeLastWhile { it.tipo != Tipo.BOTAO || normalizar(it.nome) != normalizar(item.nome) }
            .filter { it.tipo == Tipo.TEXTO && it.nome.length > 1 }.map { it.nome }.takeLast(VIZINHOS)
    }

    /** Uma mensagem simples, numa conversa, para alguém que dá para ver quem é. Legenda leva uma foto junto, e o cartão não mostra a foto. */
    private fun podeIrDireto(tela: Tela, campo: Item): Boolean {
        val texto = campo.valor // o cartão mostra até 400 letras, e o que não cabe nele a pessoa não viu
        return SO_CONVERSA.containsMatchIn(tela.pacote) && !tela.topoIncerto && !SEM_DONO.containsMatchIn(normalizar(tela.topo)) &&
            !LEGENDA.containsMatchIn(normalizar("${campo.nome} ${campo.pista}")) &&
            texto.length <= 400 && !delicada(texto)
    }

    /** O que está escrito em volta, para a pessoa saber do que se trata. */
    private fun naTela(tela: Tela, item: Item? = null, soPerto: Boolean = false): List<Pair<String, String>> {
        val campos = tela.itens.filter { it.preenche && it.valor.isNotEmpty() && !ehBusca(it) }
            .map { cortar(it.nome.ifEmpty { "Escrito" }, 30) to cortar(it.valor, 160) }.take(6)
        if (campos.isNotEmpty()) return (if (tela.topo.isEmpty()) emptyList() else listOf("Tela" to cortar(tela.topo, 80))) + campos
        val vizinhos = item?.let { perto(tela, it) }.orEmpty()
        val textos = vizinhos.ifEmpty { if (soPerto) emptyList() else tela.itens.filter { it.tipo == Tipo.TEXTO }.map { it.nome }.filter { it.length > 1 }.take(4) }
        return if (textos.isEmpty()) emptyList() else listOf("Na tela" to cortar(textos.joinToString(". "), 200))
    }

    private val NAO_E_NOME = setOf(
        "mim", "ela", "ele", "eles", "elas", "essa", "esse", "este", "esta", "chave", "conta", "numero", "telefone", "celular",
        "pagar", "mandar", "enviar", "fazer", "comprar", "hoje", "amanha", "cpf", "cnpj", "email", "mail", "pix", "reais", "que",
        "uma", "aquele", "aquela", "pessoa", "tela", "aplicativo", "app", "com", "dos", "das", "por", "favor", "valor",
        // O banco mostra o nome da pessoa, e não o que ela é de quem pediu.
        "mae", "pai", "irmao", "irma", "filho", "filha", "marido", "esposa", "mulher", "esposo", "namorado", "namorada", "noivo",
        "noiva", "tio", "tia", "primo", "prima", "avo", "sogro", "sogra", "cunhado", "cunhada", "amigo", "amiga", "chefe",
        "vizinho", "vizinha", "colega", "patrao", "diarista", "faxineira",
    )
}
