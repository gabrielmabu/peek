package piko.celular

import android.content.Context
import android.content.SharedPreferences
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import piko.nucleo.Agendado
import piko.nucleo.CLAUDE
import piko.nucleo.Cerebro
import piko.nucleo.Claude
import piko.nucleo.DOLAR
import piko.nucleo.Escopo
import piko.nucleo.Recado
import piko.nucleo.Gasto
import piko.nucleo.GEMINI
import piko.nucleo.Gatilho
import piko.nucleo.Gemini
import piko.nucleo.Memoria
import piko.nucleo.PAGINA_DO_DOLAR
import piko.nucleo.Rotina
import piko.nucleo.Tarefa
import piko.nucleo.baixar
import piko.nucleo.custo
import piko.nucleo.escreverAgendados
import piko.nucleo.escreverEscopo
import piko.nucleo.escreverRecado
import piko.nucleo.escreverGatilhos
import piko.nucleo.escreverRotinas
import piko.nucleo.lerAgendados
import piko.nucleo.lerDolar
import piko.nucleo.lerEscopo
import piko.nucleo.lerRecado
import piko.nucleo.lerGatilhos
import piko.nucleo.lerRotinas
import java.security.SecureRandom
import java.time.LocalDate
import kotlin.concurrent.thread

/** O que a pessoa escolheu e o que o Piko anotou. Tudo fica neste aparelho. */
class Config(contexto: Context) : Memoria, Gasto {
    val guardado: SharedPreferences = contexto.applicationContext.getSharedPreferences("piko", Context.MODE_PRIVATE)
    private val cofre = Cofre(guardado)

    init {
        // Até a 0.5.0 havia a NVIDIA. Quem a usava escolhe de novo, e a chave dela não fica guardada à toa.
        if (guardado.getString("ia", "") == "nvidia") guardado.edit().remove("ia").apply()
        if (guardado.contains("cofre_nvidia")) cofre.guardar("nvidia", "")
    }

    /** "gemini" ou "claude", com a chave da pessoa. Ou o PLANO: o Claude dela, que chega pela ponte. */
    var ia: String
        get() = guardado.getString("ia", "gemini")!!
        set(valor) = guardado.edit().putString("ia", valor).apply()

    var fala: Boolean
        get() = guardado.getBoolean("fala", true)
        set(valor) = guardado.edit().putBoolean("fala", valor).apply()

    /** Atender quem diz o nome dele, sem ninguém tocar no mascote? */
    var peloNome: Boolean
        get() = guardado.getBoolean("peloNome", false)
        set(valor) = guardado.edit().putBoolean("peloNome", valor).apply()

    /** O que o reconhecimento de fala escreve quando esta pessoa diz “Piko”, se não é o de sempre. */
    var apelidos: Set<String>
        get() = guardado.getStringSet("apelidos", emptySet())!!.toSet()
        set(valor) = guardado.edit().putStringSet("apelidos", valor).apply()

    /**
     * O mascote fica na tela o tempo todo? Escondido, ele só aparece junto do painel. Quem pede tudo na conversa com o Claude não precisa dele,
     * até criar a tarefa que deixa falar direto com o Piko.
     */
    var boneco: Boolean
        get() = guardado.getBoolean("boneco", ia != PLANO || tarefa.pronta)
        set(valor) = guardado.edit().putBoolean("boneco", valor).apply()

    /** O Claude do plano já chegou aqui com a chave deste celular? */
    var claudeVeio: Boolean
        get() = guardado.getBoolean("claudeVeio", false)
        set(valor) = guardado.edit().putBoolean("claudeVeio", valor).apply()

    /** Já há quem pense? */
    val temIa: Boolean get() = if (ia == PLANO) claudeVeio else chave().isNotEmpty()

    /** Só este celular tem. A chave que a pessoa põe no Claude sai daqui, e trocar o segredo invalida a que estava lá. */
    fun segredo(novo: Boolean = false): String = synchronized(Config) {
        val atual = if (novo) "" else cofre.ler("ponte")
        atual.ifEmpty {
            claudeVeio = false
            val sorteado = Base64.encodeToString(ByteArray(32).also(SecureRandom()::nextBytes), Base64.URL_SAFE or Base64.NO_PADDING or Base64.NO_WRAP)
            sorteado.also { cofre.guardar("ponte", it) }
        }
    }

    /** Por onde o Claude recebe o que a pessoa fala com o Piko. O endereço ou a ficha ficam vazios até ela colar os dois. */
    var tarefa: Tarefa
        get() = cofre.ler("tarefa").split(' ').let { Tarefa(it[0], it.getOrElse(1) { "" }) }
        set(valor) = cofre.guardar("tarefa", "${valor.endereco} ${valor.ficha}".takeIf { it.isNotBlank() }.orEmpty())

    val ponte: String get() = (if (BuildConfig.DEBUG) guardado.getString("ponte", null) else null) ?: PONTE

    fun chave(qual: String = ia) = cofre.ler(qual)

    fun guardarChave(qual: String, chave: String) = cofre.guardar(qual, chave.filterNot { it.isWhitespace() })

    override var notas: List<String>
        get() = JSONArray(guardado.getString("notas", "[]")).let { lista -> List(lista.length()) { lista.getString(it) } }
        set(valor) = guardado.edit().putString("notas", JSONArray(valor).toString()).apply()

