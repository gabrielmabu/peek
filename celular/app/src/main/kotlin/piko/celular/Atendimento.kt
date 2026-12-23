package piko.celular

import android.accessibilityservice.AccessibilityService
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.View
import piko.nucleo.Cartao
import piko.nucleo.Conversa
import piko.nucleo.Pessoa
import piko.nucleo.Presenca
import piko.nucleo.Resposta
import piko.nucleo.falado
import piko.nucleo.respostaFalada
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit

/**
 * Junta o mascote, o painel, a voz e a conversa. A conversa trabalha em outra linha de execução e chama os métodos de
 * Presenca e Pessoa; tudo o que mexe na tela volta para a principal.
 */
class Atendimento(private val servico: PikoServico) : Presenca, Pessoa {
    private val principal = Handler(Looper.getMainLooper())
    val config = Config(servico)
    private val painel = Painel(servico, ::tocaram, ::seguraram)
    private val voz = Voz(servico)
    val celular = Celular(servico, painel)
    private val conversa = Conversa(celular, this, config, this, config::cerebro)

    private class Espera(val cartao: Cartao?) {
        val resposta = ArrayBlockingQueue<Resposta>(1)
    }

    private var espera: Espera? = null // o que está aberto, esperando a pessoa
    private var dito = "" // o que o Piko já disse neste pedido
    private val fecha = Runnable { descansar() }

    @Volatile
    private var ligado = false

    /** Com o celular bloqueado o mascote some: quem está com ele na mão pode não ser o dono. */
    private val bloqueio = object : BroadcastReceiver() {
        override fun onReceive(contexto: Context, aviso: Intent) {
            val bloqueado = aviso.action == Intent.ACTION_SCREEN_OFF || (aviso.action == Intent.ACTION_SCREEN_ON && celular.bloqueado())
            if (bloqueado) calarEFechar()
            painel.mascote.visibility = if (bloqueado) View.GONE else View.VISIBLE
        }
    }

    fun abrir() {
        ligado = true
        painel.abrir()
        val avisos = IntentFilter(Intent.ACTION_SCREEN_OFF).apply {
            addAction(Intent.ACTION_SCREEN_ON)
            addAction(Intent.ACTION_USER_PRESENT)
        }
        servico.registerReceiver(bloqueio, avisos)
        if (BuildConfig.DEBUG) principal.postDelayed({ Espiao.ligado(painel.mascote) }, 800)
    }

    fun encerrar() {
        ligado = false
        servico.unregisterReceiver(bloqueio)
        parar()
        principal.removeCallbacks(fecha)
        voz.encerrar()
        painel.encerrar()
    }

    /** O que vem da conversa pode chegar depois de o serviço desligar. Aí não há mais tela para mexer. */
    private fun naTela(faz: () -> Unit) {
        principal.post { if (ligado) faz() }
    }

    fun girou() = painel.girou()

    fun trocarCerebro() = conversa.trocarCerebro()

    // --- a pessoa chama ---

    private fun tocaram() {
        when {
            voz.ouvindo -> {
                voz.pararDeOuvir()
                semResposta("")
            }
            espera != null && espera?.cartao?.soToque != false -> Unit // senha e dinheiro não se resolvem por voz
            else -> {
                voz.calar()
                ouvir()
            }
        }
    }

    private fun seguraram() {
        if (espera != null) return
        voz.pararDeOuvir()
        painel.menu(
            listOf(
                "Escrever um pedido" to { painel.escrever(::pedir) },
                "Ajustes do Piko" to {
                    painel.fechar()
                    abrirAjustes()
                },
                "Desligar o Piko" to { servico.disableSelf() },
            ),
        )
    }

    private fun abrirAjustes() = servico.startActivity(Intent(servico, InicioActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))

    private fun ouvir() {
        principal.removeCallbacks(fecha)
        if (config.fala) voz.preparar()
        if (!voz.podeOuvir()) {
            painel.dizer("Preciso do microfone para ouvir você.", "Abrir o Piko") {
                painel.fechar()
                abrirAjustes()
            }
            return
        }
        painel.mascote.estado = Mascote.Estado.OUVINDO
        if (espera == null) painel.dizer("Estou ouvindo…", "Cancelar", ::tocaram)
        voz.ouvir(
            parcial = { if (espera == null) painel.dizer(it, "Cancelar", ::tocaram) },
            volume = { painel.mascote.nivel = it },
            fim = { texto, problema -> if (texto.isEmpty()) semResposta(problema) else entendeu(texto) },
        )
    }

    /** O microfone fechou sem um pedido. Volta ao que estava acontecendo. */
    private fun semResposta(problema: String) {
        painel.mascote.nivel = 0f
        when {
            espera != null -> Unit
            conversa.trabalhando -> passo("Continuando")
            problema.isEmpty() -> descansar()
            else -> {
                painel.mascote.estado = Mascote.Estado.REPOUSO
                painel.dizer(problema, "Fechar", ::descansar)
                principal.postDelayed(fecha, 8000)
            }
        }
    }

