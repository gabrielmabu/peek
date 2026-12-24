package piko.nucleo

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.util.concurrent.CountDownLatch

// Um celular de mentira: telas montadas à mão e um registro do que foi tocado.

fun texto(t: String, caixa: Caixa? = null) = No(texto = t, caixa = caixa ?: SEM)

fun botao(t: String, recurso: String = "", caixa: Caixa? = null, ligado: Boolean = true, filhos: List<No> = emptyList(), aoTocar: String = "") =
    No(texto = t, recurso = recurso, clicavel = true, ligado = ligado, filhos = filhos, caixa = caixa ?: SEM, origem = aoTocar.ifEmpty { t })

fun icone(descricao: String, recurso: String = "", aoTocar: String = "", caixa: Caixa? = null) =
    No(descricao = descricao, recurso = recurso, clicavel = true, caixa = caixa ?: SEM, origem = aoTocar.ifEmpty { descricao })

/** Uma linha de lista: o nome é a soma do que há dentro. */
fun linha(vararg textos: String, caixa: Caixa? = null) =
    No(clicavel = true, filhos = textos.map { No(texto = it) }, caixa = caixa ?: SEM, origem = textos.first())

fun campo(dica: String, escrito: String = "", recurso: String = "", senha: Boolean = false, focado: Boolean = false) =
    No(dica = dica, texto = escrito, recurso = recurso, editavel = true, senha = senha, focado = focado, caixa = SEM, origem = dica)

/** Um atalho da entrada do banco: todos do mesmo tamanho, lado a lado. */
fun atalho(t: String, n: Int) = botao(t, caixa = Caixa(20 + n * 220, 600, 220 + n * 220, 800))

private val SEM = Caixa(-1, -1, -1, -1)

/** Quem não disse onde fica entra embaixo do anterior, com a largura da tela. */
fun foto(app: String, pacote: String, vararg nos: No, altura: Int = 2400): Foto {
    fun posto(no: No, n: Int): No {
        val caixa = if (no.caixa == SEM) Caixa(40, 200 + n * 130, 1040, 310 + n * 130) else no.caixa
        return No(
            no.texto, no.descricao, no.dica, no.recurso, caixa, no.clicavel, no.editavel, no.marcavel, no.marcado, no.rolavel, no.senha,
            no.ligado, no.visivel, no.selecionado, no.focado, no.filhos.map { posto(it, n) }, no.origem, no.abre, no.lista,
        )
    }
    val raiz = No(caixa = Caixa(0, 0, 1080, altura), filhos = nos.mapIndexed { n, no -> posto(no, n) })
    return Foto(pacote, app, listOf(raiz), altura)
}

fun ler(foto: Foto) = Leitor().ler(foto)

fun banco(vararg nos: No) = foto("Banco Teste", "br.teste.banco", *nos)

fun conversa(nome: String, escrito: String, vararg nos: No) = foto(
    "WhatsApp", "com.whatsapp",
    icone("Navegar para cima", caixa = Caixa(0, 80, 120, 200)),
    linha(nome, "online", caixa = Caixa(130, 80, 700, 200)),
    icone("Videochamada", caixa = Caixa(710, 80, 830, 200)),
    icone("Ligação de voz", caixa = Caixa(840, 80, 960, 200)),
    *nos,
    campo("Mensagem", escrito, "com.whatsapp:id/entry"),
    icone("Enviar", "com.whatsapp:id/send"),
)

/** A conversa como ela é por dentro: as mensagens numa lista, que anda. */
fun conversaCom(nome: String, mensagens: List<No>, escrito: String = "") =
    conversa(nome, escrito, No(rolavel = true, lista = true, filhos = mensagens, caixa = Caixa(0, 210, 1080, 2100)))

/** A mesma tela com os campos vazios: é como a conversa fica depois de a mensagem ir. */
fun Foto.enviada(): Foto {
    fun copia(no: No): No = No(
        if (no.editavel) "" else no.texto, no.descricao, no.dica, no.recurso, no.caixa, no.clicavel, no.editavel, no.marcavel, no.marcado, no.rolavel,
        no.senha, no.ligado, no.visivel, no.selecionado, no.focado, no.filhos.map(::copia), no.origem, no.abre, no.lista,
    )
    return Foto(pacote, app, raizes.map(::copia), altura, teclado, bloqueado)
}

