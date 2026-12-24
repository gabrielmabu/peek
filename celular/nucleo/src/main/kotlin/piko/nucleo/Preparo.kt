package piko.nucleo

/** O que falta para o celular ficar pronto para o Piko. A pessoa vê uma destas de cada vez. */
enum class Falta { OPCOES, DEPURACAO, PAREAR, LIGAR, NADA }

/**
 * O próximo passo da preparação. `liberada` é a liberação que deixa o Piko se ligar sozinho, e que se faz uma vez só. Quem `pulou` essa parte
 * só liga o Piko pelo caminho comum. O que já está feito, ou não vale neste celular, não aparece.
 */
fun oQueFalta(liberada: Boolean, ligado: Boolean, opcoes: Boolean, depuracao: Boolean, xiaomi: Boolean, pulou: Boolean) = when {
    liberada || pulou -> if (ligado) Falta.NADA else Falta.LIGAR
    !opcoes -> Falta.OPCOES
    xiaomi && !depuracao -> Falta.DEPURACAO // nela, sem “Configurações de segurança” ligada, o Android recusa a liberação
    else -> Falta.PAREAR
}

/** Um comando que roda pela depuração. Sem os que são `preciso`, não há liberação. Os outros só poupam trabalho à pessoa. */
class Comando(val texto: String, val preciso: Boolean, val explica: String)

/** O que o Piko pede ao Android depois de pareado. A tela mostra a lista antes, e o microfone nunca está nela. */
fun liberacao(pacote: String, xiaomi: Boolean, android: Int) = listOfNotNull(
    Comando("pm grant $pacote android.permission.WRITE_SECURE_SETTINGS", true, "me ligar de novo sozinho"),
    Comando("appops set $pacote GET_USAGE_STATS allow", true, "saber quando você saiu do banco"),
    Comando("cmd deviceidle whitelist +$pacote", false, "não ser desligado pela economia de bateria"),
    Comando("appops set $pacote REQUEST_INSTALL_PACKAGES allow", false, "instalar as minhas próprias atualizações").takeIf { android >= 34 }, // nos antigos, ele encerra o Piko no meio da lista
    Comando("appops set $pacote 10008 allow", false, "continuar ligado quando você limpa os aplicativos").takeIf { xiaomi }, // o “início automático” dela
)

/** Só os números do que a pessoa digitou, ou null se não dá um código de seis. */
fun codigoDigitado(texto: String) = texto.filter { it in '0'..'9' }.takeIf { it.length == 6 }

/** Roda a lista e devolve o que o celular respondeu no primeiro comando preciso que não pegou, ou null se deu certo. */
fun liberar(comandos: List<Comando>, rodar: (String) -> Pair<Int, String>): String? {
    for (comando in comandos) {
        val (fim, resposta) = rodar(comando.texto)
        if (comando.preciso && (fim != 0 || "Exception" in resposta)) return resposta.ifEmpty { "o celular respondeu $fim" }
    }
    return null
}
