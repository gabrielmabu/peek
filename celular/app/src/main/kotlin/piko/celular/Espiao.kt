package piko.celular

import android.util.Log
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import piko.nucleo.Cartao

/** Conta ao teste automático o que apareceu e o que foi dito. Só é chamado na versão de teste. */
object Espiao {
    private fun contar(tipo: String, dados: JSONObject) = Log.i("PikoTeste", dados.put("tipo", tipo).toString())

    private fun centro(vista: View): JSONArray {
        val canto = IntArray(2).also(vista::getLocationOnScreen)
        return JSONArray(listOf(canto[0] + vista.width / 2, canto[1] + vista.height / 2))
    }

    fun ligado(mascote: View) = contar("ligado", JSONObject().put("mascote", centro(mascote)))

    fun tela(acesa: Boolean) = contar("tela", JSONObject().put("acesa", acesa))

    fun fechou(mascote: View) = contar("fechou", JSONObject().put("mascote", centro(mascote)))

    /** O que está escrito no painel, onde fica cada botão e onde o mascote pousou. */
    fun painel(quadro: ViewGroup, mascote: View) {
        val textos = JSONArray()
        val botoes = JSONObject()
        fun olhar(vista: View) {
            when (vista) {
                is ViewGroup -> (0 until vista.childCount).forEach { olhar(vista.getChildAt(it)) }
                is TextView -> if (vista.isClickable) botoes.put(vista.text.toString(), centro(vista)) else textos.put(vista.text.toString())
            }
        }
        olhar(quadro)
        contar("painel", JSONObject().put("textos", textos).put("botoes", botoes).put("mascote", centro(mascote)))
    }

    fun cartao(cartao: Cartao) {
        val detalhes = JSONObject().apply { cartao.detalhes.forEach { (rotulo, valor) -> put(rotulo, valor) } }
        val dados = JSONObject().put("titulo", cartao.titulo).put("detalhes", detalhes).put("avisos", JSONArray(cartao.avisos))
        contar("cartao", dados.put("so_toque", cartao.soToque).put("sim", cartao.sim))
    }

    fun abriuMicrofone() = contar("microfone", JSONObject())

    fun ouviu(texto: String, problema: String) = contar("ouviu", JSONObject().put("texto", texto).put("problema", problema))

    fun escutou(texto: String, acabou: Boolean) = contar("escutou", JSONObject().put("texto", texto).put("acabou", acabou))

    fun disse(frase: String) = contar("fala", JSONObject().put("texto", frase))

    fun acabou() = contar("fim", JSONObject())
}