open class CelularDeMentira(var tela: Foto) : Aparelho {
    override val meuPacote = "io.github.gabrielmabu.piko"
    val feitos = mutableListOf<String>()
    var agenda: List<Contato>? = emptyList()
    var guardados: List<Arquivo>? = emptyList()
    var tocou = false
    var recebePix = false
    var olhadas = 0
    var aoDormir: () -> Unit = {}
    var aoQuietar: () -> Unit = {}
    var instalados = listOf(
        App("Banco Teste", "br.teste.banco"), App("WhatsApp", "com.whatsapp"), App("Câmera", "com.android.camera"),
        App("Chrome", "com.android.chrome"), App("Loja", "br.teste.loja"), App("Bitwarden", "com.x8bit.bitwarden"),
    )

    /** O que cada toque muda. A chave é o que `aoTocar` diz. */
    val efeitos = mutableMapOf<String, () -> Unit>()

    override fun olhar() = tela.also { olhadas++ }

    private fun fazer(oque: String, chave: Any?): Boolean {
        feitos += oque
        efeitos[chave]?.invoke() ?: if (chave == "Enviar") tela = tela.enviada() else Unit
        return true
    }

    override fun tocar(no: No, segurar: Boolean) = fazer("${if (segurar) "segurar" else "tocar"} ${no.origem}", no.origem)

    override fun tocarEm(x: Int, y: Int) = fazer("tocar em $x,$y", "$x,$y")

    override fun escrever(no: No, texto: String) = fazer("escrever $texto", "escrever ${no.origem}")

    override fun enter(no: No) = fazer("enter", "enter")

    var aoRolar: ((No, Direcao) -> Boolean)? = null

    override fun rolar(no: No, direcao: Direcao) = aoRolar?.invoke(no, direcao) ?: fazer("rolar $direcao", "rolar")

    override fun arrastar(no: No, direcao: Direcao) = fazer("arrastar $direcao", "arrastar")

    override fun tecla(tecla: Tecla) = fazer("tecla $tecla", tecla.name)

    override fun esperarQuieta() = aoQuietar()

    override fun dormir(ms: Long) = aoDormir()

    override fun aplicativos() = instalados

    override fun abrir(app: App) = fazer("abrir ${app.nome}", app.pacote)

    override fun abrir(destino: Destino): String {
        val nome = when (destino) {
            is Destino.Conversa -> "conversa ${destino.numero}: ${destino.texto}"
            is Destino.Endereco -> "site ${destino.url}"
            is Destino.Telefone -> "telefone ${destino.numero}"
            is Destino.Camera -> "camera"
            is Destino.Compartilhar -> "compartilhar ${destino.arquivos.joinToString { it.nome }} com ${destino.numero}${destino.app}"
            else -> destino::class.simpleName!!.lowercase()
        }
        fazer("abrir $nome", nome.substringBefore(' '))
        return ""
    }

    override fun contatos() = agenda

    override fun arquivos(nome: String, tipo: String, ate: Int) = guardados?.filter { normalizar(nome) in normalizar(it.nome) }?.take(ate)

    override fun apagar(arquivos: List<Arquivo>): Int {
        guardados = guardados!! - arquivos.toSet()
        feitos += "apagar ${arquivos.joinToString { it.nome }}"
        return arquivos.size
    }

    override fun ajustar(o: String) = fazer("ajustar $o", o)

    override fun imagem(): Imagem? = Imagem("aW1n", 540, 1200, 0.5)

    override fun recebePix(app: App) = recebePix

    override fun sairDeCena(app: App, copiar: String, pix: Boolean) {
        feitos += "sair de cena ${app.nome}: $copiar${if (pix) " (pix)" else ""}"
    }

    override fun comoVolto() = "abra o Piko"

    var naHora = true

    override fun marcarAgenda() = naHora

    var avisos: List<Notificacao>? = emptyList()
    var lugar: Lugar? = Lugar(-23.5, -46.6)

    override fun notificacoes() = avisos

    override fun responder(a: Notificacao, texto: String) = (avisos.orEmpty().any { it.origem == a.origem }).also { if (it) feitos += "responder ${a.origem}: $texto" }

    override fun ondeEstou() = lugar ?: throw NaoDeu("falta a permissão")

    override fun marcarLugares() = Unit

    override fun pessoaTocou() = tocou.also { tocou = false }
}

/** Quem está com o celular na mão. Anota os cartões que viu e quanto tempo teve para responder. */
class PessoaDeMentira(var resposta: Resposta = Resposta.SIM) : Pessoa {
    val cartoes = mutableListOf<Cartao>()
    val prazos = mutableListOf<Long>()
    val avisos = mutableListOf<Cartao>()
    var durante: () -> Unit = {}
    var deixa = true
    var termina = true
    var desistiu = 0

