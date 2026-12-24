package piko.celular

import android.Manifest
import android.app.AlertDialog
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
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
import piko.nucleo.LINHA_DO_CABO
import piko.nucleo.PARA_APRENDER
import piko.nucleo.Regras
import piko.nucleo.chamado
import piko.nucleo.comoPedir
import piko.nucleo.gastoEmReais
import piko.nucleo.nomeOuvido
import piko.nucleo.normalizar
import piko.nucleo.serveDeApelido
import kotlin.concurrent.thread

/** A tela do Piko: o que falta para ele funcionar, os ajustes e o que ele guardou. */
class InicioActivity : Pagina() {
    private lateinit var config: Config
    private var instalados = emptyList<App>()

    override fun onCreate(guardado: Bundle?) {
        super.onCreate(guardado)
        config = Config(this)
        config.atualizarDolar()
        thread(name = "aplicativos") {
            val lidos = Nomes(this).todos().distinctBy { it.pacote }.sortedBy { normalizar(it.nome) }
            runOnUiThread {
                instalados = lidos
                if (!isDestroyed) refazer()
            }
        }
    }

    /** Quem abre o Piko quer usar. Se ela liberou pelo cabo, ele se liga, a não ser que ela o tenha desligado pelo menu. */
    override fun onResume() {
        if (PikoServico.vivo == null && config.ligar && Volta.liberada(this)) Volta.ligar(this)
        super.onResume()
    }

    private fun pedir(permissao: String) {
        volta = true
        requestPermissions(arrayOf(permissao), 1)
    }

    override fun onRequestPermissionsResult(codigo: Int, permissoes: Array<String>, respostas: IntArray) {
        // Depois de dois “não”, o Android para de perguntar: só dá para liberar na página do aplicativo.
        val negou = respostas.isNotEmpty() && respostas[0] != PackageManager.PERMISSION_GRANTED
        if (negou && !shouldShowRequestPermissionRationale(permissoes[0])) abrir(paginaDoAplicativo())
        refazer()
    }

    private fun tem(permissao: String) = checkSelfPermission(permissao) == PackageManager.PERMISSION_GRANTED

    override fun montar() {
        cabecalho()
        titulo("Para começar")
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
                    else -> "O Claude já me achou. Peça na conversa com ele. Para falar direto comigo, faltam uns passos: toque em Ver."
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
        if (config.guardado.contains("ligar") && !Volta.liberada(this)) { // já me ligou uma vez, e vai ter de ligar de novo
            passo(
                "Cansou de me ligar toda vez?",
                "O Android não me deixa fazer isso sozinho. Com uma liberação pelo cabo do computador, uma vez só, basta abrir o Piko, e eu também volto " +
                    "sozinho depois do banco.",
                null, "Como liberar", ::explicarCabo,
            )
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
        guardadas()
        comoUsar()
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
                "Para eu me ligar de novo quando você deixa o banco. O Android só permite isso depois de uma liberação com o celular no cabo do " +
                    "computador, uma vez só.",
            sozinha, "Como liberar", ::explicarCabo,
        )
        if (sozinha && ajuste(Settings.Global.ADB_ENABLED)) {
            passo("Desligue a depuração USB", "A liberação já está feita, e há banco que também não abre com a depuração ligada.", false, "Abrir") { abrir(Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS)) }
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

    private fun ajuste(nome: String) = Settings.Global.getInt(contentResolver, nome, 0) == 1

    private fun explicarCabo() {
        val xiaomi = Build.MANUFACTURER.equals("Xiaomi", ignoreCase = true)
        val versao = if (xiaomi) "“Versão do MIUI” ou “Versão do SO”" else "“Número da versão”"
        val depuracao = if (xiaomi) {
            "Em “Configurações adicionais”, abra as “Opções do desenvolvedor” e ligue “Depuração USB” e também “Depuração USB (Configurações de segurança)”."
        } else {
            "Nas “Opções do desenvolvedor”, ligue “Depuração USB”."
        }
        val aberto = ajuste(Settings.Global.DEVELOPMENT_SETTINGS_ENABLED)
        AlertDialog.Builder(this).setTitle("Liberar pelo cabo").setMessage(
            "1. Nos ajustes do celular, em “Sobre o telefone”, toque sete vezes em $versao.\n\n2. $depuracao\n\n3. Ligue o cabo no computador e abra nele o " +
                "arquivo voltar-sozinho.cmd, com dois cliques. Colar o que está dentro dele não funciona: para colar, use a linha que eu mando no " +
                "botão abaixo, no Prompt de Comando. Aceite a pergunta que aparecer aqui no celular.\n\n4. Quando ele disser que deu certo, desligue a depuração.\n\n" +
                "Isso me deixa mudar ajustes do Android, e eu só uso para me ligar. Se você me desinstalar, a liberação acaba.",
        ).setPositiveButton(if (aberto) "Opções do desenvolvedor" else "Sobre o telefone") { _, _ ->
            abrir(Intent(if (aberto) Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS else Settings.ACTION_DEVICE_INFO_SETTINGS))
        }.setNeutralButton("Mandar a linha") { _, _ ->
            abrir(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, LINHA_DO_CABO), "Mandar para o computador"))
        }.setNegativeButton("Fechar", null).show()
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

    private fun abrirAcessibilidade() {
        ligando = true
        // O Android puro usa isto para mostrar onde o Piko está na lista. Os outros ignoram.
        val eu = ComponentName(this, PikoServico::class.java).flattenToString()
        val realce = Bundle().apply { putString(":settings:fragment_args_key", eu) }
        abrir(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).putExtra(":settings:fragment_args_key", eu).putExtra(":settings:show_fragment_args", realce))
    }

    /** A lista da Xiaomi de quem pode ficar ligado. Nos outros celulares ela não existe. */
    private fun partidaAutomatica() = Intent("miui.intent.action.OP_AUTO_START").addCategory(Intent.CATEGORY_DEFAULT).setPackage("com.miui.securitycenter")
        .takeIf { packageManager.resolveActivity(it, 0) != null }

    private fun ajudaDaAcessibilidade() = quadro {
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

    private fun paginaDoAplicativo() = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName"))

    // --- o que ele guardou ---

    private fun guardadas() {
        val notas = config.notas
        val liberados = config.liberados
        val diretos = config.diretos intersect liberados
        if (notas.isEmpty() && liberados.isEmpty()) return
        titulo("O que ele guardou")
        notas.forEach { nota ->
            quadro {
                addView(texto(nota, 17f))
                addView(pilula("Esquecer", forte = false).apply { setOnClickListener { config.notas -= nota; refazer() } }, embaixo(12))
            }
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
        /** A pessoa saiu daqui para ligar o serviço, e quer voltar quando ele ligar. */
        var ligando = false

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
            "nvidia" to Ia(
                "NVIDIA", "grátis para testar", "https://build.nvidia.com",
                "A chave é de graça em build.nvidia.com, só para testar, com limite por minuto. A NVIDIA pode guardar e usar o que passa por " +
                    "ela, e isso inclui o texto das telas que o Piko lê: não use com o banco. Ela não vê imagens e às vezes demora.",
            ),
        )
        private const val EXEMPLOS = "“Manda um Pix de 50 reais pra Maria”\n“Avisa o João no WhatsApp que eu chego às 8”\n“Tira uma selfie e manda pra Ana”\n" +
            "“Apaga o boleto de maio dos downloads”\n“Liga a lanterna”"
    }
}
