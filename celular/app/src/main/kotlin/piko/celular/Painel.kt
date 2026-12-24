package piko.celular

import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Point
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.hardware.display.DisplayManager
import android.content.res.ColorStateList
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.text.InputType
import android.text.TextUtils
import android.util.TypedValue
import android.view.Display
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowInsets
import android.view.WindowManager
import android.view.WindowManager.LayoutParams
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import piko.nucleo.Cartao
import piko.nucleo.Resposta
import piko.nucleo.cortar
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import kotlin.math.hypot

/** O que o Piko mostra por cima dos aplicativos: o mascote e o painel de fala, onde fica o cartão de autorização. */
class Painel(private val servico: PikoServico, private val aoTocar: () -> Unit, private val aoSegurar: () -> Unit) {
    private val principal = Handler(Looper.getMainLooper())
    private val janelas = servico.getSystemService(WindowManager::class.java)
    private val telas = servico.getSystemService(DisplayManager::class.java)
    private val tela = telas.getDisplay(Display.DEFAULT_DISPLAY)
    private var medida = Rect()
    private val aoGirar = object : DisplayManager.DisplayListener {
        override fun onDisplayChanged(qual: Int) {
            principal.postDelayed({ if (mascote.isAttachedToWindow && inteira() != medida) girou() }, 300)
        }

        override fun onDisplayAdded(qual: Int) = Unit

        override fun onDisplayRemoved(qual: Int) = Unit
    }
    private val lado = servico.dp(76)
    val mascote = Mascote(servico)
    private val quadro = Quadro(servico)
    private val lugarDoMascote = parametros(lado, lado).apply {
        gravity = Gravity.TOP or Gravity.START
        flags = flags or LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH
    }
    private val lugarDoQuadro = parametros(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply {
        flags = flags or LayoutParams.FLAG_KEEP_SCREEN_ON
        windowAnimations = android.R.style.Animation_Toast
    }
    private var aberto = false
    private var largura = 480
    private var noAlto = false // o painel de agora pede: o teclado fica embaixo
    private val emCima get() = noAlto || naConversa
    private var fala: Pair<TextView, TextView>? = null // o texto e o botão, enquanto o painel é uma fala
    private var vez = 0
    private var voo: ValueAnimator? = null

    /** O mascote fica na tela mesmo sem o painel? */
    var fica = true
        set(sim) {
            field = sim
            mostrarMascote()
        }

    /** Com o celular bloqueado o mascote some: quem está com ele na mão pode não ser o dono. */
    var bloqueado = false
        set(sim) {
            field = sim
            mostrarMascote()
        }

    /** O Android está perguntando se instala ou permite algo: o mascote taparia o botão. */
    var perguntaDoAndroid = false
        set(sim) {
            field = sim
            mostrarMascote()
        }

    /** A pessoa está na conversa com o Claude. Embaixo, o painel taparia o campo onde ela escreve. */
    var naConversa = false
        set(sim) {
            if (field == sim) return
            field = sim
            if (!aberto) return
            girou()
            pousarNoQuadro()
        }

    /** A pessoa tocou em algum lugar fora do Piko. */
    val tocaramFora = AtomicBoolean(false)
    private val toquesMeus = AtomicInteger(0)
    private var toqueMeuAte = 0L
    private val meusToques = ArrayDeque<LongRange>() // quando toquei: num celular ocupado, o aviso de um toque chega bem depois dele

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
        medida = inteira()
        voltarParaCasa(voando = false)
        mostrarMascote()
        janelas.addView(mascote, lugarDoMascote)
        telas.registerDisplayListener(aoGirar, principal)
        quadro.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ -> if (aberto) pousarNoQuadro() }
    }

    fun encerrar() {
        telas.unregisterDisplayListener(aoGirar)
        fechar()
        if (mascote.isAttachedToWindow) janelas.removeView(mascote)
    }

    fun girou() {
        medida = inteira()
        if (!aberto) return voltarParaCasa(voando = false)
        janelas.updateViewLayout(quadro, posicionar())
        contarAoTeste()
    }

    /** Cada Android afasta as janelas das barras do seu jeito. Aqui elas contam a partir da tela inteira, e a folga é nossa. */
    private fun parametros(largura: Int, altura: Int) = LayoutParams(
        largura, altura, LayoutParams.TYPE_ACCESSIBILITY_OVERLAY, LayoutParams.FLAG_NOT_FOCUSABLE or LayoutParams.FLAG_NOT_TOUCH_MODAL, PixelFormat.TRANSLUCENT,
    ).apply {
        title = NOME
        fitInsetsTypes = 0
        layoutInDisplayCutoutMode = LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
    }

    /** Sem nenhuma tela do Piko aberta, o Android 11 não conta ao serviço que o celular girou. A própria tela sabe. */
    @Suppress("DEPRECATION") // o jeito novo pergunta ao serviço
    private fun inteira() = Point().also(tela::getRealSize).let { Rect(0, 0, it.x, it.y) }

    /** A tela sem as barras do sistema nem o recorte da câmera. */
    private fun livre(): Rect {
        val bordas = janelas.currentWindowMetrics.windowInsets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
        return inteira().let { Rect(it.left + bordas.left, it.top + bordas.top, it.right - bordas.right, it.bottom - bordas.bottom) }
    }

    private fun posicionar() = lugarDoQuadro.apply {
        val livre = livre()
        width = minOf(livre.width() - servico.dp(24), servico.dp(largura))
        gravity = (if (emCima) Gravity.TOP else Gravity.BOTTOM) or Gravity.CENTER_HORIZONTAL
        y = servico.dp(12) + if (emCima) livre.top - inteira().top else inteira().bottom - livre.bottom
    }

    /** Onde o painel fica, pela mesma conta: perguntar a ele, enquanto muda de lugar, devolve o de antes. */
    private fun ondeEstaOQuadro(): Rect {
        val esquerda = inteira().centerX() - quadro.width / 2
        val topo = if (emCima) livre().top + servico.dp(12) else livre().bottom - servico.dp(12) - quadro.height
        return Rect(esquerda, topo, esquerda + quadro.width, topo + quadro.height)
    }

    // --- o que aparece no painel ---

    /** Uma fala ou um andamento. Se já há uma na tela, só troca o texto: refazer o painel no meio de um toque em “Parar” perderia o toque. */
    fun dizer(texto: String, botao: String, aoApertar: () -> Unit) {
        val (escrito, aperta) = fala?.takeIf { it.second.text == botao } ?: (texto("", 18f) to botao(botao, forte = false) {}).also {
            mostrar {
                rolagem(it.first)
                linha(it.second)
            }
            fala = it
        }
        escrito.text = texto
        aperta.setOnClickListener { aoApertar() }
        contarAoTeste()
    }

    /** Uma pergunta do Claude. Quem não quer falar pelo mascote escreve. */
    fun responder(pergunta: String, escrever: () -> Unit, parar: () -> Unit) = mostrar {
        rolagem(texto(pergunta, 18f))
        linha(botao("Parar", forte = false, parar), botao("Escrever", forte = true, escrever))
    }

    /**
     * O que a pessoa já ensinou nesta aula. `fala` é a pergunta de agora, ou como continuar. Pequeno, porque ela precisa ver o aplicativo por
     * baixo: cabem o passo de agora e o de antes, e os outros se veem rolando.
     */
    fun aula(nome: String, passos: List<String>, fala: String, apagar: () -> Unit, terminar: () -> Unit) = mostrar(pequeno = true) {
        addView(texto("Aprendendo: $nome", 15f, forte = true).apply { ateLinhas(1) })
        val linhas = passos.mapIndexed { n, passo -> texto("${n + 1}. ${cortar(passo, 120)}", 15f, cor = if (n == passos.lastIndex) Color.WHITE else CLARO).apply {
                ateLinhas(2)
                setPadding(0, servico.dp(4), 0, 0)
            }
        }
        rolagem(*linhas.toTypedArray(), aoFim = true)
        if (fala.isNotEmpty()) addView(texto(fala, 15f, cor = CLARO), margem(4))
        val fim = botao("Terminar", forte = true, terminar)
        val botoes = if (passos.isEmpty()) listOf(fim) else listOf(botao("Apagar o último", forte = false, apagar), fim)
        botoes.forEach {
            it.minHeight = servico.dp(44)
            it.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            it.setPadding(servico.dp(8), servico.dp(4), servico.dp(8), servico.dp(4))
        }
        linha(*botoes.toTypedArray(), cima = 8)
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
            imeOptions = EditorInfo.IME_ACTION_SEND or EditorInfo.IME_FLAG_NO_EXTRACT_UI // deitado, o teclado cobriria a tela toda
        }
        addView(campo, LinearLayout.LayoutParams(-1, -2))
        linha(botao("Cancelar", forte = false, desistir), botao("Enviar", forte = true) { enviar(campo.text.toString()) })
        campo.requestFocus()
    }

    /**
     * O cartão de autorização. Cada botão só responde depois de a pessoa ter tido tempo de ver o que apareceu.
     * `dica` diz como responder falando, quando dá.
     */
    fun perguntar(cartao: Cartao, dica: String, responder: (Resposta) -> Unit) {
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
            if (cartao.sempre.isNotEmpty()) addView(botao(cartao.sempre, forte = false, decidir(Resposta.SEMPRE)), margem(8))
            if (dica.isNotEmpty()) addView(texto(dica, 14f, cor = CLARO).apply { gravity = Gravity.CENTER }, margem(10))
        }
        if (BuildConfig.DEBUG) Espiao.cartao(cartao)
    }

    /** Algo que vai sem perguntar. Devolve como contar os segundos: refazer o painel perderia um toque em “Cancelar”. */
    fun avisar(cartao: Cartao, cancelar: () -> Unit): (Long) -> Unit {
        val titulo = texto("", 21f, forte = true)
        mostrar {
            addView(titulo)
            rolagem(*cartao.detalhes.map { (rotulo, valor) -> detalhe(rotulo, valor, grande = false) }.toTypedArray())
            linha(botao("Cancelar", forte = false, cancelar))
        }
        return { faltam -> titulo.text = cartao.contando(faltam) }
    }

    private fun mostrar(emCima: Boolean = false, comTeclado: Boolean = false, pequeno: Boolean = false, montar: LinearLayout.() -> Unit) {
        fala = null
        quadro.removeAllViews()
        quadro.folga(if (pequeno) 12 else 20)
        largura = if (pequeno) 320 else 480
        quadro.montar()
        noAlto = emCima
        posicionar()
        lugarDoQuadro.flags = if (comTeclado) lugarDoQuadro.flags and LayoutParams.FLAG_NOT_FOCUSABLE.inv() else lugarDoQuadro.flags or LayoutParams.FLAG_NOT_FOCUSABLE
        lugarDoQuadro.softInputMode = if (comTeclado) LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE else LayoutParams.SOFT_INPUT_STATE_UNSPECIFIED
        if (aberto) janelas.updateViewLayout(quadro, lugarDoQuadro) else janelas.addView(quadro, lugarDoQuadro)
        aberto = true
        contarAoTeste()
    }

    private fun contarAoTeste() {
        if (!BuildConfig.DEBUG) return
        val este = ++vez
        principal.postDelayed({ if (aberto && este == vez) Espiao.painel(quadro, mascote) }, 800)
    }

    fun fechar() {
        if (!aberto) return
        aberto = false
        fala = null
        janelas.removeView(quadro)
        quadro.removeAllViews()
        mostrarMascote()
        voltarParaCasa(voando = fica)
        if (BuildConfig.DEBUG) principal.postDelayed({ if (!aberto) Espiao.fechou(mascote) }, 800)
    }

    // --- o mascote e o lugar dele ---

    private fun mostrarMascote() {
        mascote.visibility = if (!bloqueado && (fica && !perguntaDoAndroid || aberto)) View.VISIBLE else View.GONE
    }

    private fun voltarParaCasa(voando: Boolean = true) {
        val livre = livre()
        val y = livre.top + (livre.height() * casa.getFloat("casa_altura", 0.55f)).toInt()
        voar(if (casa.getBoolean("casa_esquerda", false)) livre.left else livre.right - lado, y.coerceIn(livre.top, livre.bottom - lado), voando)
    }

    /** Fica na beira do painel, para não tapar o que está escrito nele. */
    private fun pousarNoQuadro() {
        val onde = ondeEstaOQuadro()
        val y = if (emCima) onde.bottom - servico.dp(10) else onde.top - lado + servico.dp(12)
        voar(onde.right - lado - servico.dp(12), maxOf(y, livre().top), voando = mascote.isShown)
        mostrarMascote() // só agora, já no lugar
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
                MotionEvent.ACTION_OUTSIDE -> {
                    val meu = toquesMeus.get() > 0 || SystemClock.uptimeMillis() < toqueMeuAte || synchronized(meusToques) { meusToques.any { e.eventTime in it } }
                    if (!meu && !noQuadro(e)) tocaramFora.set(true)
                }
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
                    // Num celular ocupado, o aviso de que o dedo saiu atrasa. Quanto durou de verdade, só o próprio evento diz.
                    val curto = e.eventTime - e.downTime < ViewConfiguration.getLongPressTimeout()
                    if (arrastando) {
                        morarAqui()
                    } else if (e.action == MotionEvent.ACTION_UP && (!segurando || curto)) {
                        v.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
                        if (segurando) v.performClick() // fecha o menu, que abriu à toa
                        v.performClick()
                    }
                }
            }
            return true
        }

        /** O Android só conta o lugar do toque quando ele foi numa janela do próprio Piko. */
        private fun noQuadro(e: MotionEvent) = aberto && ondeEstaOQuadro().contains(e.rawX.toInt(), e.rawY.toInt())

        private fun morarAqui() {
            val livre = livre()
            casa.edit().putBoolean("casa_esquerda", lugarDoMascote.x + lado / 2 < livre.centerX())
                .putFloat("casa_altura", (lugarDoMascote.y - livre.top).toFloat() / livre.height()).apply()
            if (!aberto) voltarParaCasa()
        }
    }

    // --- quando o dedo é do Piko, e não da pessoa ---

    /**
     * O Android avisa o mascote de todo toque fora dele, e isso inclui os que o próprio Piko dá, até pela
     * acessibilidade. Os que chegam durante `faz`, e logo depois, não são da pessoa.
     */
    fun <T> tocando(faz: () -> T): T {
        toquesMeus.incrementAndGet()
        val comecei = SystemClock.uptimeMillis()
        try {
            return faz()
        } finally {
            synchronized(meusToques) {
                meusToques.addLast(comecei..SystemClock.uptimeMillis())
                if (meusToques.size > 20) meusToques.removeFirst()
            }
            // Na fila da linha principal, atrás do aviso: por mais ocupada que ela esteja, ele passa antes.
            principal.post {
                toqueMeuAte = SystemClock.uptimeMillis() + 400
                toquesMeus.decrementAndGet()
            }
        }
    }

    /** Enquanto o Piko toca na tela, o mascote e o painel deixam o toque passar. Chamado de outra linha de execução. */
    fun dedoDoPiko(comecou: Boolean) {
        dedoDoPikoAte = if (comecou) Long.MAX_VALUE else SystemClock.uptimeMillis() + 400
        naPrincipal {
            for ((vista, lugar) in listOf(mascote to lugarDoMascote, quadro to lugarDoQuadro)) {
                lugar.flags = if (comecou) lugar.flags or LayoutParams.FLAG_NOT_TOUCHABLE else lugar.flags and LayoutParams.FLAG_NOT_TOUCHABLE.inv()
                if (vista.isAttachedToWindow) janelas.updateViewLayout(vista, lugar)
            }
        }
        if (comecou) sairDoCaminho()
    }

    /** Uma janela leva um tempo para mudar de verdade, e mais ainda num celular ocupado. Quando ela deixa o toque passar, some desta lista. */
    private fun sairDoCaminho() {
        val limite = SystemClock.uptimeMillis() + 2000
        do Thread.sleep(50) while (SystemClock.uptimeMillis() < limite && servico.windows.any { it.type == AccessibilityWindowInfo.TYPE_ACCESSIBILITY_OVERLAY && it.title == NOME })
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
            // Outra janela por cima não pode fazer a pessoa tocar sem ver.
            filterTouchesWhenObscured = true
            accessibilityPaneTitle = "Piko"
        }

        fun folga(n: Int) = setPadding(servico.dp(n), servico.dp(n - 2), servico.dp(n), servico.dp(n - 2))

        /** O dedo do Piko nunca responde ao próprio cartão. */
        override fun onInterceptTouchEvent(e: MotionEvent) = SystemClock.uptimeMillis() < dedoDoPikoAte

        fun rolagem(vararg vistas: View, aoFim: Boolean = false) {
            val dentro = LinearLayout(context).apply { orientation = VERTICAL }
            vistas.forEach { dentro.addView(it) }
            val rola = object : ScrollView(context) {
                override fun onMeasure(largura: Int, altura: Int) = super.onMeasure(largura, MeasureSpec.makeMeasureSpec(if (aoFim) servico.dp(84) else livre().height() / 2, MeasureSpec.AT_MOST))
            }
            if (aoFim) rola.post { rola.fullScroll(View.FOCUS_DOWN) } // o passo novo é o que interessa
            addView(rola.apply { addView(dentro) }, LayoutParams(-1, -2))
        }

        fun linha(vararg botoes: View, cima: Int = 16) {
            val linha = LinearLayout(context)
            botoes.forEachIndexed { n, b ->
                linha.addView(b, LayoutParams(0, -2, 1f).apply { if (n > 0) marginStart = servico.dp(10) })
            }
            addView(linha, margem(cima))
        }
    }

    // `mostrar` monta dentro do quadro: estas duas só encaminham.
    private fun LinearLayout.rolagem(vararg vistas: View, aoFim: Boolean = false) = (this as Quadro).rolagem(*vistas, aoFim = aoFim)

    private fun LinearLayout.linha(vararg botoes: View, cima: Int = 16) = (this as Quadro).linha(*botoes, cima = cima)

    private fun TextView.ateLinhas(quantas: Int) {
        maxLines = quantas
        ellipsize = TextUtils.TruncateAt.END
    }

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
        private const val NOME = "Piko"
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
