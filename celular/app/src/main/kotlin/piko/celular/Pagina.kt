package piko.celular

import android.app.Activity
import android.app.ActivityManager
import android.graphics.Color
import android.graphics.Typeface
import android.os.Bundle
import android.os.PowerManager
import android.util.TypedValue
import android.view.WindowInsets
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** Uma tela do próprio Piko: uma coluna de cartões que rola. Ela se monta de novo sempre que aparece. */
abstract class Pagina : Activity() {
    protected lateinit var lista: LinearLayout
    protected var volta = false // a pessoa foi a outra tela resolver algo, e quer encontrar esta quando voltar

    override fun onCreate(guardado: Bundle?) {
        super.onCreate(guardado)
        lista = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val rola = ScrollView(this).apply {
            isFillViewport = true
            clipToPadding = false
            addView(lista)
            // Até o Android 14, quem desvia das barras é o sistema, e o ouvinte abaixo nem é chamado.
            setPadding(dp(20), dp(20), dp(20), dp(28))
            setOnApplyWindowInsetsListener { v, bordas ->
                val b = bordas.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime() or WindowInsets.Type.displayCutout())
                v.setPadding(dp(20) + b.left, dp(20) + b.top, dp(20) + b.right, dp(28) + b.bottom)
                bordas
            }
        }
        setContentView(rola)
    }

    override fun onResume() {
        super.onResume()
        volta = false
        PikoServico.pagina = this // a lista de recentes abre por cima, e esta tela nem para: quem vê isso é o serviço
        refazer()
    }

    override fun onStop() {
        super.onStop()
        if (PikoServico.pagina === this) PikoServico.pagina = null
        sair()
    }

    /**
     * Em alguns celulares, fechar um aplicativo na lista de recentes mata tudo o que é dele, e o mascote iria junto.
     * Por isso o Piko sai dessa lista assim que a pessoa deixa a tela dele.
     */
    fun sair() {
        val apagou = !getSystemService(PowerManager::class.java).isInteractive
        if (volta || apagou || isFinishing || isChangingConfigurations) return
        getSystemService(ActivityManager::class.java).appTasks.filter { it.taskInfo.taskId == taskId }.forEach { it.finishAndRemoveTask() }
    }

    fun refazer() {
        lista.removeAllViews()
        montar()
    }

    protected abstract fun montar()

    protected fun quadro(montar: LinearLayout.() -> Unit) {
        val quadro = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = fundo(Painel.CARTAO, dp(20))
            setPadding(dp(18), dp(16), dp(18), dp(16))
        }
        quadro.montar()
        lista.addView(quadro, embaixo(10))
    }

    protected fun embaixo(n: Int) = LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(n) }

    protected fun texto(texto: String, tamanho: Float, cor: Int = Color.WHITE, forte: Boolean = false) = TextView(this).apply {
        text = texto
        setTextColor(cor)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, tamanho)
        if (forte) typeface = Typeface.DEFAULT_BOLD
    }
}
