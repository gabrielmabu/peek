package piko.celular

import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.content.res.ColorStateList
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.text.InputType
import android.util.TypedValue
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowInsets
import android.view.WindowManager
import android.view.WindowManager.LayoutParams
import android.view.accessibility.AccessibilityNodeInfo
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import piko.nucleo.Cartao
import piko.nucleo.Resposta
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.math.hypot

/** O que o Piko mostra por cima dos aplicativos: o mascote e o painel de fala, onde fica o cartão de autorização. */
class Painel(private val servico: PikoServico, private val aoTocar: () -> Unit, private val aoSegurar: () -> Unit) {
    private val principal = Handler(Looper.getMainLooper())
    private val janelas = servico.getSystemService(WindowManager::class.java)
    private val lado = servico.dp(76)
    val mascote = Mascote(servico)
    private val quadro = Quadro(servico)
    private val lugarDoMascote = parametros(lado, lado).apply {
        gravity = Gravity.TOP or Gravity.START
        flags = flags or LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH
    }
    private val lugarDoQuadro = parametros(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply {
        y = servico.dp(12)
        fitInsetsTypes = WindowInsets.Type.systemBars() or WindowInsets.Type.ime()
        flags = flags or LayoutParams.FLAG_KEEP_SCREEN_ON
        windowAnimations = android.R.style.Animation_Toast
    }
    private var aberto = false
    private var vez = 0
    private var voo: ValueAnimator? = null

    /** A pessoa tocou em algum lugar fora do Piko. */
    val tocaramFora = AtomicBoolean(false)

    @Volatile
    private var dedoDoPikoAte = 0L

    private val casa = servico.getSharedPreferences("piko", Context.MODE_PRIVATE)

    @SuppressLint("ClickableViewAccessibility") // o toque passa pelos dois ouvintes abaixo, e o leitor de tela também
    fun abrir() {
        mascote.setOnClickListener { aoTocar() }
        mascote.setOnLongClickListener {
            aoSegurar()
            true
        }
        mascote.setOnTouchListener(Arraste())
        // Na beira da tela, arrastar seria o gesto de voltar do Android.
        mascote.systemGestureExclusionRects = listOf(Rect(0, 0, lado, lado))
        voltarParaCasa(voando = false)
        janelas.addView(mascote, lugarDoMascote)
        quadro.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ -> if (aberto) pousarNoQuadro() }
    }

    fun encerrar() {
        fechar()
        if (mascote.isAttachedToWindow) janelas.removeView(mascote)
    }

    fun girou() {
        if (aberto) janelas.updateViewLayout(quadro, lugarDoQuadro.apply { width = largura() }) else voltarParaCasa(voando = false)
    }

    private fun parametros(largura: Int, altura: Int) = LayoutParams(
        largura, altura, LayoutParams.TYPE_ACCESSIBILITY_OVERLAY, LayoutParams.FLAG_NOT_FOCUSABLE or LayoutParams.FLAG_NOT_TOUCH_MODAL, PixelFormat.TRANSLUCENT,
    ).apply { title = "Piko" }

    private fun tela() = servico.resources.displayMetrics

    private fun largura() = minOf(tela().widthPixels - servico.dp(24), servico.dp(480))

    // --- o que aparece no painel ---

    /** Uma fala ou um andamento. */
    fun dizer(texto: String, botao: String, aoApertar: () -> Unit) = mostrar {
        rolagem(texto(texto, 18f))
        linha(botao(botao, forte = false, aoApertar))
    }

    /** Em cima, para deixar livre o teclado do banco. */
    fun esperar(recado: String, terminei: () -> Unit, desisti: () -> Unit) = mostrar(emCima = true) {
        rolagem(texto(recado, 18f))
        linha(botao("Desistir", forte = false, desisti), botao("Terminei", forte = true, terminei))
    }

    fun menu(opcoes: List<Pair<String, () -> Unit>>) = mostrar {
        opcoes.forEachIndexed { n, (nome, faz) -> addView(botao(nome, forte = false, faz), margem(if (n == 0) 0 else 8)) }
    }

