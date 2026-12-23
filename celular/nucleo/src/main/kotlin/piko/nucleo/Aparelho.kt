package piko.nucleo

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

    /** null quando a pessoa não deu acesso aos arquivos. Os mais novos vêm primeiro. */
    fun arquivos(nome: String, tipo: String): List<Arquivo>?

    /** Manda para a lixeira do celular e devolve quantos foram. */
    fun apagar(arquivos: List<Arquivo>): Int

    fun ajustar(o: String): Boolean

    /** A imagem da tela em JPEG e base64, com a largura e a altura que ela tem. null se o Android não deixou. */
    fun imagem(): Imagem?

    /** Copia o texto, desliga a acessibilidade do Piko e só então abre o aplicativo. */
    fun sairDeCena(app: App, copiar: String)

    /** A pessoa tocou na tela desde a última pergunta? */
    fun pessoaTocou(): Boolean
}

enum class Direcao { BAIXO, CIMA, ESQUERDA, DIREITA }

enum class Tecla { VOLTAR, INICIO, RECENTES, NOTIFICACOES, ATALHOS }

class App(val nome: String, val pacote: String)

class Contato(val nome: String, val telefone: String, val tipo: String = "")

class Arquivo(val nome: String, val pasta: String, val quando: String, val tamanho: String, val tipo: String, val origem: Any)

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
    fun autorizar(cartao: Cartao): Resposta

    /** Mostra o recado e espera. Devolve false se ela desistiu ou se demorou demais. */
    fun esperar(recado: String, pronto: () -> Boolean): Boolean
}

enum class Resposta { NAO, SIM, SEMPRE }

/** O que fica guardado no celular entre um pedido e outro. */
interface Memoria {
    var notas: List<String>
    var liberados: Set<String>

    /** Os bancos que já fecharam a porta porque o Piko estava ligado. */
    var recusam: Set<String>
}