    private fun entendeu(texto: String) {
        painel.mascote.nivel = 0f
        val aberta = espera
        when {
            aberta?.cartao == null -> pedir(texto)
            else -> respostaFalada(texto, aberta.cartao)?.let { responder(aberta, if (it) Resposta.SIM else Resposta.NAO) }
        }
    }

    /** Um pedido falado, escrito ou, na versão de teste, vindo do computador. */
    fun pedir(texto: String) {
        principal.removeCallbacks(fecha)
        val aberta = espera
        if (aberta?.cartao != null) return entendeu(texto)
        if (conversa.trabalhando) passo("Entendi")
        conversa.ouvir(texto)
    }

    private fun parar() {
        conversa.parar()
        espera?.resposta?.offer(Resposta.NAO)
        voz.pararDeOuvir()
        voz.calar()
    }

    private fun descansar() {
        principal.removeCallbacks(fecha)
        painel.mascote.estado = Mascote.Estado.REPOUSO
        painel.fechar()
    }

    // --- a conversa conta o que está fazendo ---

    private fun mostrarTeclado(sim: Boolean) {
        val modo = if (sim) AccessibilityService.SHOW_MODE_AUTO else AccessibilityService.SHOW_MODE_HIDDEN
        servico.softKeyboardController.setShowMode(modo)
    }

    override fun comecou() {
        naTela {
            principal.removeCallbacks(fecha)
            voz.calar()
            dito = ""
            mostrarTeclado(false) // aberto, ele taparia os botões que o Piko vai tocar
        }
    }

    override fun passo(texto: String) {
        naTela {
            if (espera != null || voz.ouvindo) return@naTela
            painel.mascote.estado = Mascote.Estado.PENSANDO
            painel.dizer("$texto…", "Parar", ::parar)
        }
    }

    override fun dizer(frase: String) {
        if (BuildConfig.DEBUG) Espiao.disse(frase)
        naTela {
            dito = "$dito $frase".trim()
            painel.mascote.estado = Mascote.Estado.FALANDO
            painel.dizer(dito, if (conversa.trabalhando) "Parar" else "Fechar", ::calarEFechar)
            if (config.fala) voz.falar(frase)
        }
    }

    private fun calarEFechar() {
        parar()
        descansar()
    }

    override fun terminou(esperaResposta: Boolean) {
        if (BuildConfig.DEBUG) Espiao.acabou()
        naTela {
            mostrarTeclado(true)
            if (dito.isEmpty()) return@naTela descansar()
            painel.dizer(dito, "Fechar", ::calarEFechar)
            voz.quandoCalar {
                painel.mascote.estado = Mascote.Estado.REPOUSO
                if (esperaResposta && voz.podeOuvir() && config.fala) ouvir() else principal.postDelayed(fecha, 4000L + dito.length * 50)
            }
        }
    }

    // --- o que só a pessoa decide ---

    override fun autorizar(cartao: Cartao): Resposta {
        if (!ligado) return Resposta.NAO
        val nova = Espera(cartao)
        naTela { abrirCartao(nova, cartao) }
        val resposta = nova.resposta.poll(3, TimeUnit.MINUTES) ?: Resposta.NAO
        naTela { fecharEspera(nova) }
        return resposta
    }

    private fun abrirCartao(nova: Espera, cartao: Cartao) {
        principal.removeCallbacks(fecha)
        voz.pararDeOuvir()
        voz.calar()
        espera = nova
        painel.mascote.estado = Mascote.Estado.OUVINDO
        painel.perguntar(cartao) { responder(nova, it) }
        if (config.fala) voz.falar(cartao.falado() + if (cartao.soToque) " Se estiver certo, toque no botão." else "")
        voz.quandoCalar { if (espera === nova && !cartao.soToque && config.fala && voz.podeOuvir()) ouvir() }
    }

    private fun responder(qual: Espera, resposta: Resposta) {
        qual.resposta.offer(resposta)
        fecharEspera(qual)
    }

    private fun fecharEspera(qual: Espera) {
        if (espera !== qual) return
        espera = null
        voz.pararDeOuvir()
        voz.calar()
        if (conversa.trabalhando) passo("Continuando")
    }

    override fun esperar(recado: String, pronto: () -> Boolean): Boolean {
        val nova = Espera(null)
        naTela {
            principal.removeCallbacks(fecha)
            voz.calar()
            espera = nova
            mostrarTeclado(true)
            painel.mascote.estado = Mascote.Estado.REPOUSO
            painel.esperar(recado, terminei = { responder(nova, Resposta.SIM) }, desisti = { responder(nova, Resposta.NAO) })
            if (config.fala) voz.falar(recado)
        }
        val limite = SystemClock.uptimeMillis() + 5 * 60_000
        var terminou = false
        while (ligado && SystemClock.uptimeMillis() < limite) {
            val resposta = nova.resposta.poll(700, TimeUnit.MILLISECONDS)
            if (resposta != null || pronto()) {
                terminou = resposta != Resposta.NAO
                break
            }
        }
        naTela {
            fecharEspera(nova)
            mostrarTeclado(false)
        }
        return terminou
    }
}