    /** Em cima, porque o teclado ocupa a parte de baixo. */
    fun escrever(enviar: (String) -> Unit, desistir: () -> Unit) = mostrar(emCima = true, comTeclado = true) {
        val campo = EditText(servico).apply {
            hint = "O que você precisa?"
            setTextColor(Color.WHITE)
            setHintTextColor(CLARO)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
            background = fundo(Mascote.ESCURO, servico.dp(16))
            setPadding(servico.dp(16), servico.dp(14), servico.dp(16), servico.dp(14))
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or InputType.TYPE_TEXT_FLAG_MULTI_LINE
            maxLines = 4
            setHorizontallyScrolling(false)
            imeOptions = EditorInfo.IME_ACTION_SEND
        }
        addView(campo, LinearLayout.LayoutParams(-1, -2))
        linha(botao("Cancelar", forte = false, desistir), botao("Enviar", forte = true) { enviar(campo.text.toString()) })
        campo.requestFocus()
    }

    /** O cartão de autorização. Cada botão só responde depois de a pessoa ter tido tempo de ver o que apareceu. */
    fun perguntar(cartao: Cartao, responder: (Resposta) -> Unit) {
        val abriu = SystemClock.uptimeMillis()
        fun decidir(resposta: Resposta) = {
            if (resposta == Resposta.NAO || SystemClock.uptimeMillis() - abriu > 700) responder(resposta)
        }
        mostrar {
            addView(texto(cartao.titulo, 21f, forte = true))
            rolagem(
                *cartao.detalhes.map { (rotulo, valor) -> detalhe(rotulo, valor, grande = rotulo == "Valor") }.toTypedArray(),
                *cartao.avisos.map(::aviso).toTypedArray(),
            )
            linha(botao("Não", forte = false, decidir(Resposta.NAO)), botao(cartao.sim, forte = true, decidir(Resposta.SIM)))
            if (cartao.sempre) addView(botao("Sempre pode", forte = false, decidir(Resposta.SEMPRE)), margem(8))
        }
        if (BuildConfig.DEBUG) Espiao.cartao(cartao)
    }

    private fun mostrar(emCima: Boolean = false, comTeclado: Boolean = false, montar: LinearLayout.() -> Unit) {
        quadro.removeAllViews()
        quadro.montar()
        lugarDoQuadro.width = largura()
        lugarDoQuadro.gravity = (if (emCima) Gravity.TOP else Gravity.BOTTOM) or Gravity.CENTER_HORIZONTAL
        lugarDoQuadro.flags = if (comTeclado) lugarDoQuadro.flags and LayoutParams.FLAG_NOT_FOCUSABLE.inv() else lugarDoQuadro.flags or LayoutParams.FLAG_NOT_FOCUSABLE
        lugarDoQuadro.softInputMode = if (comTeclado) LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE else LayoutParams.SOFT_INPUT_STATE_UNSPECIFIED
        if (aberto) janelas.updateViewLayout(quadro, lugarDoQuadro) else janelas.addView(quadro, lugarDoQuadro)
        aberto = true
        if (BuildConfig.DEBUG) {
            val este = ++vez
            principal.postDelayed({ if (aberto && este == vez) Espiao.painel(quadro, mascote) }, 800)
        }
    }

    fun fechar() {
        if (!aberto) return
        aberto = false
        janelas.removeView(quadro)
        quadro.removeAllViews()
        voltarParaCasa()
    }

    // --- o mascote e o lugar dele ---

    private fun voltarParaCasa(voando: Boolean = true) {
        val x = if (casa.getBoolean("casa_esquerda", false)) 0 else tela().widthPixels - lado
        voar(x, (tela().heightPixels * casa.getFloat("casa_altura", 0.55f)).toInt().coerceIn(0, tela().heightPixels - lado), voando)
    }

    /** Fica na beira do painel, para não tapar o que está escrito nele. */
    private fun pousarNoQuadro() {
        val onde = IntArray(2).also(quadro::getLocationOnScreen)
        val emCima = lugarDoQuadro.gravity and Gravity.VERTICAL_GRAVITY_MASK == Gravity.TOP
        val y = if (emCima) onde[1] + quadro.height - servico.dp(10) else onde[1] - lado + servico.dp(12)
        // O mascote é posicionado a partir da barra de cima; o painel conta a partir da beira da tela.
        val barra = janelas.currentWindowMetrics.windowInsets.getInsets(WindowInsets.Type.statusBars()).top
        voar(onde[0] + quadro.width - lado - servico.dp(12), maxOf(y - barra, 0), voando = true)
    }

