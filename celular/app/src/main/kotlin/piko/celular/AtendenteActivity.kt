package piko.celular

import android.Manifest
import android.content.Intent
import android.graphics.Color
import android.os.Build
import android.provider.Settings
import android.text.InputType
import android.util.TypedValue
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Switch
import piko.nucleo.App
import piko.nucleo.Notificacao
import piko.nucleo.Regras
import kotlin.concurrent.thread

/** O que o atendente sabe, onde responde e quando pode ir sozinho. Só o dedo da pessoa muda isto. */
class AtendenteActivity : Pagina() {
    private lateinit var config: Config
    private var teste = ""

    override fun montar() {
        config = Config(this)
        val e = config.escopo
        lista.addView(texto("Atendente", 24f, forte = true))
        lista.addView(
            texto(
                "Chega uma mensagem, eu vejo se posso responder e aviso o que o cliente falou, com a resposta pronta. Grupos, bancos e códigos ficam de fora.",
                16f, cor = Painel.CLARO,
            ),
            embaixo(6),
        )
        falta()
        val pode = e.texto.isNotBlank() && e.apps.isNotEmpty()
        val estado = when {
            e.pronto -> "Estou atendendo." + if (e.sozinho) " Quem está na lista eu respondo sozinho." else " Eu sugiro, e você toca em Enviar."
            e.ligado || pode -> "Está desligado."
            else -> "Antes, escreva o que posso responder e escolha os aplicativos."
        }
        val ligar = (if (e.ligado) "Desligar" else "Ligar o atendente") to { mudar(config.escopo.copy(ligado = !e.ligado)) }
        if (e.ligado || pode) etapa("Atender mensagens", estado, !e.ligado, ligar, pronta = e.pronto) else etapa("Atender mensagens", estado, false)

        quadro {
            addView(texto("O que posso responder", 18f, forte = true))
            addView(
                texto(
                    "Escreva como se explicasse a um colega novo: o que dizer, e o que deixar para você. Só ponha o que o cliente pode saber.",
                    16f, cor = Painel.CLARO,
                ),
                embaixo(4),
            )
            val campo = campo(e.texto, "Entregamos de segunda a sábado, das 8 às 17.\nPedido mínimo: 10 unidades.\nDesconto e reclamação: deixar comigo.", 6)
            addView(campo, embaixo(10))
            addView(pilula("Guardar", forte = true).apply { setOnClickListener { mudar(config.escopo.copy(texto = campo.text.toString().trim())) } }, embaixo(10))
        }
        quadro {
            addView(texto("Onde", 18f, forte = true))
            val conversas = Nomes(context).todos().filter { Regras.conversa(it.pacote) }.distinctBy { it.pacote }
            if (conversas.isEmpty()) addView(texto("Não achei WhatsApp nem Instagram neste celular.", 16f, cor = Painel.CLARO))
            conversas.forEach { app ->
                addView(chave(app.nome, app.pacote in e.apps) { sim -> mudar(config.escopo.let { it.copy(apps = if (sim) it.apps + app.pacote else it.apps - app.pacote) }) }, embaixo(6))
            }
        }
        if (e.texto.isNotBlank()) testar()
        sozinho()
        etapa(
            "Para onde vai a mensagem",
            "O que o cliente escreveu e o seu texto vão para a IA da sua chave. No plano grátis do Gemini, o Google pode usar o que recebe para melhorar os " +
                "produtos dele. Se isso for um problema, use uma chave paga. O que respondi fica no Registro, só neste celular.",
            false,
        )
    }

    private fun falta() {
        if (Atende.ia(config) == null) {
            etapa("Falta a chave da IA", "Para atender sem você pedir, preciso de uma chave do Gemini ou do Claude. O plano do Claude só pensa quando você pede.", false)
            quadro {
                val campo = campo("", "Chave do Gemini", 1)
                campo.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
                addView(campo)
                addView(
                    pilula("Guardar a chave", forte = true).apply {
                        setOnClickListener {
                            if (campo.text.isNotBlank()) config.guardarChave("gemini", campo.text.toString())
                            refazer()
                        }
                    },
                    embaixo(10),
                )
            }
        }
        if (!OuvinteServico.permitido(this)) {
            val pedido = Intent(Settings.ACTION_NOTIFICATION_LISTENER_DETAIL_SETTINGS)
                .putExtra(Settings.EXTRA_NOTIFICATION_LISTENER_COMPONENT_NAME, OuvinteServico.componente(this).flattenToString())
            etapa("Falta ler as notificações", "É por elas que a mensagem chega a mim, e que a resposta vai.", true, "Permitir" to { abrir(pedido) })
        }
        if (Build.VERSION.SDK_INT >= 33 && !tem(Manifest.permission.POST_NOTIFICATIONS)) {
            etapa("Falta poder avisar", "É no aviso que você vê o que o cliente falou e toca em Enviar.", true, "Permitir" to { pedir(Manifest.permission.POST_NOTIFICATIONS) })
        }
    }

