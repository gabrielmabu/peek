package piko.celular

import android.app.Activity
import android.app.ActivityManager
import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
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

    /** Um cartão com o nome, a explicação e os botões. O primeiro é o que faz; o tom dele é o de sempre quando não falta nada. */
    protected fun etapa(nome: String, explica: String, falta: Boolean, vararg botoes: Pair<String, () -> Unit>, pronta: Boolean = false) = quadro {
        addView(texto(if (pronta) "$nome  ✓" else nome, 18f, forte = true, cor = if (pronta) Mascote.LIMAO else Color.WHITE))
        addView(texto(explica, 16f, cor = Painel.CLARO).apply { setPadding(0, dp(4), 0, 0) })
        botoes.forEachIndexed { n, (rotulo, faz) ->
            addView(pilula(rotulo, forte = falta && n == 0).apply { setOnClickListener { faz() } }, embaixo(if (n == 0) 14 else 8))
        }
    }

    protected fun abrir(pedido: Intent) {
        volta = true
        try {
            startActivity(pedido)
        } catch (_: ActivityNotFoundException) {
            startActivity(Intent(Settings.ACTION_SETTINGS)) // alguns fabricantes tiram a página direta: a geral existe em todos
        } catch (_: SecurityException) {
            startActivity(Intent(Settings.ACTION_SETTINGS))
        }
    }

    protected fun embaixo(n: Int) = LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(n) }

    protected fun texto(texto: String, tamanho: Float, cor: Int = Color.WHITE, forte: Boolean = false) = TextView(this).apply {
        text = texto
        setTextColor(cor)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, tamanho)
        if (forte) typeface = Typeface.DEFAULT_BOLD
    }
}
