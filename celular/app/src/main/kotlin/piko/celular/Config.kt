package piko.celular

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject
import piko.nucleo.CLAUDE
import piko.nucleo.Cerebro
import piko.nucleo.Claude
import piko.nucleo.Compativel
import piko.nucleo.DOLAR
import piko.nucleo.Gasto
import piko.nucleo.Memoria
import piko.nucleo.PAGINA_DO_DOLAR
import piko.nucleo.Servico
import piko.nucleo.baixar
import piko.nucleo.custo
import piko.nucleo.lerDolar
import java.time.LocalDate
import kotlin.concurrent.thread

/** O que a pessoa escolheu e o que o Piko anotou. Tudo fica neste aparelho. */
class Config(contexto: Context) : Memoria, Gasto {
    val guardado: SharedPreferences = contexto.applicationContext.getSharedPreferences("piko", Context.MODE_PRIVATE)
    private val cofre = Cofre(guardado)

    /** "gemini", "claude" ou "nvidia". */
    var ia: String
        get() = guardado.getString("ia", "gemini")!!
        set(valor) = guardado.edit().putString("ia", valor).apply()

    var fala: Boolean
        get() = guardado.getBoolean("fala", true)
        set(valor) = guardado.edit().putBoolean("fala", valor).apply()

    fun chave(qual: String = ia) = cofre.ler(qual)

    fun guardarChave(qual: String, chave: String) = cofre.guardar(qual, chave.filterNot { it.isWhitespace() })

    override var notas: List<String>
        get() = JSONArray(guardado.getString("notas", "[]")).let { lista -> List(lista.length()) { lista.getString(it) } }
        set(valor) = guardado.edit().putString("notas", JSONArray(valor).toString()).apply()

    override var liberados: Set<String>
        get() = guardado.getStringSet("liberados", emptySet())!!.toSet()
        set(valor) = guardado.edit().putStringSet("liberados", valor).apply()

    override var desligo: Map<String, Boolean>
        get() = JSONObject(guardado.getString("desligo", "{}")!!).let { lido -> lido.keys().asSequence().associateWith(lido::getBoolean) }
        set(valor) = guardado.edit().putString("desligo", JSONObject(valor).toString()).apply()

    /** A pessoa quer o Piko ligado? Ela diz que sim quando o liga, e que não pelo menu dele. */
    var ligar: Boolean
        get() = guardado.getBoolean("ligar", false)
        set(valor) = guardado.edit().putBoolean("ligar", valor).apply()

    fun cerebro(gasto: Gasto = this): Cerebro? {
        val chave = chave().ifEmpty { return null }
        // Um endereço diferente só existe na versão de teste, para conversar com uma IA de mentira.
        val teste = if (BuildConfig.DEBUG) guardado.getString("endereco", null) else null
        if (ia == "claude") return Claude(chave, gasto, endereco = teste ?: CLAUDE)
        val servico = if (ia == "nvidia") Servico.NVIDIA else Servico.GEMINI
        return Compativel(servico, chave, gasto, endereco = teste ?: servico.endereco)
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
}