    private fun voar(x: Int, y: Int, voando: Boolean) {
        voo?.cancel()
        val (deX, deY) = lugarDoMascote.x to lugarDoMascote.y
        if (!voando || !mascote.isAttachedToWindow || !ValueAnimator.areAnimatorsEnabled()) return moverMascote(x, y)
        voo = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 260
            addUpdateListener { moverMascote((deX + (x - deX) * it.animatedFraction).toInt(), (deY + (y - deY) * it.animatedFraction).toInt()) }
            start()
        }
    }

    private fun moverMascote(x: Int, y: Int) {
        lugarDoMascote.x = x
        lugarDoMascote.y = y
        if (mascote.isAttachedToWindow) janelas.updateViewLayout(mascote, lugarDoMascote)
    }

    /** Toque fala, segurar abre o menu, arrastar muda de lugar. E avisa quando a pessoa toca fora. */
    private inner class Arraste : View.OnTouchListener {
        private var deX = 0f
        private var deY = 0f
        private var origem = 0 to 0
        private var arrastando = false
        private var segurando = false
        private val folga = ViewConfiguration.get(servico).scaledTouchSlop
        private val segurou = Runnable {
            segurando = true
            mascote.performLongClick()
        }

        override fun onTouch(v: View, e: MotionEvent): Boolean {
            when (e.action) {
                MotionEvent.ACTION_OUTSIDE -> if (SystemClock.uptimeMillis() > dedoDoPikoAte && !noQuadro(e)) tocaramFora.set(true)
                MotionEvent.ACTION_DOWN -> {
                    deX = e.rawX
                    deY = e.rawY
                    origem = lugarDoMascote.x to lugarDoMascote.y
                    arrastando = false
                    segurando = false
                    voo?.cancel()
                    principal.postDelayed(segurou, ViewConfiguration.getLongPressTimeout().toLong())
                }
                MotionEvent.ACTION_MOVE -> if (!segurando && (arrastando || hypot(e.rawX - deX, e.rawY - deY) > folga)) {
                    principal.removeCallbacks(segurou)
                    arrastando = true
                    moverMascote((origem.first + e.rawX - deX).toInt(), (origem.second + e.rawY - deY).toInt())
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    principal.removeCallbacks(segurou)
                    if (arrastando) {
                        morarAqui()
                    } else if (!segurando && e.action == MotionEvent.ACTION_UP) {
                        v.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
                        v.performClick()
                    }
                }
            }
            return true
        }

        /** O Android só conta o lugar do toque quando ele foi numa janela do próprio Piko. */
        private fun noQuadro(e: MotionEvent): Boolean {
            val (x, y) = IntArray(2).also(quadro::getLocationOnScreen)
            return aberto && Rect(x, y, x + quadro.width, y + quadro.height).contains(e.rawX.toInt(), e.rawY.toInt())
        }

        private fun morarAqui() {
            casa.edit().putBoolean("casa_esquerda", lugarDoMascote.x + lado / 2 < tela().widthPixels / 2)
                .putFloat("casa_altura", lugarDoMascote.y.toFloat() / tela().heightPixels).apply()
            if (!aberto) voltarParaCasa()
        }
    }

    // --- quando o dedo é do Piko, e não da pessoa ---

    /** Enquanto o Piko toca na tela, o mascote e o painel deixam o toque passar. Chamado de outra linha de execução. */
    fun dedoDoPiko(comecou: Boolean) {
        dedoDoPikoAte = if (comecou) Long.MAX_VALUE else SystemClock.uptimeMillis() + 400
        naPrincipal {
            for ((vista, lugar) in listOf(mascote to lugarDoMascote, quadro to lugarDoQuadro)) {
                lugar.flags = if (comecou) lugar.flags or LayoutParams.FLAG_NOT_TOUCHABLE else lugar.flags and LayoutParams.FLAG_NOT_TOUCHABLE.inv()
                if (vista.isAttachedToWindow) janelas.updateViewLayout(vista, lugar)
            }
        }
        if (comecou) Thread.sleep(60) // o tempo de a janela mudar de verdade
    }

    /** Para a imagem da tela sair sem o Piko. */
    fun sumir(sim: Boolean) = naPrincipal {
        for (vista in listOf(mascote, quadro)) vista.alpha = if (sim) 0f else 1f
    }

    private fun naPrincipal(faz: () -> Unit) {
        val fim = CountDownLatch(1)
        principal.post {
            faz()
            fim.countDown()
        }
        fim.await(1, TimeUnit.SECONDS)
    }

    // --- peças ---

    private inner class Quadro(contexto: Context) : LinearLayout(contexto) {
        init {
            orientation = VERTICAL
            background = fundo(CARTAO, servico.dp(24))
            setPadding(servico.dp(20), servico.dp(18), servico.dp(20), servico.dp(18))
            // Outra janela por cima não pode fazer a pessoa tocar sem ver.
            filterTouchesWhenObscured = true
            accessibilityPaneTitle = "Piko"
        }

        /** O dedo do Piko nunca responde ao próprio cartão. */
        override fun onInterceptTouchEvent(e: MotionEvent) = SystemClock.uptimeMillis() < dedoDoPikoAte

        fun rolagem(vararg vistas: View) {
            val dentro = LinearLayout(context).apply { orientation = VERTICAL }
            vistas.forEach { dentro.addView(it) }
            val maximo = tela().heightPixels / 2
            val rola = object : ScrollView(context) {
                override fun onMeasure(largura: Int, altura: Int) = super.onMeasure(largura, MeasureSpec.makeMeasureSpec(maximo, MeasureSpec.AT_MOST))
            }
            addView(rola.apply { addView(dentro) }, LayoutParams(-1, -2))
        }

        fun linha(vararg botoes: View) {
            val linha = LinearLayout(context)
            botoes.forEachIndexed { n, b ->
                linha.addView(b, LayoutParams(0, -2, 1f).apply { if (n > 0) marginStart = servico.dp(10) })
            }
            addView(linha, margem(16))
        }
    }

    // `mostrar` monta dentro do quadro: estas duas só encaminham.
    private fun LinearLayout.rolagem(vararg vistas: View) = (this as Quadro).rolagem(*vistas)

    private fun LinearLayout.linha(vararg botoes: View) = (this as Quadro).linha(*botoes)

    private fun margem(cima: Int) = LinearLayout.LayoutParams(-1, -2).apply { topMargin = servico.dp(cima) }

    private fun texto(texto: String, tamanho: Float, forte: Boolean = false, cor: Int = Color.WHITE) = TextView(servico).apply {
        text = texto
        setTextColor(cor)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, tamanho)
        if (forte) typeface = Typeface.DEFAULT_BOLD
    }

    private fun detalhe(rotulo: String, valor: String, grande: Boolean) = LinearLayout(servico).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(0, servico.dp(12), 0, 0)
        addView(texto(rotulo, 14f, cor = CLARO))
        addView(texto(valor, if (grande) 28f else 18f, forte = grande))
    }

    private fun aviso(texto: String) = LinearLayout(servico).apply {
        setPadding(0, servico.dp(12), 0, 0)
        addView(
            texto(texto, 16f, cor = AVISO).apply {
                background = fundo(Color.argb(36, 255, 209, 102), servico.dp(12))
                setPadding(servico.dp(14), servico.dp(10), servico.dp(14), servico.dp(10))
            },
            LinearLayout.LayoutParams(-1, -2),
        )
    }

    private fun botao(nome: String, forte: Boolean, aoApertar: () -> Unit) = servico.pilula(nome, forte).apply {
        filterTouchesWhenObscured = true
        setOnClickListener { aoApertar() }
    }

    companion object {
        val CARTAO = Color.parseColor("#2E2750")
        val CLARO = Color.parseColor("#C6C0E3")
        val AVISO = Color.parseColor("#FFD166")
    }
}

fun Context.dp(n: Int) = (n * resources.displayMetrics.density).toInt()

fun fundo(cor: Int, raio: Int) = GradientDrawable().apply {
    setColor(cor)
    cornerRadius = raio.toFloat()
}

/** O botão do Piko. O forte é o que faz; o outro, o que volta. */
fun Context.pilula(nome: String, forte: Boolean) = TextView(this).apply {
    text = nome
    gravity = Gravity.CENTER
    typeface = Typeface.DEFAULT_BOLD
    minHeight = dp(52)
    isClickable = true
    isFocusable = true
    setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f)
    setTextColor(if (forte) Mascote.ESCURO else Color.WHITE)
    setPadding(dp(16), dp(10), dp(16), dp(10))
    val cor = if (forte) Mascote.LIMAO else Color.argb(38, 255, 255, 255)
    background = RippleDrawable(ColorStateList.valueOf(Color.argb(60, 0, 0, 0)), fundo(cor, dp(26)), null)
    accessibilityDelegate = object : View.AccessibilityDelegate() {
        override fun onInitializeAccessibilityNodeInfo(host: View, info: AccessibilityNodeInfo) {
            super.onInitializeAccessibilityNodeInfo(host, info)
            info.className = "android.widget.Button"
        }
    }
}