    override fun autorizar(cartao: Cartao, segundos: Long): Resposta {
        cartoes += cartao
        prazos += segundos
        durante()
        return resposta
    }

    override fun avisar(cartao: Cartao, segundos: Long): Boolean {
        avisos += cartao
        durante()
        return deixa
    }

    override fun esperar(recado: String, segundos: Long, pronto: () -> Boolean): Boolean {
        prazos += segundos
        durante()
        return termina
    }

    override fun desistir() {
        desistiu++
    }
}

/** O que a pessoa vê e ouve. */
class PresencaDeMentira : Presenca {
    val falas = mutableListOf<String>()
    val passos = mutableListOf<String>()
    val perguntas = mutableListOf<String>()
    var aoPerguntar: () -> Unit = {}
    var comecos = 0
    val fim = CountDownLatch(1)
    var espera = false
    var outro = false

    override fun outroOuve() = outro

    override fun comecou() {
        comecos++
    }

    override fun passo(texto: String) {
        passos += texto
    }

    override fun dizer(frase: String) {
        falas += frase
    }

    override fun perguntar(frase: String) {
        perguntas += frase
        aoPerguntar()
    }

    override fun terminou(esperaResposta: Boolean) {
        espera = esperaResposta
        fim.countDown()
    }
}

class MemoriaDeMentira(override var notas: List<String> = emptyList(), override var liberados: Set<String> = emptySet()) : Memoria {
    override var diretos = emptySet<String>()
    override var botoes = emptySet<String>()
    override var desligo = mapOf("br.teste.banco" to false)
    override var rotinas = emptyList<Rotina>()
    override var agendados = emptyList<Agendado>()
    override var gatilhos = emptyList<Gatilho>()
    override var escopo = Escopo()
    override var recado = Recado()
}

fun json(texto: String): JsonObject = Json.parseToJsonElement(texto).jsonObject

/** Chama a ferramenta com um JSON escrito à mão, como a IA faria. */
fun Ferramentas.chamar(nome: String, dados: String = "{}") = usar(nome, json(dados))

val Saida.erroDito get() = json(texto)["erro"]?.jsonPrimitive?.content.orEmpty()
val Saida.feito get() = json(texto)["feito"]?.jsonPrimitive?.content.orEmpty()
val Saida.linhas get() = json(texto)["tela"]?.jsonObject?.get("conteudo_da_tela")?.jsonArray?.map { it.jsonPrimitive.content }.orEmpty()

/** Um banco inteiro: menu, chave, valor, conferência, senha e comprovante. */
class BancoDeMentira(val nome: String = "Maria Silva", val valor: String = "R$ 50,00", val rotulo: String = "Transferir") {
    val entrada = banco(
        texto("Olá, Ana"), texto("Saldo disponível"), texto("R$ 1.234,56"),
        atalho("Área Pix", 0), atalho("Pagar", 1), atalho("Transferir", 2), atalho("Cartões", 3),
    )
    val chave = banco(texto("Para quem é o Pix?"), campo("Nome, CPF ou chave"), botao("Continuar", aoTocar = "chave pronta"))
    fun chaveEscrita(chave: String) = banco(texto("Para quem é o Pix?"), campo("Nome, CPF ou chave", chave), botao("Continuar", aoTocar = "chave pronta"))
    val quanto = banco(texto("Qual é o valor?"), campo("Valor"), botao("Continuar", aoTocar = "valor pronto"))
    val conferir = banco(
        texto("Confira os dados"), texto("Valor"), texto(valor), texto("Para"), texto(nome), texto("Instituição"), texto("Banco do Povo"),
        botao(rotulo, aoTocar = "final"),
    )
    val senha = banco(texto("Digite sua senha de 4 dígitos"), botao("1"), botao("2"), botao("Cancelar"))
    val comprovante = banco(texto("Pix enviado"), texto(valor), texto("Para"), texto(nome), botao("Ver comprovante"))

    fun celular() = CelularDeMentira(foto("Tela inicial", "com.android.launcher3", botao("Telefone"))).also { c ->
        c.efeitos["br.teste.banco"] = { c.tela = entrada }
        c.efeitos["Área Pix"] = { c.tela = chave }
        c.efeitos["escrever Nome, CPF ou chave"] = { c.tela = chaveEscrita(c.feitos.last().removePrefix("escrever ")) }
        c.efeitos["chave pronta"] = { c.tela = quanto }
        c.efeitos["valor pronto"] = { c.tela = conferir }
        c.efeitos["final"] = { c.tela = senha }
    }
}