    private fun testar() = quadro {
        addView(texto("Testar", 18f, forte = true))
        addView(texto("Escreva como um cliente. Eu mostro o que responderia, e nada é enviado.", 16f, cor = Painel.CLARO), embaixo(4))
        val campo = campo("", "Vocês entregam no sábado?", 2)
        addView(campo, embaixo(10))
        addView(
            pilula("Ver a resposta", forte = false).apply {
                setOnClickListener {
                    val pergunta = campo.text.toString().trim()
                    if (pergunta.isEmpty()) return@setOnClickListener
                    text = "Pensando…"
                    isEnabled = false
                    thread(name = "teste-do-atendente") {
                        val veio = try {
                            val n = Notificacao(App("WhatsApp", "com.whatsapp"), "Cliente", listOf(pergunta), true, "teste")
                            Atende.ia(config)?.parecer(config.escopo, n)?.let { if (it.resposta.isEmpty()) "Deixaria com você: ${it.motivo}." else "Responderia: ${it.resposta}" } ?: "Falta a chave da IA."
                        } catch (erro: RuntimeException) {
                            "Não deu: ${erro.message}."
                        }
                        runOnUiThread { teste = "“$pergunta”\n$veio"; if (!isDestroyed) refazer() }
                    }
                }
            },
            embaixo(10),
        )
        if (teste.isNotEmpty()) addView(texto(teste, 16f), embaixo(10))
    }

    private fun sozinho() {
        val e = config.escopo
        quadro {
            addView(texto("Responder sozinho", 18f, forte = true))
            addView(
                texto(
                    "Só para quem está na lista e no horário. Eu aviso, espero 10 segundos com o botão de cancelar, e envio. Dinheiro, link e código sempre " +
                        "perguntam. Depois de cinco respostas em uma hora para a mesma pessoa, também.",
                    16f, cor = Painel.CLARO,
                ),
                embaixo(4),
            )
            addView(chave("Responder sozinho", e.sozinho) { sim -> mudar(config.escopo.copy(sozinho = sim)) }, embaixo(6))
            addView(texto("Quem, um nome por linha, igual ao que aparece na notificação", 16f, cor = Painel.CLARO), embaixo(8))
            val nomes = campo(e.contatos.joinToString("\n"), "Loja de Exemplo", 3)
            addView(nomes, embaixo(4))
            addView(texto("Das… até as… (horas de 0 a 23; iguais é o dia todo)", 16f, cor = Painel.CLARO), embaixo(8))
            fun hora(n: Int) = campo("$n", "", 1).apply { inputType = InputType.TYPE_CLASS_NUMBER }
            val de = hora(e.de)
            val ate = hora(e.ate)
            addView(
                LinearLayout(context).apply {
                    addView(de, LinearLayout.LayoutParams(0, -2, 1f))
                    addView(ate, LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(10) })
                },
                embaixo(4),
            )
            addView(
                pilula("Guardar a lista e o horário", forte = false).apply {
                    setOnClickListener {
                        fun lida(c: EditText, senao: Int) = c.text.toString().toIntOrNull()?.takeIf { it in 0..23 } ?: senao
                        val quem = nomes.text.lines().map { it.trim() }.filter { it.isNotEmpty() }.distinct()
                        mudar(config.escopo.copy(contatos = quem, de = lida(de, e.de), ate = lida(ate, e.ate)))
                    }
                },
                embaixo(10),
            )
        }
    }

    private fun mudar(novo: piko.nucleo.Escopo) {
        config.escopo = novo
        refazer()
    }

    private fun chave(nome: String, ligada: Boolean, faz: (Boolean) -> Unit) = Switch(this).apply {
        text = nome
        isChecked = ligada
        setTextColor(Color.WHITE)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f)
        minHeight = dp(48)
        setOnCheckedChangeListener { _, sim -> faz(sim) }
    }

    private fun campo(valor: String, exemplo: String, linhas: Int) = EditText(this).apply {
        setText(valor)
        hint = exemplo
        setTextColor(Color.WHITE)
        setHintTextColor(Painel.CLARO)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f)
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or if (linhas > 1) InputType.TYPE_TEXT_FLAG_MULTI_LINE else 0
        minLines = linhas
        gravity = android.view.Gravity.TOP
    }
}
