package piko.celular

import android.Manifest
import android.content.Intent
import android.graphics.Color
import android.os.Build
import android.provider.Settings
import android.text.InputType
import android.util.TypedValue
import android.widget.ArrayAdapter
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Spinner
import android.widget.Switch
import android.widget.Toast
import piko.nucleo.App
import piko.nucleo.Notificacao
import piko.nucleo.PedidoDoCliente
import piko.nucleo.Recado
import piko.nucleo.Regras
import piko.nucleo.erroDoRecado
import piko.nucleo.naoSeAgenda
import piko.nucleo.quandoFalado
import piko.nucleo.recadoPara
import java.time.LocalDateTime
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
        etapa(
            "O jeito fácil: conte ao Claude",
            "Diga a ele, por texto ou voz: “prepara o atendente do Piko”, quem atender, o que responder e o que deixar com você. Ele organiza e manda para " +
                "cá. Eu mostro o resumo, e só vale com o seu toque. Abaixo dá para ver e mudar tudo.",
            false,
        )
        falta()
        recado()
        val pode = e.texto.isNotBlank() && e.apps.isNotEmpty()
        val estado = when {
            e.pronto && !e.escolheu -> "Estou atendendo todo mundo. Para deixar de fora os contatos pessoais, diga abaixo quem atender."
            e.pronto -> "Estou atendendo só quem você escolheu." + if (e.sozinho) " Respondo sozinho, no horário." else " Eu sugiro, e você toca em Enviar."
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
        quem()
        pedido()
        if (e.texto.isNotBlank()) testar()
        sozinho()
        etapa(
            "Para onde vai a mensagem",
            "O que o cliente escreveu e o seu texto vão para a sua conta do Claude ou para a IA da sua chave. De quem não está na sua escolha, não vai nada. No plano grátis do Gemini, o Google pode usar o que recebe para melhorar os " +
                "produtos dele. Se isso for um problema, use uma chave paga. O que respondi fica no Registro, só neste celular.",
            false,
        )
    }

    /** O recado de quem está ocupado: o mesmo para todos, uma vez para cada um, e com hora para acabar. */
    private fun recado() {
        val r = config.recado
        val agora = LocalDateTime.now()
        if (r.vale(agora)) {
            val texto = "“${recadoPara(r.texto, "Ana")}”\n\nVai uma vez para cada um que escrever, e se desliga ${quandoFalado(r.ate!!, agora)}. Já foi para ${r.quantos}. " +
                "O atendente espera até lá."
            return etapa("Recado ligado", texto, false, "Desligar o recado" to { config.recado = Recado(); refazer() }, pronta = true)
        }
        val conversas = Nomes(this).todos().filter { Regras.conversa(it.pacote) && "whatsapp" in it.pacote }.distinctBy { it.pacote }
        if (conversas.isEmpty() || !OuvinteServico.permitido(this)) return
        quadro {
            addView(texto("Recado de ausência", 18f, forte = true))
            addView(
                texto(
                    "Vai dormir ou ficar ocupado? Quem escrever no WhatsApp recebe este recado, uma vez cada um, até a hora que você disser. Grupos não. " +
                        "{nome} vira o primeiro nome do contato na sua agenda.",
                    16f, cor = Painel.CLARO,
                ),
                embaixo(4),
            )
            val campo = campo(r.texto.ifEmpty { "Oi, {nome}! Agora não consigo falar, mas te respondo assim que puder." }, "", 3)
            addView(campo, embaixo(10))
            addView(texto("Até as… (hora de 0 a 23)", 16f, cor = Painel.CLARO), embaixo(8))
            val ate = campo("", "19", 1).apply { inputType = InputType.TYPE_CLASS_NUMBER }
            addView(ate, embaixo(4))
            addView(
                pilula("Ligar o recado", forte = false).apply {
                    setOnClickListener {
                        val dito = piko.nucleo.numaLinha(campo.text)
                        val hora = ate.text.toString().toIntOrNull()?.takeIf { it in 0..23 }
                        val erro = erroDoRecado(dito) ?: if (hora == null) "diga até que hora, de 0 a 23" else null
                        if (erro != null) return@setOnClickListener Toast.makeText(context, erro.replaceFirstChar { it.uppercase() }, Toast.LENGTH_LONG).show()
                        val ja = LocalDateTime.now()
                        val fim = ja.toLocalDate().atTime(hora!!, 0).let { if (it.isAfter(ja)) it else it.plusDays(1) }
                        config.recado = Recado(dito, conversas.map { it.pacote }.toSet(), fim, desde = System.currentTimeMillis())
                        refazer()
                    }
                },
                embaixo(10),
            )
        }
    }

    private fun falta() {
        if (config.tarefa.pronta && Atende.ia(config) != null) quadro {
            addView(texto("Quem pensa", 18f, forte = true))
            addView(chave("O Claude da minha conta", config.atendePeloPlano) { sim -> config.atendePeloPlano = sim; refazer() }, embaixo(6))
            addView(texto("Desligado, uso a sua chave: responde mais rápido, e é cobrado à parte.", 16f, cor = Painel.CLARO), embaixo(4))
        }
        if (!Atende.pensa(config)) {
            etapa(
                "Falta quem pensa",
                "Para usar o Claude da sua conta, crie a tarefa em “Conector do Claude”: precisa do plano Pro ou maior, e cada mensagem gasta um pouco do seu " +
                    "limite. Ou cole aqui uma chave do Gemini, que responde mais rápido.",
                false, "Criar a tarefa" to { abrir(Intent(this, ConectorActivity::class.java)) },
            )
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
                            Atende.parecer(this@AtendenteActivity, n).let { if (it.resposta.isEmpty()) "Deixaria com você: ${it.motivo}." else "Responderia: ${it.resposta}" }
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
                    "Só para quem você escolheu acima, e no horário. Eu aviso, espero 10 segundos com o botão de cancelar, e envio. Dinheiro, link e código sempre " +
                        "perguntam. Depois de cinco respostas em uma hora para a mesma pessoa, também.",
                    16f, cor = Painel.CLARO,
                ),
                embaixo(4),
            )
            addView(chave("Responder sozinho", e.sozinho) { sim -> mudar(config.escopo.copy(sozinho = sim)) }, embaixo(6))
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
                pilula("Guardar o horário", forte = false).apply {
                    setOnClickListener {
                        fun lida(c: EditText, senao: Int) = c.text.toString().toIntOrNull()?.takeIf { it in 0..23 } ?: senao
                        mudar(config.escopo.copy(de = lida(de, e.de), ate = lida(ate, e.ate)))
                    }
                },
                embaixo(10),
            )
        }
    }

    private fun quem() {
        val e = config.escopo
        quadro {
            addView(texto("Quem atender", 18f, forte = true))
            addView(
                texto(
                    "Só respondo a estas pessoas, e a mensagem das outras nem vai para a IA. A palavra vale para o nome salvo na sua agenda, no WhatsApp. " +
                        "No Instagram, ponha os nomes um a um: lá quem escolhe o nome é a outra pessoa.",
                    16f, cor = Painel.CLARO,
                ),
                embaixo(4),
            )
            addView(texto("Quem tem esta palavra no nome", 16f, cor = Painel.CLARO), embaixo(8))
            val palavra = campo(e.palavra, "O nome da empresa, por exemplo", 1)
            addView(palavra, embaixo(4))
            addView(texto("E estas pessoas, um nome por linha, igual ao da notificação", 16f, cor = Painel.CLARO), embaixo(8))
            val nomes = campo(e.contatos.joinToString("\n"), "Loja de Exemplo", 3)
            addView(nomes, embaixo(4))
            addView(texto("Nunca atender, um nome por linha", 16f, cor = Painel.CLARO), embaixo(8))
            val nunca = campo(e.nunca.joinToString("\n"), "", 2)
            addView(nunca, embaixo(4))
            addView(
                pilula("Guardar quem atender", forte = false).apply {
                    setOnClickListener {
                        fun lista(c: EditText) = c.text.lines().map { it.trim() }.filter { it.isNotEmpty() }.distinct()
                        mudar(config.escopo.copy(palavra = palavra.text.toString().trim(), contatos = lista(nomes), nunca = lista(nunca)))
                    }
                },
                embaixo(10),
            )
        }
    }

    private fun pedido() {
        val e = config.escopo
        quadro {
            addView(texto("Pedido que começa uma rotina", 18f, forte = true))
            addView(
                texto(
                    "O cliente pede, eu pergunto quantos, e com o número começo a rotina que você ensinou. Dele, só o nome e a quantidade entram nela. Acima do " +
                        "máximo, ou no segundo pedido do dia da mesma pessoa, pergunto a você. A rotina precisa da tela desbloqueada.",
                    16f, cor = Painel.CLARO,
                ),
                embaixo(4),
            )
            val rotinas = config.rotinas.map { it.nome }
            if (rotinas.isEmpty()) return@quadro addView(texto("Você ainda não ensinou nenhuma rotina.", 16f), embaixo(8))
            addView(texto("O que o cliente pede", 16f, cor = Painel.CLARO), embaixo(8))
            val assunto = campo(e.pedido.assunto, "Caixa emprestada, engradado", 1)
            addView(assunto, embaixo(4))
            addView(texto("A rotina", 16f, cor = Painel.CLARO), embaixo(8))
            val escolha = Spinner(context).apply {
                adapter = ArrayAdapter(context, android.R.layout.simple_spinner_dropdown_item, rotinas)
                setSelection(maxOf(0, rotinas.indexOf(e.pedido.rotina)))
                setBackgroundColor(Color.LTGRAY)
                minimumHeight = dp(48)
            }
            addView(escolha, embaixo(4))
            addView(texto("O máximo que vai sem perguntar", 16f, cor = Painel.CLARO), embaixo(8))
            val maximo = campo(if (e.pedido.maximo > 0) "${e.pedido.maximo}" else "", "10", 1).apply { inputType = InputType.TYPE_CLASS_NUMBER }
            addView(maximo, embaixo(4))
            addView(texto("O que dizer ao cliente quando terminar ({quantidade} vira o número)", 16f, cor = Painel.CLARO), embaixo(8))
            val fim = campo(e.pedido.confirmacao, "Prontinho, suas {quantidade} caixas foram liberadas.", 2)
            addView(fim, embaixo(4))
            addView(
                pilula("Guardar o pedido", forte = false).apply {
                    setOnClickListener {
                        val ate = maximo.text.toString().toIntOrNull() ?: 0
                        val qual = rotinas.getOrElse(escolha.selectedItemPosition) { "" }
                        if (config.rotinas.firstOrNull { it.nome == qual }?.let(::naoSeAgenda) == true) {
                            return@setOnClickListener Toast.makeText(context, "“$qual” mexe com dinheiro ou apaga algo, e isso não começa sozinho.", Toast.LENGTH_LONG).show()
                        }
                        mudar(config.escopo.copy(pedido = PedidoDoCliente(assunto.text.toString().trim(), qual, ate, fim.text.toString().trim())))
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
