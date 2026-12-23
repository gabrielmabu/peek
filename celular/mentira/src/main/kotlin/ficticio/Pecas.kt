package ficticio

import android.app.Activity
import android.graphics.Color
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** Telas montadas como as de um aplicativo comum: texto dentro de linha clicável, lista que rola, campo com dica. */
open class Pecas : Activity() {
    fun dp(n: Int) = (n * resources.displayMetrics.density).toInt()

    fun tela(cor: Int, montar: LinearLayout.() -> Unit) {
        val dentro = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        dentro.montar()
        val rola = ScrollView(this).apply {
            setBackgroundColor(cor)
            isFillViewport = true
            clipToPadding = false
            addView(dentro)
            setOnApplyWindowInsetsListener { v, bordas ->
                val b = bordas.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime())
                v.setPadding(dp(20) + b.left, dp(20) + b.top, dp(20) + b.right, dp(20) + b.bottom)
                bordas
            }
        }
        setContentView(rola)
    }

    fun LinearLayout.texto(texto: String, tamanho: Float = 17f, cor: Int = Color.BLACK) = TextView(context).also {
        it.text = texto
        it.textSize = tamanho
        it.setTextColor(cor)
        it.setPadding(0, dp(8), 0, dp(4))
        addView(it)
    }

    /** Clica a linha inteira, e o texto fica em filhos que não clicam. */
    fun LinearLayout.item(titulo: String, embaixo: String = "", aoTocar: () -> Unit) = LinearLayout(context).also {
        it.orientation = LinearLayout.VERTICAL
        it.setPadding(dp(16), dp(14), dp(16), dp(14))
        it.setBackgroundColor(Color.WHITE)
        it.setOnClickListener { aoTocar() }
        it.texto(titulo, 18f)
        if (embaixo.isNotEmpty()) it.texto(embaixo, 14f, Color.GRAY)
        addView(it, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(10) })
    }

    fun LinearLayout.botao(nome: String, cor: Int, aoTocar: () -> Unit) = TextView(context).also {
        it.text = nome
        it.gravity = Gravity.CENTER
        it.textSize = 18f
        it.setTextColor(Color.WHITE)
        it.setBackgroundColor(cor)
        it.setPadding(dp(16), dp(16), dp(16), dp(16))
        it.setOnClickListener { aoTocar() }
        addView(it, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(20) })
    }

    /** Para o teste tocar no lugar certo, como o dedo da pessoa. */
    fun View.contarOndeEsta(nome: String, contar: (String) -> Unit) = addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ ->
        val canto = IntArray(2).also(::getLocationOnScreen)
        contar("$nome ${canto[0] + width / 2} ${canto[1] + height / 2}")
    }

    fun LinearLayout.campo(dica: String, tipo: Int) = EditText(context).also {
        it.hint = dica
        it.inputType = tipo
        it.id = View.generateViewId()
        addView(it, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(12) })
    }
}
