package piko.nucleo

import kotlinx.serialization.json.JsonObject

private const val VERSAO_DA_API = "2026-10-21"
private const val PRAZO = 30_000

private val ENDERECO = Regex("https://api\\.anthropic\\.com/v1/claude_code/routines/trig_[A-Za-z0-9]+/fire")
private val FICHA = Regex("sk-ant-oat01-[A-Za-z0-9_-]{20,}")

/** O que a pessoa cola nas instruções da tarefa. */
val INSTRUCOES_DA_TAREFA = """
Você usa o celular Android de quem criou esta tarefa, pelo conector Piko. Essa pessoa acabou de falar um pedido no celular e está
esperando, olhando para ele, e não para cá. Comece já, sem escrever nada antes: chame ver_tela, do Piko. A resposta traz o guia e, em
pedido_dela, o que ela falou: é isso que você deve fazer, só com as ferramentas do Piko. Pode usar todas: enviar, pagar e apagar só
acontecem depois que ela aprova um cartão no próprio celular. Se pedido_dela não vier, não faça nada: chame terminar e diga que ela
precisa pedir de novo. A última chamada é sempre terminar, que conta a ela em voz alta como ficou. Não use terminal, arquivos,
repositório nem internet.
""".trim().replace("\n", " ")

/**
 * Uma tarefa que a pessoa criou na conta dela do Claude e que este celular sabe começar. É assim que o Claude do plano atende o que ela
 * fala com o Piko, sem ela abrir o aplicativo dele. A ficha só serve para começar essa tarefa: não lê nada da conta. E começar não leva o
 * pedido: ele fica aqui, e o Claude o recebe pelo conector. Quem tivesse a ficha não teria como mandar nada.
 */
class Tarefa(val endereco: String, val ficha: String) {
    val pronta get() = endereco.isNotEmpty() && ficha.isNotEmpty()

    /** Junta o que houver no que ela colou, que pode ser uma parte só ou o exemplo inteiro que a página mostra. */
    fun com(colado: String) = Tarefa(ENDERECO.find(colado)?.value ?: endereco, FICHA.find(colado)?.value ?: ficha)

    /** Chama o Claude. Devolve vazio se ele pode ter recebido, ou o que dizer à pessoa. Não tenta de novo: cada vez começaria outra. */
    fun comecar(rede: Rede = Rede()): String = try {
        rede.pedir(endereco, mapOf("authorization" to "Bearer $ficha", "anthropic-version" to VERSAO_DA_API), JsonObject(emptyMap()), PRAZO)
        ""
    } catch (recusa: Recusado) {
        when (recusa.codigo) {
            400 -> "A tarefa do Piko está parada no Claude. Ligue de novo na página de tarefas dele."
            401, 404 -> "O Claude não aceitou a ficha. Abra o Piko, toque em Conector do Claude e cole uma nova."
            403 -> "O seu plano do Claude não deixa começar uma tarefa daqui."
            else -> "Não consegui chamar o Claude. Ele respondeu com erro ${recusa.codigo}."
        }
    } catch (_: Ocupado) {
        "O Claude não pode começar agora: está cheio, ou foram pedidos demais nesta hora. Tente daqui a pouco."
    } catch (_: Demorou) {
        "" // quem espera por ele conta a ela, se ele não vier
    } catch (_: SemRede) {
        "Não consegui falar com o Claude. Confira a internet."
    }
}
