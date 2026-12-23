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
import android.widget.Toast
import piko.nucleo.App
import piko.nucleo.Cartao
import piko.nucleo.Conversa
import piko.nucleo.Pessoa
import piko.nucleo.Presenca
import piko.nucleo.Regras
import piko.nucleo.Relator
import piko.nucleo.Resposta
import piko.nucleo.TELA_INICIAL
import piko.nucleo.corrige
import piko.nucleo.falado
import piko.nucleo.respostaFalada
import piko.nucleo.senhaFalada
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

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
    private val relator = Relator(config, dolar = config::dolar, guardar = Registro(servico)::guardar)
    private val conversa = Conversa(celular, this, config, this, relator) { config.cerebro(relator) }
    private var saindo = false // um banco está abrindo, e eu já estou de saída

    @Volatile
    private var icones = emptyMap<String, App>() // os aplicativos que me fazem sair, pelo nome do ícone

    private class Espera(val cartao: Cartao?) {
        val resposta = ArrayBlockingQueue<Resposta>(1)
        var explicou = false
    }

    private var espera: Espera? = null // a pergunta que espera a pessoa
    private var naMao = false // a pessoa está falando, escrevendo ou no menu
    private var depois: (() -> Unit)? = null // o que o Piko quis mostrar enquanto isso
    private var dito = "" // o que o Piko já disse neste pedido
    private var falta = "" // o que disso ainda não saiu em voz alta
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
        config.ligar = true
        VoltaServico.voltei(servico)
        painel.abrir()
        lerIcones()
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

    /** Um aplicativo veio para a frente: pelo ícone, por uma notificação ou por um link. */
    fun abriram(pacote: String) = darLugar(App(celular.nomes.de(pacote), pacote))

    /**
     * A pessoa tocou em alguma coisa. Se foi no ícone de um banco, ele vai abrir: saindo já, ele nem chega a me ver. O ícone pode
     * se chamar “Banco, 2 notificações”.
     */
    fun tocaram(onde: String, textos: List<CharSequence>) {
        if (icones.isEmpty() || celular.nomes.de(onde) != TELA_INICIAL) return
        textos.firstNotNullOfOrNull { icones[it.toString()] ?: icones[it.toString().substringBefore(',')] }?.let(::darLugar)
    }

    /** Se é um banco, eu me desligo antes, e ele abre sem mim. */
    private fun darLugar(app: App) {
        if (saindo || !Regras.saio(app, config.desligo)) return
        saindo = true
        celular.sairDeCena(app, "")
    }

    /** Me ligaram com um banco já aberto. Saio sem abrir de novo, para a pessoa não perder o que estava fazendo. */
    fun jaAberto(pacote: String) {
        if (saindo || !Regras.saio(App(celular.nomes.de(pacote), pacote), config.desligo)) return
        saindo = true
        Toast.makeText(servico, "Com o banco aberto eu fico desligado. ${Volta.como(servico)}.", Toast.LENGTH_LONG).show()
        VoltaServico.esperar(servico, pacote)
        servico.disableSelf()
    }

    fun lerIcones() {
        thread(name = "icones") { icones = celular.nomes.todos().filter { Regras.saio(it, config.desligo) }.associateBy { it.nome } }
    }

    fun trocarCerebro() = conversa.trocarCerebro()

    /** O Piko só mexe no painel quando a pessoa não está falando, escrevendo ou escolhendo no menu. */
    private fun mostrar(faz: () -> Unit) {
        if (naMao) depois = faz else faz()
    }

    // --- a pessoa chama ---

    private fun tocaram() {
        when {
            naMao -> recebeu("")
            voz.ouvindo -> voz.pararDeOuvir()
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
        voz.calar()
        principal.removeCallbacks(fecha)
        painel.mascote.estado = Mascote.Estado.REPOUSO
        naMao = true
        painel.menu(
            listOf(
                "Escrever um pedido" to {
                    mostrarTeclado(true)
                    painel.escrever(enviar = ::recebeu, desistir = { recebeu("") })
                },
                "Ajustes do Piko" to {
                    recebeu("")
                    abrirAjustes()
                },
                "Desligar o Piko" to {
                    config.ligar = false
                    servico.disableSelf()
                },
                "Fechar" to { recebeu("") },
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
        val pergunta = espera // com um cartão aberto, o microfone só espera um sim ou um não
        naMao = pergunta == null
        painel.mascote.estado = Mascote.Estado.OUVINDO
        if (pergunta == null) painel.dizer("Estou ouvindo…", "Cancelar", ::tocaram)
        if (BuildConfig.DEBUG) Espiao.abriuMicrofone()
        voz.ouvir(
            parcial = { if (pergunta == null) painel.dizer(it, "Cancelar", ::tocaram) },
            volume = { painel.mascote.nivel = it },
            fim = { texto, problema ->
                if (BuildConfig.DEBUG) Espiao.ouviu(texto, problema)
                painel.mascote.nivel = 0f
                if (pergunta == null) recebeu(texto, problema) else responderPorTexto(pergunta, texto)
            },
        )
    }

    /** O que a pessoa falou ou escreveu. Vazio quando ela desistiu ou não deu para entender. */
    private fun recebeu(texto: String, problema: String = "") {
        voz.pararDeOuvir()
        painel.mascote.nivel = 0f
        naMao = false
        val perguntou = espera // chegou enquanto a pessoa falava, e ela ainda não viu
        val faz = depois
        depois = null
        if (conversa.trabalhando) mostrarTeclado(false)
        when {
            texto.isNotBlank() -> {
                conversa.ouvir(texto)
                if (perguntou != null) responder(perguntou, Resposta.NAO) else if (conversa.trabalhando) passo("Entendi")
            }
            faz != null -> faz()
            conversa.trabalhando -> passo("Continuando")
            problema.isEmpty() -> descansar()
            else -> {
                painel.mascote.estado = Mascote.Estado.REPOUSO
                painel.dizer(problema, "Fechar", ::descansar)
                principal.postDelayed(fecha, 8000)
            }
        }
    }

    private fun responderPorTexto(qual: Espera, texto: String) {
        val cartao = qual.cartao ?: return
        val resposta = respostaFalada(texto, cartao)
        when {
            resposta != null -> responder(qual, if (resposta) Resposta.SIM else Resposta.NAO)
            corrige(texto) -> {
                conversa.ouvir(texto)
                responder(qual, Resposta.NAO)
            }
            // Falou outra coisa. Explica uma vez só: a conversa pode nem ser com ele.
            texto.isNotBlank() && !qual.explicou && podeResponderFalando(cartao) -> {
                qual.explicou = true
                voz.falar("Diga “${cartao.senhaFalada}”, ou “não” e o que mudar.")
                voz.quandoCalar { if (espera === qual) ouvir() }
            }
        }
    }

    private fun podeResponderFalando(cartao: Cartao) = !cartao.soToque && config.fala && voz.podeOuvir()

    /** Na versão de teste, um pedido vindo do computador no lugar da voz. */
    fun pedir(texto: String) {
        principal.removeCallbacks(fecha)
        espera?.let { responderPorTexto(it, texto) } ?: recebeu(texto)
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
        config.atualizarDolar()
        naTela {
            principal.removeCallbacks(fecha)
            voz.calar()
            dito = ""
            falta = ""
            mostrarTeclado(false) // aberto, ele taparia os botões que o Piko vai tocar
        }
    }

    override fun passo(texto: String) {
        naTela {
            if (espera != null) return@naTela
            mostrar {
                painel.mascote.estado = Mascote.Estado.PENSANDO
                painel.dizer("$texto…", "Parar", ::parar)
            }
        }
    }

    override fun dizer(frase: String) {
        if (BuildConfig.DEBUG) Espiao.disse(frase)
        naTela {
            dito = "$dito $frase".trim()
            falta = "$falta $frase".trim()
            mostrar(::contar)
        }
    }

    private fun contar() {
        painel.mascote.estado = Mascote.Estado.FALANDO
        painel.dizer(dito, if (conversa.trabalhando) "Parar" else "Fechar", ::calarEFechar)
        if (config.fala && falta.isNotEmpty()) voz.falar(falta)
        falta = ""
    }

    private fun calarEFechar() {
        naMao = false
        depois = null
        parar()
        descansar()
    }

    override fun terminou(esperaResposta: Boolean) {
        if (BuildConfig.DEBUG) Espiao.acabou()
        naTela {
            mostrarTeclado(true)
            mostrar {
                if (dito.isEmpty()) return@mostrar descansar()
                contar()
                voz.quandoCalar {
                    painel.mascote.estado = Mascote.Estado.REPOUSO
                    if (esperaResposta && voz.podeOuvir() && config.fala) ouvir() else principal.postDelayed(fecha, 4000L + dito.length * 50)
                }
            }
        }
    }

    // --- o que só a pessoa decide ---

    override fun autorizar(cartao: Cartao): Resposta {
        if (!ligado) return Resposta.NAO
        val nova = Espera(cartao)
        naTela {
            espera = nova
            mostrar { abrirCartao(nova, cartao) }
        }
        val resposta = nova.resposta.poll(3, TimeUnit.MINUTES) ?: Resposta.NAO
        naTela { fecharEspera(nova) }
        return resposta
    }

    private fun abrirCartao(nova: Espera, cartao: Cartao) {
        if (espera !== nova) return
        principal.removeCallbacks(fecha)
        voz.pararDeOuvir()
        voz.calar()
        painel.mascote.estado = Mascote.Estado.OUVINDO
        val falando = podeResponderFalando(cartao)
        painel.perguntar(cartao, if (falando) "Toque, ou diga “${cartao.senhaFalada}”" else "") { responder(nova, it) }
        if (config.fala) voz.falar(cartao.falado() + if (cartao.soToque) " Se estiver certo, toque no botão." else "")
        voz.quandoCalar { if (espera === nova && falando) ouvir() }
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
            espera = nova
            mostrar {
                if (espera !== nova) return@mostrar
                principal.removeCallbacks(fecha)
                voz.calar()
                mostrarTeclado(true)
                painel.mascote.estado = Mascote.Estado.REPOUSO
                painel.esperar(recado, terminei = { responder(nova, Resposta.SIM) }, desisti = { responder(nova, Resposta.NAO) })
                if (config.fala) voz.falar(recado)
            }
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
            if (!naMao) mostrarTeclado(false)
        }
        return terminou
    }
}
