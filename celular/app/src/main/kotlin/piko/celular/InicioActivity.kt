package piko.celular

import android.Manifest
import android.app.AlertDialog
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.Settings
import android.text.InputType
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Switch
import piko.nucleo.App
import piko.nucleo.Chamado
import piko.nucleo.DA_ROTINA
import piko.nucleo.PARA_APRENDER
import piko.nucleo.Regras
import piko.nucleo.chamado
import piko.nucleo.comoPedir
import piko.nucleo.gastoEmReais
import piko.nucleo.nomeOuvido
import piko.nucleo.normalizar
import piko.nucleo.quandoFalado
import piko.nucleo.serveDeApelido
import java.time.LocalDateTime
import kotlin.concurrent.thread

/** A tela do Piko: o que falta para ele funcionar, os ajustes e o que ele guardou. */
class InicioActivity : Pagina() {
    private lateinit var config: Config
    private var instalados = emptyList<App>()
    private var procurando = "" // o que dizer da procura de versão nova

    override fun onCreate(guardado: Bundle?) {
        super.onCreate(guardado)
        config = Config(this)
        config.atualizarDolar()
        Atualiza.marcar(this)
        thread(name = "aplicativos") {
            val lidos = Nomes(this).todos().distinctBy { it.pacote }.sortedBy { normalizar(it.nome) }
            runOnUiThread {
                instalados = lidos
                if (!isDestroyed) refazer()
            }
        }
    }

    /** Quem abre o Piko quer usar. Se ela fez a liberação, ele se liga, a não ser que ela o tenha desligado pelo menu. */
    override fun onResume() {
        if (PikoServico.vivo == null && config.ligar && Volta.liberada(this)) Volta.ligar(this)
        super.onResume()
    }

