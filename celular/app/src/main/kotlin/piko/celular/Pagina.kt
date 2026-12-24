package piko.celular

import android.Manifest
import android.app.Activity
import android.app.ActivityManager
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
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
        lista = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(20), dp(20), dp(28))
        }
        val rola = ScrollView(this).apply {
            isFillViewport = true
            addView(lista)
            // Até o Android 14, quem desvia das barras é o sistema, e o ouvinte abaixo nem é chamado.
            setOnApplyWindowInsetsListener { v, bordas ->
                val b = bordas.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime() or WindowInsets.Type.displayCutout())
                v.setPadding(b.left, b.top, b.right, b.bottom)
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

    // --- o que mais de uma tela pede ao Android ---

    protected fun tem(permissao: String) = checkSelfPermission(permissao) == PackageManager.PERMISSION_GRANTED

    protected fun pedir(permissao: String) {
        volta = true
        // O Android só dá o lugar exato a quem pede os dois juntos.
        val junto = if (permissao == Manifest.permission.ACCESS_FINE_LOCATION) arrayOf(Manifest.permission.ACCESS_COARSE_LOCATION) else emptyArray()
        requestPermissions(arrayOf(permissao) + junto, 1)
    }

    /** A pessoa acabou de permitir isto. */
    protected open fun permitiram(permissao: String) = Unit

    override fun onRequestPermissionsResult(codigo: Int, permissoes: Array<String>, respostas: IntArray) {
        // Depois de dois “não”, o Android para de perguntar: só dá para liberar na página do aplicativo.
        val negou = respostas.isNotEmpty() && respostas[0] != PackageManager.PERMISSION_GRANTED
        if (negou && !shouldShowRequestPermissionRationale(permissoes[0])) abrir(paginaDoAplicativo())
        refazer()
        if (respostas.isNotEmpty() && !negou) permitiram(permissoes[0])
    }

    protected fun ajuste(nome: String) = Settings.Global.getInt(contentResolver, nome, 0) == 1

    protected fun paginaDoAplicativo() = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName"))

    protected fun abrirAcessibilidade() {
        ligando = true
        // O Android puro usa isto para mostrar onde o Piko está na lista. Os outros ignoram.
        val eu = ComponentName(this, PikoServico::class.java).flattenToString()
        val realce = Bundle().apply { putString(":settings:fragment_args_key", eu) }
        abrir(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).putExtra(":settings:fragment_args_key", eu).putExtra(":settings:show_fragment_args", realce))
    }

    protected fun ajudaDaAcessibilidade() = quadro {
        addView(texto("Apareceu “configuração restrita”?", 17f, forte = true))
        addView(
            texto(
                "O Android trava isso em aplicativo que não veio da loja. Abra a página do Piko, toque nos três pontinhos no alto e em " +
                    "“Permitir configurações restritas”. A opção só aparece depois de você tentar ligar uma vez.",
                16f, cor = Painel.CLARO,
            ).apply { setPadding(0, dp(4), 0, 0) },
        )
        addView(pilula("Abrir a página do Piko", forte = false).apply { setOnClickListener { abrir(paginaDoAplicativo()) } }, embaixo(14))
    }

    protected fun embaixo(n: Int) = LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(n) }

    protected fun texto(texto: String, tamanho: Float, cor: Int = Color.WHITE, forte: Boolean = false) = TextView(this).apply {
        text = texto
        setTextColor(cor)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, tamanho)
        if (forte) typeface = Typeface.DEFAULT_BOLD
    }

    companion object {
        /** A pessoa saiu daqui para ligar o serviço, e quer voltar quando ele ligar. */
        var ligando = false
    }
}
