package piko.celular

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.os.SystemClock
import android.view.View
import kotlin.math.sin

/**
 * O mesmo mascote do computador. Desenho: canvas "Mascote do assistente virtual", do Burgo.
 * O corpo é um balão de fala e as orelhas dizem o estado.
 */
class Mascote(contexto: Context) : View(contexto) {
    enum class Estado { REPOUSO, OUVINDO, PENSANDO, FALANDO }

    var estado = Estado.REPOUSO
        set(novo) {
            field = novo
            invalidate()
        }

    /** A altura da voz, de 0 a 1. */
    var nivel = 0f
    private var suave = 0f
    private val comeco = SystemClock.uptimeMillis()
    private val tinta = Paint(Paint.ANTI_ALIAS_FLAG)
    private val traco = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 6f
        strokeCap = Paint.Cap.ROUND
        color = ESCURO
    }

    init {
        contentDescription = "Piko. Toque para falar, segure para mais opções"
        defaultFocusHighlightEnabled = false // com um teclado, o Android desenharia um quadrado atrás dele
    }

    override fun onDraw(tela: Canvas) {
        val mexe = estado != Estado.REPOUSO && ValueAnimator.areAnimatorsEnabled()
        val t = if (mexe) (SystemClock.uptimeMillis() - comeco) / 1000f else 0f
        val alvo = if (estado == Estado.FALANDO) 0.5f + 0.5f * sin(t * 9) else nivel
        suave += (alvo - suave) * 0.35f
        val lado = minOf(width, height) / 240f
        tela.save()
        tela.scale(lado, lado)
        desenhar(tela, t, suave.coerceIn(0f, 1f))
        tela.restore()
        if (mexe && isShown) postInvalidateDelayed(33)
    }

    private fun desenhar(tela: Canvas, t: Float, nivel: Float) {
        val balanco = sin(t * 1.8f) * 3
        val (esquerda, direita) = when (estado) {
            Estado.REPOUSO -> -36f + balanco to 36f - balanco
            Estado.OUVINDO -> -15f - nivel * 5 to 15f + nivel * 5
            Estado.PENSANDO -> -14f + balanco to 66f + balanco * 2
            Estado.FALANDO -> -30f - nivel * 12 to 30f + nivel * 12
        }
        val tamanho = if (estado == Estado.OUVINDO) 1 + nivel * 0.18f else 1f
        val respiro = if (estado == Estado.FALANDO) nivel * 0.03f else sin(t * 2) * 0.012f
        tela.save()
        tela.rotate(if (estado == Estado.PENSANDO) 5f else if (estado == Estado.OUVINDO) sin(t * 1.5f) * 3 else 0f, 120f, 190f)
        tela.scale(1 - respiro * 0.6f, 1 + respiro, 120f, 200f)
        for ((x, giro) in listOf(82f to esquerda, 158f to direita)) {
            tela.save()
            tela.translate(x, 84f)
            tela.rotate(giro)
            tela.scale(tamanho, tamanho)
            tela.drawPath(ORELHA, tinta.apply { color = LIMAO })
            tela.drawPath(MIOLO, tinta.apply { color = ROXO })
            tela.restore()
        }
        tela.drawPath(CORPO, tinta.apply { color = LIMAO })
        rosto(tela, t, nivel)
        tela.restore()
    }

    private fun rosto(tela: Canvas, t: Float, nivel: Float) {
        val pensa = estado == Estado.PENSANDO
        val pisca = t > 0 && t % 3.7f < 0.13f
        val altura = if (pisca) 2f else if (estado == Estado.OUVINDO) 17f else 14f
        tela.save()
        if (pensa) tela.translate(9f, -11f)
        for (x in listOf(93f, 147f)) {
            tela.drawOval(x - 11, 128 - altura, x + 11, 128 + altura, tinta.apply { color = ESCURO })
            if (!pisca) tela.drawCircle(x + 4, 122f, 3.6f, tinta.apply { color = Color.WHITE })
        }
        tela.restore()
        when {
            estado == Estado.FALANDO -> tela.drawOval(107f, 159 - nivel * 13, 133f, 165 + nivel * 13, tinta.apply { color = ESCURO })
            pensa -> tela.drawPath(BOCA_PENSANDO, traco)
            else -> tela.drawPath(BOCA, traco)
        }
    }

    companion object {
        val LIMAO = Color.parseColor("#C9F24D")
        val ROXO = Color.parseColor("#6A4DFF")
        val ESCURO = Color.parseColor("#17132B")

        private fun curvas(x: Float, y: Float, vararg p: Float) = Path().apply {
            moveTo(x, y)
            for (i in p.indices step 6) cubicTo(p[i], p[i + 1], p[i + 2], p[i + 3], p[i + 4], p[i + 5])
            close()
        }

        private fun arco(ax: Float, ay: Float, cx: Float, cy: Float, bx: Float, by: Float) = Path().apply {
            moveTo(ax, ay)
            quadTo(cx, cy, bx, by)
        }

        private val ORELHA = curvas(-18f, 14f, -36f, -20f, -27f, -55f, 0f, -70f, 27f, -55f, 36f, -20f, 18f, 14f)
        private val MIOLO = curvas(-8f, 4f, -18f, -18f, -14f, -40f, 0f, -51f, 14f, -40f, 18f, -18f, 8f, 4f)
        private val CORPO = curvas(
            120f, 62f, 166f, 62f, 198f, 92f, 198f, 132f, 198f, 172f, 166f, 200f, 122f, 200f, 108f, 200f, 96f, 197f, 86f, 192f, 76f, 202f,
            62f, 208f, 46f, 208f, 56f, 198f, 58f, 186f, 54f, 172f, 46f, 160f, 42f, 147f, 42f, 132f, 42f, 92f, 74f, 62f, 120f, 62f,
        )
        private val BOCA = arco(107f, 156f, 120f, 169f, 133f, 156f)
        private val BOCA_PENSANDO = arco(112f, 161f, 121f, 159.5f, 130f, 158f)
    }
}
