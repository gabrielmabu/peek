package piko.nucleo

import java.time.LocalDateTime

/** O que o núcleo precisa do celular. No aplicativo quem responde é a acessibilidade; nos testes, um celular de mentira. */
interface Aparelho {
    val meuPacote: String

    fun olhar(): Foto

    fun tocar(no: No, segurar: Boolean): Boolean

    fun tocarEm(x: Int, y: Int): Boolean

    fun escrever(no: No, texto: String): Boolean

    fun enter(no: No): Boolean

    /** Se o pedaço não é uma lista, passa o dedo nele, como quem rola a página. */
    fun rolar(no: No, direcao: Direcao): Boolean

    fun arrastar(no: No, direcao: Direcao): Boolean

    fun tecla(tecla: Tecla): Boolean

    /** Espera a tela parar de mudar. */
    fun esperarQuieta()

    fun dormir(ms: Long)

    fun aplicativos(): List<App>

    fun abrir(app: App): Boolean

    /** Devolve vazio se abriu, ou o que impediu. */
    fun abrir(destino: Destino): String

    /** A agenda inteira, ou null quando a pessoa não deu acesso. */
    fun contatos(): List<Contato>?

    /** null quando a pessoa não deu acesso aos arquivos. Os mais novos vêm primeiro, até `ate` deles. */
    fun arquivos(nome: String, tipo: String, ate: Int = 40): List<Arquivo>?

    /** Manda para a lixeira do celular e devolve quantos foram. */
    fun apagar(arquivos: List<Arquivo>): Int

    fun ajustar(o: String): Boolean

    /** A imagem da tela em JPEG e base64, com a largura e a altura que ela tem. null se o Android não deixou. */
    fun imagem(): Imagem?

    /** O aplicativo tem uma porta para receber um Pix pronto de outro? */
    fun recebePix(app: App): Boolean

    /**
     * Desliga a acessibilidade do Piko e só então abre o aplicativo. O texto vai copiado. Se for um `pix`, entra pela porta que
     * o banco tiver para isso.
     */
    fun sairDeCena(app: App, copiar: String, pix: Boolean = false)

    /** Depois de sair de cena, o que faz o Piko voltar. É dito à pessoa. */
    fun comoVolto(): String

    /** O que está agendado mudou: marca o próximo no relógio do Android. Devolve false se ele pode atrasar uns minutos. */
    fun marcarAgenda(): Boolean

    /** As notificações que estão no celular, da mais nova para a mais velha, ou null quando a pessoa não deu acesso. */
    fun notificacoes(): List<Notificacao>?

    /** Escreve a resposta na própria notificação. Devolve false se ela já não está lá. */
    fun responder(a: Notificacao, texto: String): Boolean

    /** Onde o celular está agora. Sem isso, diz o que falta: a permissão, ou o sinal. */
    fun ondeEstou(): Lugar

    /** A lista do que começa por lugar mudou. */
    fun marcarLugares()

    /** A pessoa tocou na tela desde a última pergunta? */
    fun pessoaTocou(): Boolean
}

enum class Direcao { BAIXO, CIMA, ESQUERDA, DIREITA }

enum class Tecla { VOLTAR, INICIO, RECENTES, NOTIFICACOES, ATALHOS }

class App(val nome: String, val pacote: String)

/** Como o aparelho chama o aplicativo que mostra os ícones, seja qual for o fabricante. */
const val TELA_INICIAL = "Tela inicial"

class Contato(val nome: String, val telefone: String, val tipo: String = "")

class Arquivo(
    val nome: String, val pasta: String, val quando: String, val tamanho: String, val tipo: String, val origem: Any,
    /** Quando a foto foi tirada, ou quando o arquivo mudou. */
    val momento: LocalDateTime? = null,
)

class Imagem(val jpeg: String, val largura: Int, val altura: Int, val escala: Double)

/** Lugares do celular que já abrem preenchidos. Nenhum deles envia nada sozinho. */
sealed interface Destino {
    class Endereco(val url: String) : Destino

    class Conversa(val numero: String, val texto: String) : Destino

    class Telefone(val numero: String) : Destino

    class Email(val para: String, val assunto: String, val corpo: String) : Destino

    class Compromisso(val titulo: String, val inicio: String, val fim: String, val local: String) : Destino

    class Alarme(val hora: Int, val minuto: Int, val nome: String) : Destino

    class Contagem(val segundos: Int, val nome: String) : Destino

    class Camera(val frente: Boolean) : Destino

    class Ver(val arquivo: Arquivo) : Destino

    class Compartilhar(val arquivos: List<Arquivo>, val numero: String, val app: String) : Destino
}

/** O que só a pessoa decide ou faz. */
interface Pessoa {
    /** Sem resposta em tantos `segundos`, é não. */
    fun autorizar(cartao: Cartao, segundos: Long = 180): Resposta

    /** Mostra por uns `segundos` o que vai ser feito, sem perguntar. Devolve false se ela cancelou, ou se não dava para ela ver. */
    fun avisar(cartao: Cartao, segundos: Long = 3): Boolean

    /** Mostra o recado e espera. Devolve false se ela desistiu ou se os `segundos` passaram. */
    fun esperar(recado: String, segundos: Long = 300, pronto: () -> Boolean): Boolean

    /** Ninguém mais espera a resposta dela: o que estiver aberto some, e vale como não. */
    fun desistir()
}

enum class Resposta { NAO, SIM, SEMPRE }

/** O que fica guardado no celular entre um pedido e outro. */
interface Memoria {
    var notas: List<String>
    var liberados: Set<String>

    /** Em quais aplicativos a mensagem vai sem perguntar. Só o dedo da pessoa, no cartão, põe um aqui. */
    var diretos: Set<String>

    /** Os botões que toco depois de contar três segundos: o lugar e o nome, como em `Juizo.botao`. Também só o dedo dela põe um aqui. */
    var botoes: Set<String>

    /** O Piko se desliga quando este aplicativo abre? Vale a escolha da pessoa, ou a recusa que ele viu. O resto segue a regra. */
    var desligo: Map<String, Boolean>

    /** O que a pessoa ensinou, passo a passo. */
    var rotinas: List<Rotina>

    /** O que está marcado para depois. */
    var agendados: List<Agendado>

    /** O que o atendente sabe e pode. Pelas ferramentas, só muda com o toque da pessoa num cartão que mostra tudo. */
    var escopo: Escopo

    /** O recado de quem está ocupado. Também só o toque dela liga; desligar qualquer um pode. */
    var recado: Recado

    /** O que começa por notificação ou por lugar. */
    var gatilhos: List<Gatilho>
}