    override fun montar() {
        cabecalho()
        titulo("Para começar")
        val pronto = PikoServico.vivo != null && (Volta.sozinha(this) || config.semLiberacao)
        if (!pronto) passo("Preparar o celular", "Dois passos, sem cabo e sem computador. Eu mostro um por vez.", false, "Começar", ::preparar)
        val plano = config.ia == Config.PLANO
        val escolhida = plano || config.temIa
        passo(
            "Inteligência artificial",
            if (escolhida) "Usando ${IAS.getValue(config.ia).nome}." else "Escolha quem vai pensar por ele.",
            escolhida, if (escolhida) "Trocar" else "Escolher", ::escolherIa,
        )
        if (plano) {
            passo(
                "Conector do Claude",
                when {
                    !config.temIa -> "Falta ligar o Claude a mim. São uns passos, uma vez só."
                    config.tarefa.pronta -> "O Claude já me achou. Fale comigo, ou peça na conversa com ele."
                    else -> "O Claude já me achou. Fale comigo, e eu abro uma conversa nova com o seu pedido. Para nem abrir o aplicativo dele, toque em Ver."
                },
                if (config.temIa) null else false, if (config.temIa) "Ver" else "Ligar", ::abrirConector,
            )
        }
        val escuta = config.peloNome && Build.VERSION.SDK_INT >= Escuta.ANDROID
        val abre = when {
            escuta -> "Fica aberto com a tela acesa, esperando o meu nome."
            config.boneco -> "Só abre quando você toca no boneco ou quando eu faço uma pergunta."
            else -> "Só abre quando eu faço uma pergunta."
        }
        passo("Microfone", abre, tem(Manifest.permission.RECORD_AUDIO), "Permitir") { pedir(Manifest.permission.RECORD_AUDIO) }
        val vivo = PikoServico.vivo
        if (vivo != null) {
            etapa("Ver e tocar na tela", "É o que deixa o Piko usar os aplicativos por você.", false, "Desligar" to vivo::desligar, pronta = true)
        } else if (PikoServico.permitido(this) && !Volta.liberada(this)) {
            passo("Ver e tocar na tela", "O celular me parou, mas a chave ficou ligada. Na tela que vai abrir, desligue o Piko e ligue de novo.", false, "Abrir", ::abrirAcessibilidade)
        } else {
            passo("Ver e tocar na tela", "É o que deixa o Piko usar os aplicativos por você.", false, "Ligar", ::explicarAcessibilidade)
            if (!Volta.liberada(this)) ajudaDaAcessibilidade()
        }
        partidaAutomatica()?.let { tela ->
            etapa(
                "Continuar ligado",
                "Este celular me desliga quando você fecha os aplicativos. Na lista, ligue o Piko. Depois, na página do Piko, abra a economia de bateria e " +
                    "escolha “Sem restrições”.",
                false, "Abrir a lista" to { abrir(tela) }, "Abrir a página do Piko" to { abrir(paginaDoAplicativo()) },
            )
        }

        comOBanco()

        titulo("Se quiser")
        passo(
            "Boneco na tela",
            if (config.boneco) "Ele fica por cima dos aplicativos, e é só tocar nele para falar comigo." else
                "Está escondido, e eu continuo ligado. Ele só aparece enquanto eu trabalho, junto do botão de parar.",
            null, if (config.boneco) "Esconder" else "Mostrar",
        ) {
            config.boneco = !config.boneco
            PikoServico.vivo?.atendimento?.mostrarBoneco()
            refazer()
        }
        passo("Contatos", "Para achar “a Maria” pelo nome. O número não vai para a IA.", tem(Manifest.permission.READ_CONTACTS), "Permitir") { pedir(Manifest.permission.READ_CONTACTS) }
        passo("Arquivos", "Para achar, enviar e mandar para a lixeira fotos e documentos. Ele nunca apaga sem o seu dedo.", Environment.isExternalStorageManager(), "Permitir") {
            abrir(Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, Uri.parse("package:$packageName")))
        }
        if (Build.VERSION.SDK_INT >= 33) {
            passo("Avisos", "Para mostrar que estou desligado enquanto o banco está aberto, e como me ligar.", tem(Manifest.permission.POST_NOTIFICATIONS), "Permitir") { pedir(Manifest.permission.POST_NOTIFICATIONS) }
        }
        val lista = Intent(Settings.ACTION_NOTIFICATION_LISTENER_DETAIL_SETTINGS)
            .putExtra(Settings.EXTRA_NOTIFICATION_LISTENER_COMPONENT_NAME, OuvinteServico.componente(this).flattenToString())
        passo(
            "Ler e responder notificações", "Para responder sem abrir o aplicativo, e para começar algo quando uma chega. Só leio quando você pede ou deixa o atendente ligado. Banco e código ficam de fora.",
            OuvinteServico.permitido(this), "Permitir",
        ) { abrir(lista) }
        passo("Lugares", "Para começar algo quando você chega ou sai. Escolha “Permitir o tempo todo”. O lugar fica no celular.", Lugares.permitido(this), "Permitir") {
            pedir(if (tem(Manifest.permission.ACCESS_FINE_LOCATION)) Manifest.permission.ACCESS_BACKGROUND_LOCATION else Manifest.permission.ACCESS_FINE_LOCATION)
        }
        passo(
            "Atendente", if (config.recado.vale(java.time.LocalDateTime.now())) "O seu recado está ligado." else if (config.escopo.pronto) "Atendendo as mensagens que chegam." else "Quando chega mensagem no WhatsApp ou no Instagram, sugiro a resposta, só no que você deixar.",
            null, if (config.escopo.pronto) "Ver" else "Preparar",
        ) { abrir(Intent(this, AtendenteActivity::class.java)) }
        chamarPeloNome()
        passo("Voz do Piko", if (config.fala) "Ele responde falando." else "Ele responde só por escrito.", null, if (config.fala) "Desligar" else "Ligar") {
            config.fala = !config.fala
            refazer()
        }
        val gasto = config.gastoDeHoje
        passo(
            "Registro", "O que ele fez em cada pedido, quanto demorou e quanto custou." + if (gasto > 0) " Hoje foi ${gastoEmReais(gasto, config.dolar)}, pelo preço cheio da IA e sem impostos." else "",
            null, "Ver",
        ) { abrir(Intent(this, RegistroActivity::class.java)) }
        versao()
        agendadas()
        ensinadas()
        guardadas()
        comoUsar()
    }

    private fun versao() {
        val pronta = Atualiza.baixada(this)
        val trocar = {
            config.atualizar = !config.atualizar
            Atualiza.marcar(this)
            refazer()
        }
        val procurar = {
            procurando = "Procurando…"
            refazer()
            thread(name = "versao") {
                val achado = Atualiza.procurar(applicationContext)
                runOnUiThread { procurando = achado; if (!isDestroyed) refazer() }
            }
            Unit
        }
        val explica = when {
            pronta.isNotEmpty() -> "A versão $pronta está baixada e conferida."
            procurando.isNotEmpty() -> procurando
            config.atualizar -> "Uma vez por dia, no Wi-Fi, vejo se há versão nova, confiro a assinatura e instalo quando você não está usando. Alguns celulares pedem um toque."
            else -> "Não procuro versão nova sozinho."
        }
        etapa(
            "Atualizar sozinho", "Esta é a versão ${BuildConfig.VERSION_NAME}. $explica", false,
            if (pronta.isNotEmpty()) "Instalar agora" to { thread(name = "instalar") { Atualiza.instalar(applicationContext) }; Unit } else "Procurar agora" to procurar,
            (if (config.atualizar) "Desligar" else "Ligar") to trocar,
        )
    }

    private fun chamarPeloNome() {
        if (Build.VERSION.SDK_INT < Escuta.ANDROID) return etapa("Chamar pelo nome", "Precisa do Android 13 ou mais novo.", false)
        val trocar = {
            config.peloNome = !config.peloNome
            if (config.peloNome && !tem(Manifest.permission.RECORD_AUDIO)) pedir(Manifest.permission.RECORD_AUDIO)
            PikoServico.vivo?.atendimento?.cuidarDaEscuta()
            refazer()
        }
        if (!config.peloNome) {
            return etapa(
                "Chamar pelo nome",
                "Diga “Piko, abre o WhatsApp” sem tocar em nada. Só com a tela acesa, e gasta mais bateria. Para eu saber se é comigo, o começo do que " +
                    "for dito perto do celular passa pelo reconhecimento de fala do Google, que pode usar a internet.",
                false, "Ligar" to trocar,
            )
        }
        val escuta = PikoServico.vivo?.atendimento?.escuta
        val explica = listOf(
            "Diga o meu nome e o pedido de uma vez: “Piko, abre o WhatsApp”. Se eu não atender, me ensine a sua voz.",
            if (config.apelidos.isEmpty()) "" else "Também atendo quando ouço ${config.apelidos.joinToString(" ou ") { "“$it”" }}.",
            escuta?.ultima?.takeIf { it.isNotEmpty() }?.let { "A última fala que ouvi começava com “$it”." }.orEmpty(),
            escuta?.problema.orEmpty(),
        )
        val esquecer = "Esquecer os nomes que aprendi" to { config.apelidos = emptySet(); refazer() }
        val botoes = listOfNotNull("Ensinar a minha voz" to ::ensinarVoz, esquecer.takeIf { config.apelidos.isNotEmpty() }, "Desligar" to trocar)
        etapa("Chamar pelo nome", explica.filter { it.isNotEmpty() }.joinToString(" "), false, *botoes.toTypedArray())
    }

    /** O reconhecimento escreve “Piko” de um jeito para cada voz. A pessoa diz três frases, e eu guardo como o meu nome chega na dela. */
    private fun ensinarVoz() {
        val escuta = PikoServico.vivo?.atendimento?.escuta?.takeIf { tem(Manifest.permission.RECORD_AUDIO) }
        if (escuta == null) {
            AlertDialog.Builder(this).setMessage("Antes, ligue “Ver e tocar na tela” e permita o microfone.").setPositiveButton("Fechar", null).show()
            return
        }
        val nomes = mutableListOf<String>()
        fun frase(n: Int) = "${n + 1} de ${PARA_APRENDER.size}. Diga como você falaria comigo:\n\n“${PARA_APRENDER[n]}”"
        val aviso = AlertDialog.Builder(this).setTitle("Ensinar a minha voz").setMessage(frase(0)).setPositiveButton("Fechar", null).show()
        aviso.setOnDismissListener {
            escuta.aprendiz = null
            refazer()
        }
        escuta.aprendiz = { textos ->
            val nome = nomeOuvido(textos, PARA_APRENDER[nomes.size])
            if (nome != null) nomes += nome
            aviso.setMessage(
                when {
                    nome == null -> "Não ouvi o começo. Chegue mais perto e diga tudo de uma vez.\n\n${frase(nomes.size)}"
                    nomes.size < PARA_APRENDER.size -> "Ouvi “$nome”.\n\n${frase(nomes.size)}"
                    else -> aprendi(nomes).also { escuta.aprendiz = null }
                },
            )
        }
    }

    /** Guarda os nomes que eu ainda não atendia e conta à pessoa como ficou. */
    private fun aprendi(nomes: List<String>): String {
        val novos = nomes.filter { chamado(it, acabou = true) !is Chamado.Comigo }.toSet()
        val (servem, comuns) = novos.partition(::serveDeApelido)
        config.apelidos += servem
        val fica = if (servem.isEmpty()) "Pronto. A sua voz chega bem." else "Pronto. Agora também atendo quando ouvir ${servem.joinToString(" ou ") { "“$it”" }}."
        if (comuns.isEmpty()) return fica
        val chega = "Às vezes o meu nome chega como ${comuns.joinToString(" ou ") { "“$it”" }}, que é palavra de todo dia, e aí posso não atender. Diga o P com mais força, ou “Ei, Piko”."
        return if (servem.isEmpty()) chega else "$fica\n\n$chega"
    }

    private fun cabecalho() {
        val topo = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
        topo.addView(Mascote(this).apply { estado = Mascote.Estado.REPOUSO; contentDescription = null }, LinearLayout.LayoutParams(dp(92), dp(92)))
        val pronto = PikoServico.vivo != null && config.temIa && tem(Manifest.permission.RECORD_AUDIO)
        val fala = when {
            !pronto -> "Oi! Eu sou o Piko. Vamos me ligar?"
            config.boneco && (config.ia != Config.PLANO || config.tarefa.pronta) -> "Tudo pronto. Toque no boneco e fale."
            config.peloNome -> "Tudo pronto. Diga “Piko” e o que precisa."
            config.ia == Config.PLANO -> "Tudo pronto. Peça na conversa com o Claude."
            else -> "Tudo pronto. Para falar comigo, mostre o boneco."
        }
        topo.addView(texto(fala, 24f, forte = true), LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(12) })
        lista.addView(topo)
    }

    private fun titulo(nome: String) = lista.addView(texto(nome, 15f, cor = Painel.CLARO, forte = true).apply { setPadding(dp(4), dp(26), 0, 0) })

    /** `feito` null é um ajuste, e não uma etapa. */
    private fun passo(nome: String, explica: String, feito: Boolean?, botao: String, faz: () -> Unit) {
        val botoes = if (feito != true || botao == "Trocar") arrayOf(botao to faz) else emptyArray()
        etapa(nome, explica, feito == false, *botoes, pronta = feito == true)
    }

    // --- o banco ---

    private fun preparar() = abrir(Intent(this, PrepararActivity::class.java))

    private fun liberar() {
        config.semLiberacao = false
        preparar()
    }

    private fun comOBanco() {
        titulo("Com o seu banco")
        val desligo = config.desligo
        quadro {
            addView(texto("Eu saio da frente", 18f, forte = true))
            addView(
                texto(
                    "Muitos bancos não abrem comigo ligado. Quando você abre um destes, de qualquer jeito, eu me desligo antes. Para um Pix, peça " +
                        "assim mesmo: eu preparo com a chave e o valor, me desligo e abro o banco. Se ele não aceitar o Pix pronto, o código já está " +
                        "copiado, e é só colar.",
                    16f, cor = Painel.CLARO,
                ).apply { setPadding(0, dp(4), 0, 0) },
            )
            instalados.filter { it.pacote in desligo || Regras.saio(it, desligo) }.forEach { app ->
                val chave = Switch(context).apply {
                    text = app.nome
                    isChecked = Regras.saio(app, desligo)
                    setTextColor(Color.WHITE)
                    setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f)
                    minHeight = dp(48)
                    setOnCheckedChangeListener { _, sim -> escolher(app, sim) }
                }
                addView(chave, embaixo(6))
            }
            addView(pilula("Pôr outro aplicativo", forte = false).apply { setOnClickListener { outroAplicativo() } }, embaixo(14))
        }
        val sozinha = Volta.sozinha(this)
        passo(
            "Voltar sozinho",
            if (sozinha) "Uns segundos depois de você deixar o banco, eu me ligo de novo." else
                "Para eu me ligar de novo quando você deixa o banco. O Android só permite isso depois de uma liberação, uma vez só, sem cabo e sem " +
                    "computador.",
            sozinha, "Liberar", ::liberar,
        )
        if (sozinha && (ajuste(Settings.Global.ADB_ENABLED) || ajuste("adb_wifi_enabled"))) {
            passo("Desligue a depuração", "A liberação já está feita, e há banco que também não abre com a depuração ligada.", false, "Desligar") {
                Volta.desligarDepuracao(this)
                refazer()
            }
        }
        val volume = PikoServico.volumeLiga(this)
        passo(
            "Botões de volume",
            if (volume) "Segure os dois por três segundos para me ligar ou desligar." else
                "Outro jeito de me ligar e desligar sem vir aqui: segurar os dois botões de volume por três segundos. Na próxima tela, toque em Piko e " +
                    "ligue o “Atalho do Piko”. Se ele perguntar qual, escolha os botões de volume.",
            volume, "Escolher", ::abrirAcessibilidade,
        )
    }

    private fun escolher(app: App, sim: Boolean) {
        config.desligo += app.pacote to sim
        PikoServico.vivo?.atendimento?.lerIcones()
    }

    private fun outroAplicativo() {
        AlertDialog.Builder(this).setTitle("Ao abrir qual eu me desligo?").setItems(instalados.map { it.nome }.toTypedArray()) { _, n ->
            escolher(instalados[n], true)
            refazer()
        }.show()
    }

    // --- a IA ---

    private fun escolherIa() {
        AlertDialog.Builder(this).setTitle("Quem vai pensar por ele?")
            .setItems(IAS.values.map { "${it.nome}, ${it.resumo}" }.toTypedArray()) { _, n -> pedirChave(IAS.keys.elementAt(n)) }.show()
    }

    private fun abrirConector() = abrir(Intent(this, ConectorActivity::class.java))

    private fun escolheu(qual: String) {
        config.ia = qual
        PikoServico.vivo?.atendimento?.trocarCerebro()
        refazer()
    }

    private fun pedirChave(qual: String) {
        if (qual == Config.PLANO) {
            escolheu(qual)
            return abrirConector()
        }
        val ia = IAS.getValue(qual)
        val campo = EditText(this).apply {
            hint = "Cole a chave aqui"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        }
        val dentro = LinearLayout(this).apply {
            setPadding(dp(24), dp(8), dp(24), 0)
            addView(campo, LinearLayout.LayoutParams(-1, -2))
        }
        AlertDialog.Builder(this).setTitle("Sua chave: ${ia.nome}").setMessage(ia.aviso).setView(dentro)
            .setPositiveButton("Guardar") { _, _ ->
                if (campo.text.isNotBlank()) config.guardarChave(qual, campo.text.toString())
                if (config.chave(qual).isNotEmpty()) escolheu(qual)
            }
            .setNeutralButton("Criar uma chave") { _, _ -> abrir(Intent(Intent.ACTION_VIEW, Uri.parse(ia.pagina))) }
            .setNegativeButton("Cancelar", null).show()
    }

    // --- acessibilidade ---

    private fun explicarAcessibilidade() {
        val liberada = Volta.liberada(this)
        val ajuda = if (liberada) "" else "\n\nNa próxima tela, toque em Piko (pode estar em “Apps baixados” ou “Apps instalados”) e ligue a chave."
        AlertDialog.Builder(this).setTitle("Antes de ligar").setMessage(getString(R.string.servico) + ajuda)
            .setPositiveButton(if (liberada) "Concordo, ligar" else "Concordo, abrir") { _, _ -> if (liberada) Volta.ligar(this) else abrirAcessibilidade() }
            .setNegativeButton("Agora não", null).show()
    }

    /** A lista da Xiaomi de quem pode ficar ligado. Nos outros celulares ela não existe. */
    private fun partidaAutomatica() = Intent("miui.intent.action.OP_AUTO_START").addCategory(Intent.CATEGORY_DEFAULT).setPackage("com.miui.securitycenter")
        .takeIf { packageManager.resolveActivity(it, 0) != null }

    // --- o que ele guardou ---

    /** O Android só deixa pedir “o tempo todo” depois do “enquanto usa”. */
    override fun permitiram(permissao: String) {
        if (permissao == Manifest.permission.ACCESS_FINE_LOCATION) pedir(Manifest.permission.ACCESS_BACKGROUND_LOCATION)
        if (permissao == Manifest.permission.ACCESS_BACKGROUND_LOCATION) Lugares.marcar(this)
    }

    private fun agendadas() {
        val marcados = config.agendados.sortedBy { it.quando }
        titulo("Agendados")
        config.gatilhos.forEach { g ->
            etapa(
                g.condicao(), (if (g.avisa) "Avisar: " else "Fazer: ") + g.faz, false,
                "Cancelar" to {
                    config.gatilhos = config.gatilhos.filter { it.id != g.id }
                    Lugares.marcar(this)
                    refazer()
                },
            )
        }
        if (marcados.isEmpty() && config.gatilhos.isEmpty()) {
            return etapa("Nada marcado", "Peça “amanhã às 8 manda essa mensagem para a Maria”. Você aprova ao agendar, e eu envio na hora. Pix não se agenda.", false)
        }
        marcados.forEach { qual ->
            etapa(
                quandoFalado(qual.quando, LocalDateTime.now()), qual.resumo(), false,
                "Cancelar" to {
                    Agenda.tirar(this, qual)
                    Agenda.marcar(this)
                    refazer()
                },
            )
        }
    }

    private fun ensinadas() {
        val rotinas = config.rotinas
        titulo("O que você me ensinou")
        if (rotinas.isEmpty()) {
            return etapa(
                "Nada ainda", "Diga “vou te ensinar a mandar o bom dia” e vá falando um passo por vez. Eu faço, anoto e mostro a lista. Depois, é só pedir pelo nome.", false,
            )
        }
        rotinas.asReversed().forEach { rotina ->
            val passos = rotina.passos.withIndex().joinToString("\n") { (n, passo) -> "${n + 1}. ${passo.dito}" }
            etapa(rotina.nome, passos, false, "Esquecer" to { config.rotinas = config.rotinas.filter { it.nome != rotina.nome }; refazer() })
        }
    }

    private fun guardadas() {
        val notas = config.notas
        val liberados = config.liberados
        val diretos = config.diretos intersect liberados
        val botoes = config.botoes
        if (notas.isEmpty() && liberados.isEmpty() && botoes.isEmpty()) return
        titulo("O que ele guardou")
        notas.forEach { nota ->
            quadro {
                addView(texto(nota, 17f))
                addView(pilula("Esquecer", forte = false).apply { setOnClickListener { config.notas -= nota; refazer() } }, embaixo(12))
            }
        }
        botoes.sorted().forEach { botao ->
            val (pacote, lugar, nome) = botao.split("\n")
            etapa(
                if (nome.startsWith(DA_ROTINA)) "Faz sem perguntar: ${nome.removePrefix(DA_ROTINA).replaceFirstChar(Char::uppercase)}" else "Toca sem perguntar: ${nome.replaceFirstChar(Char::uppercase)}",
                "${Nomes(this).de(pacote)}, em ${lugar.take(60)}. Conto três segundos com o que foi preenchido na tela, e o botão de cancelar.",
                false, "Voltar a perguntar isto" to { config.botoes -= botao; refazer() },
            )
        }
        if (liberados.isEmpty()) return
        quadro {
            addView(texto("Aplicativos que ele usa sem perguntar", 17f, forte = true))
            addView(texto(liberados.joinToString("\n", transform = Nomes(context)::de), 16f, cor = Painel.CLARO).apply { setPadding(0, dp(4), 0, 0) })
            addView(
                pilula("Voltar a perguntar", forte = false).apply {
                    setOnClickListener {
                        config.liberados = emptySet()
                        config.diretos = emptySet()
                        refazer()
                    }
                },
                embaixo(12),
            )
        }
        if (diretos.isEmpty()) return
        etapa(
            "Mensagens que vão sem perguntar",
            "${diretos.joinToString(", ", transform = Nomes(this)::de)}. Antes de cada uma, mostro por três segundos para quem vai e o que diz, com o botão " +
                "de cancelar. Se ela fala de dinheiro, leva código ou endereço de site, ou vai para um banco, eu pergunto.",
            false, "Perguntar antes de enviar" to { config.diretos = emptySet(); refazer() },
        )
    }

    private fun comoUsar() {
        titulo("Como falar com ele")
        quadro {
            addView(texto(EXEMPLOS, 17f).apply { setLineSpacing(dp(6).toFloat(), 1f) })
            val peloNome = config.peloNome && Build.VERSION.SDK_INT >= Escuta.ANDROID
            addView(texto(comoPedir(config.boneco, config.ia == Config.PLANO, peloNome), 16f, cor = Painel.CLARO).apply { setPadding(0, dp(12), 0, 0) })
        }
        lista.addView(View(this), LinearLayout.LayoutParams(1, dp(8)))
    }

    companion object {
        private class Ia(val nome: String, val resumo: String, val pagina: String, val aviso: String)

        private val IAS = linkedMapOf(
            Config.PLANO to Ia("Claude com o seu plano", "sem chave e sem cobrança à parte", "", ""),
            "gemini" to Ia(
                "Gemini", "do Google", "https://aistudio.google.com/apikey",
                "A chave é de graça no Google AI Studio, com limite por dia. No plano grátis, o Google pode usar e ler o que passa por ela, " +
                    "e isso inclui o texto das telas que o Piko lê. Para usar com o banco, prefira o plano pago.",
            ),
            "claude" to Ia(
                "Claude com chave", "da Anthropic", "https://platform.claude.com/settings/keys",
                "A chave é do site platform.claude.com e cobra por uso.",
            ),
        )
        private const val EXEMPLOS = "“Manda um Pix de 50 reais pra Maria”\n“Avisa o João no WhatsApp que eu chego às 8”\n“Tira uma selfie e manda pra Ana”\n" +
            "“Apaga o boleto de maio dos downloads”\n“Liga a lanterna”"
    }
}
