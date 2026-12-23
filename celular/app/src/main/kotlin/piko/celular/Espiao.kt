package piko.celular

import android.util.Log
import android.view.View
import org.json.JSONArray
import org.json.JSONObject
import piko.nucleo.Cartao

/** Conta ao teste automático o que apareceu e o que foi dito. Só é chamado na versão de teste. */
object Espiao {
    private fun contar(tipo: String, dados: JSONObject) = Log.i("PikoTeste", dados.put("tipo", tipo).toString())

    private fun onde(botoes: List<View>) = JSONArray(
        botoes.map {
            val canto = IntArray(2).also(it::getLocationOnScreen)
            JSONArray(listOf(canto[0] + it.width / 2, canto[1] + it.height / 2))
        },
    )

    fun ligado() = contar("ligado", JSONObject())

    fun cartao(cartao: Cartao, botoes: List<View>) {
        val detalhes = JSONObject().apply { cartao.detalhes.forEach { (rotulo, valor) -> put(rotulo, valor) } }
        val dados = JSONObject().put("titulo", cartao.titulo).put("detalhes", detalhes).put("avisos", JSONArray(cartao.avisos))
        contar("cartao", dados.put("so_toque", cartao.soToque).put("botoes", onde(botoes)))
    }

    fun disse(frase: String) = contar("fala", JSONObject().put("texto", frase))

    fun espera(recado: String, botoes: List<View>) = contar("espera", JSONObject().put("texto", recado).put("botoes", onde(botoes)))

    fun acabou() = contar("fim", JSONObject())
}
