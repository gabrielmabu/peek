package piko.celular

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONArray
import piko.nucleo.CLAUDE
import piko.nucleo.Cerebro
import piko.nucleo.Claude
import piko.nucleo.Compativel
import piko.nucleo.Gasto
import piko.nucleo.Memoria
import piko.nucleo.Servico
import piko.nucleo.custo
import java.time.LocalDate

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

    override var recusam: Set<String>
        get() = guardado.getStringSet("recusam", emptySet())!!.toSet()
        set(valor) = guardado.edit().putStringSet("recusam", valor).apply()

    fun cerebro(): Cerebro? {
        val chave = chave().ifEmpty { return null }
        // Um endereço diferente só existe na versão de teste, para conversar com uma IA de mentira.
        val teste = if (BuildConfig.DEBUG) guardado.getString("endereco", null) else null
        if (ia == "claude") return Claude(chave, this, endereco = teste ?: CLAUDE)
        val servico = if (ia == "nvidia") Servico.NVIDIA else Servico.GEMINI
        return Compativel(servico, chave, this, endereco = teste ?: servico.endereco)
    }

    @Synchronized
    override fun somar(modelo: String, entrada: Int, lido: Int, escrito: Int, saida: Int) {
        val hoje = LocalDate.now()
        val total = gastoDeHoje + custo(modelo, entrada, lido, escrito, saida, hoje.year)
        guardado.edit().putString("gasto", "$hoje $total").apply()
    }

    /** Em dólares, pelo preço cheio. */
    val gastoDeHoje: Double
        get() = guardado.getString("gasto", "")!!.split(' ').let { if (it[0] == LocalDate.now().toString()) it[1].toDouble() else 0.0 }
}