    override var liberados: Set<String>
        get() = guardado.getStringSet("liberados", emptySet())!!.toSet()
        set(valor) = guardado.edit().putStringSet("liberados", valor).apply()

    override var diretos: Set<String>
        get() = guardado.getStringSet("diretos", emptySet())!!.toSet()
        set(valor) = guardado.edit().putStringSet("diretos", valor).apply()

    override var botoes: Set<String>
        get() = guardado.getStringSet("botoes", emptySet())!!.toSet()
        set(valor) = guardado.edit().putStringSet("botoes", valor).apply()

    override var escopo: Escopo
        get() = lerEscopo(guardado.getString("escopo", "{}")!!)
        set(valor) = guardado.edit().putString("escopo", escreverEscopo(valor)).apply()

    override var recado: Recado
        get() = lerRecado(guardado.getString("recado", "{}")!!)
        set(valor) = guardado.edit().putString("recado", escreverRecado(valor)).apply()

    /** O atendente pensa com o Claude da conta dela, pela tarefa, ou com uma chave. Sem escolha, com o que houver. */
    var atendePeloPlano: Boolean
        get() = tarefa.pronta && guardado.getBoolean("atendePeloPlano", true)
        set(valor) = guardado.edit().putBoolean("atendePeloPlano", valor).apply()

    override var desligo: Map<String, Boolean>
        get() = JSONObject(guardado.getString("desligo", "{}")!!).let { lido -> lido.keys().asSequence().associateWith(lido::getBoolean) }
        set(valor) = guardado.edit().putString("desligo", JSONObject(valor).toString()).apply()

    override var rotinas: List<Rotina>
        get() = lerRotinas(guardado.getString("rotinas", "[]")!!)
        set(valor) = guardado.edit().putString("rotinas", escreverRotinas(valor)).apply()

    override var agendados: List<Agendado>
        get() = lerAgendados(guardado.getString("agendados", "[]")!!)
        set(valor) = guardado.edit().putString("agendados", escreverAgendados(valor)).apply()

    override var gatilhos: List<Gatilho>
        get() = lerGatilhos(guardado.getString("gatilhos", "[]")!!)
        set(valor) = guardado.edit().putString("gatilhos", escreverGatilhos(valor)).apply()

    /** A pessoa quer o Piko ligado? Ela diz que sim quando o liga, e que não pelo menu dele. */
    var ligar: Boolean
        get() = guardado.getBoolean("ligar", false)
        set(valor) = guardado.edit().putBoolean("ligar", valor).apply()

    /** A pessoa não quis fazer a liberação: a preparação não insiste. */
    var semLiberacao: Boolean
        get() = guardado.getBoolean("semLiberacao", false)
        set(valor) = guardado.edit().putBoolean("semLiberacao", valor).apply()

    /** Procurar versão nova pelo Wi-Fi e instalar quando ninguém está usando? */
    var atualizar: Boolean
        get() = guardado.getBoolean("atualizar", true)
        set(valor) = guardado.edit().putBoolean("atualizar", valor).apply()

    /** O nome da versão que já está baixada. */
    var versaoPronta: String
        get() = guardado.getString("versaoPronta", "")!!
        set(valor) = guardado.edit().putString("versaoPronta", valor).apply()

    /** O Android quer o toque da pessoa para instalar a que está baixada: não insisto. */
    var pediToque: Boolean
        get() = guardado.getBoolean("pediToque", false)
        set(valor) = guardado.edit().putBoolean("pediToque", valor).apply()

    /** Quem pensa aqui no celular. Com o plano, ninguém: o Claude pensa lá. */
    fun cerebro(gasto: Gasto = this): Cerebro? {
        if (ia == PLANO) return null
        val chave = chave().ifEmpty { return null }
        // Um endereço diferente só existe na versão de teste, para conversar com uma IA de mentira.
        val teste = if (BuildConfig.DEBUG) guardado.getString("endereco", null) else null
        if (ia == "claude") return Claude(chave, gasto, endereco = teste ?: CLAUDE)
        return Gemini(chave, gasto, endereco = teste ?: GEMINI)
    }

    @Synchronized
    override fun somar(modelo: String, entrada: Int, lido: Int, escrito: Int, saida: Int) {
        val hoje = LocalDate.now()
        val total = gastoDeHoje + custo(modelo, entrada, lido, escrito, saida, hoje.year)
        guardado.edit().putString("gasto", "$hoje $total").apply()
    }

    /** Quantos reais vale um dólar. */
    val dolar: Double get() = guardado.getString("dolar", "")!!.substringAfter(' ', "").toDoubleOrNull() ?: DOLAR

    /** Pergunta ao Banco Central uma vez por dia. Sem resposta, vale o último que ele disse. */
    fun atualizarDolar() {
        val hoje = LocalDate.now().toString()
        if (guardado.getString("dolar", "")!!.startsWith(hoje)) return
        thread(name = "dolar") {
            baixar(PAGINA_DO_DOLAR)?.let(::lerDolar)?.let { guardado.edit().putString("dolar", "$hoje $it").apply() }
        }
    }

    /** Em dólares, pelo preço cheio. */
    val gastoDeHoje: Double
        get() = guardado.getString("gasto", "")!!.split(' ').let { if (it[0] == LocalDate.now().toString()) it[1].toDouble() else 0.0 }

    companion object {
        const val PLANO = "plano"
        const val PONTE = "https://piko-ponte.onrender.com"
    }
}
