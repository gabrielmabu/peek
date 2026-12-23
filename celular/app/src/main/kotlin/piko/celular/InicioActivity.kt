package piko.celular

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.Settings
import android.text.InputType
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** A tela do Piko: o que falta para ele funcionar, os ajustes e o que ele guardou. */
class InicioActivity : Activity() {
    private lateinit var config: Config
    private lateinit var lista: LinearLayout

    override fun onCreate(guardado: Bundle?) {
        super.onCreate(guardado)
        config = Config(this)
        lista = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val rola = ScrollView(this).apply {
            isFillViewport = true
            clipToPadding = false
            addView(lista)
            // Até o Android 14, quem desvia das barras é o sistema, e o ouvinte abaixo nem é chamado.
            setPadding(dp(20), dp(20), dp(20), dp(28))
            setOnApplyWindowInsetsListener { v, bordas ->
                val b = bordas.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime() or WindowInsets.Type.displayCutout())
                v.setPadding(dp(20) + b.left, dp(20) + b.top, dp(20) + b.right, dp(28) + b.bottom)
                bordas
            }
        }
        setContentView(rola)
    }

    override fun onResume() {
        super.onResume()
        montar()
    }

    override fun onRequestPermissionsResult(codigo: Int, permissoes: Array<String>, respostas: IntArray) {
        // Depois de dois “não”, o Android para de perguntar: só dá para liberar na página do aplicativo.
        val negou = respostas.isNotEmpty() && respostas[0] != PackageManager.PERMISSION_GRANTED
        if (negou && !shouldShowRequestPermissionRationale(permissoes[0])) abrir(paginaDoAplicativo())
        montar()
    }

    private fun tem(permissao: String) = checkSelfPermission(permissao) == PackageManager.PERMISSION_GRANTED

    private fun montar() {
        lista.removeAllViews()
        cabecalho()
        titulo("Para começar")
        val temChave = config.chave().isNotEmpty()
        passo(
            "Inteligência artificial",
            if (temChave) "Usando ${IAS.getValue(config.ia).nome}." else "Escolha quem vai pensar por ele e cole a sua chave.",
            temChave, if (temChave) "Trocar" else "Escolher", ::escolherIa,
        )
        passo("Microfone", "Só abre quando você toca no mascote ou quando ele faz uma pergunta.", tem(Manifest.permission.RECORD_AUDIO), "Permitir") {
            requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 1)
        }
        passo("Ver e tocar na tela", "É o que deixa o Piko usar os aplicativos por você.", PikoServico.vivo != null, "Ligar", ::explicarAcessibilidade)
        if (PikoServico.vivo == null) ajudaDaAcessibilidade()

        titulo("Se quiser")
        passo("Contatos", "Para achar “a Maria” pelo nome. O número não vai para a IA.", tem(Manifest.permission.READ_CONTACTS), "Permitir") {
            requestPermissions(arrayOf(Manifest.permission.READ_CONTACTS), 2)
        }
        passo("Arquivos", "Para achar, enviar e mandar para a lixeira fotos e documentos. Ele nunca apaga sem o seu dedo.", Environment.isExternalStorageManager(), "Permitir") {
            abrir(Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, Uri.parse("package:$packageName")))
        }
        if (Build.VERSION.SDK_INT >= 33) {
            passo("Avisos", "Para lembrar você de me ligar de novo depois de usar um banco que não me aceita.", tem(Manifest.permission.POST_NOTIFICATIONS), "Permitir") {
                requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 3)
            }
        }
        passo("Voz do Piko", if (config.fala) "Ele responde falando." else "Ele responde só por escrito.", null, if (config.fala) "Desligar" else "Ligar") {
            config.fala = !config.fala
            montar()
        }
        guardadas()
        comoUsar()
    }

    private fun cabecalho() {
        val topo = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
        topo.addView(Mascote(this).apply { estado = Mascote.Estado.REPOUSO; contentDescription = null }, LinearLayout.LayoutParams(dp(92), dp(92)))
        val pronto = PikoServico.vivo != null && config.chave().isNotEmpty() && tem(Manifest.permission.RECORD_AUDIO)
        topo.addView(texto(if (pronto) "Tudo pronto. Toque no mascote e fale." else "Oi! Eu sou o Piko. Vamos me ligar?", 24f, forte = true), LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(12) })
        lista.addView(topo)
    }

    private fun titulo(nome: String) = lista.addView(texto(nome, 15f, cor = Painel.CLARO, forte = true).apply { setPadding(dp(4), dp(26), 0, 0) })

    /** Um cartão com o nome, a explicação e o botão. `feito` null é um ajuste, e não uma etapa. */
    private fun passo(nome: String, explica: String, feito: Boolean?, botao: String, faz: () -> Unit) = quadro {
        addView(texto(if (feito == true) "$nome  ✓" else nome, 18f, forte = true, cor = if (feito == true) Mascote.LIMAO else Color.WHITE))
        addView(texto(explica, 16f, cor = Painel.CLARO).apply { setPadding(0, dp(4), 0, 0) })
        if (feito != true || botao == "Trocar") addView(pilula(botao, forte = feito == false).apply { setOnClickListener { faz() } }, embaixo(14))
    }

    private fun quadro(montar: LinearLayout.() -> Unit) {
        val quadro = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = fundo(Painel.CARTAO, dp(20))
            setPadding(dp(18), dp(16), dp(18), dp(16))
        }
        quadro.montar()
        lista.addView(quadro, embaixo(10))
    }

    private fun embaixo(n: Int) = LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(n) }

    private fun texto(texto: String, tamanho: Float, cor: Int = Color.WHITE, forte: Boolean = false) = TextView(this).apply {
        text = texto
        setTextColor(cor)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, tamanho)
        if (forte) typeface = Typeface.DEFAULT_BOLD
    }

    // --- a IA ---

    private fun escolherIa() {
        AlertDialog.Builder(this).setTitle("Quem vai pensar por ele?")
            .setItems(IAS.values.map { "${it.nome}, ${it.resumo}" }.toTypedArray()) { _, n -> pedirChave(IAS.keys.elementAt(n)) }.show()
    }

    private fun pedirChave(qual: String) {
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
                if (config.chave(qual).isNotEmpty()) config.ia = qual
                PikoServico.vivo?.atendimento?.trocarCerebro()
                montar()
            }
            .setNeutralButton("Criar uma chave") { _, _ -> abrir(Intent(Intent.ACTION_VIEW, Uri.parse(ia.pagina))) }
            .setNegativeButton("Cancelar", null).show()
    }

    // --- acessibilidade ---

    private fun explicarAcessibilidade() {
        AlertDialog.Builder(this).setTitle("Antes de ligar").setMessage(getString(R.string.servico) +
            "\n\nNa próxima tela, toque em Piko (pode estar em “Apps baixados” ou “Apps instalados”) e ligue a chave.")
            .setPositiveButton("Concordo, abrir") { _, _ ->
                ligando = true
                abrir(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
            }
            .setNegativeButton("Agora não", null).show()
    }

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

    private fun abrir(pedido: Intent) = try {
        startActivity(pedido)
    } catch (_: ActivityNotFoundException) {
        // Alguns fabricantes tiram a página direta: a geral existe em todos.
        startActivity(Intent(Settings.ACTION_SETTINGS))
    }

    // --- o que ele guardou ---

    private fun guardadas() {
        val notas = config.notas
        val liberados = config.liberados
        if (notas.isEmpty() && liberados.isEmpty()) return
        titulo("O que ele guardou")
        notas.forEach { nota ->
            quadro {
                addView(texto(nota, 17f))
                addView(pilula("Esquecer", forte = false).apply { setOnClickListener { config.notas -= nota; montar() } }, embaixo(12))
            }
        }
        if (liberados.isNotEmpty()) {
            quadro {
                addView(texto("Aplicativos que ele usa sem perguntar", 17f, forte = true))
                addView(texto(liberados.joinToString("\n", transform = ::nomeDo), 16f, cor = Painel.CLARO).apply { setPadding(0, dp(4), 0, 0) })
                addView(pilula("Voltar a perguntar", forte = false).apply { setOnClickListener { config.liberados = emptySet(); montar() } }, embaixo(12))
            }
        }
    }

    private fun nomeDo(pacote: String) = try {
        packageManager.getApplicationLabel(packageManager.getApplicationInfo(pacote, 0)).toString()
    } catch (_: PackageManager.NameNotFoundException) {
        pacote
    }

    private fun comoUsar() {
        titulo("Como falar com ele")
        quadro {
            addView(texto(EXEMPLOS, 17f).apply { setLineSpacing(dp(6).toFloat(), 1f) })
            addView(texto("Toque no mascote para falar. Segure para escrever ou desligar. Arraste para mudar de lugar.", 16f, cor = Painel.CLARO).apply { setPadding(0, dp(12), 0, 0) })
        }
        val gasto = config.gastoDeHoje
        if (gasto > 0) lista.addView(texto("Gasto de hoje: US$ %.3f, pelo preço cheio da IA.".format(gasto), 15f, cor = Painel.CLARO).apply { setPadding(dp(4), dp(18), 0, 0) })
        lista.addView(View(this), LinearLayout.LayoutParams(1, dp(8)))
    }

    companion object {
        /** A pessoa saiu daqui para ligar o serviço, e quer voltar quando ele ligar. */
        var ligando = false

        private class Ia(val nome: String, val resumo: String, val pagina: String, val aviso: String)

        private val IAS = linkedMapOf(
            "gemini" to Ia(
                "Gemini", "do Google", "https://aistudio.google.com/apikey",
                "A chave é de graça no Google AI Studio, com limite por dia. No plano grátis, o Google pode usar e ler o que passa por ela, " +
                    "e isso inclui o texto das telas que o Piko lê. Para usar com o banco, prefira o plano pago.",
            ),
            "claude" to Ia(
                "Claude", "da Anthropic", "https://platform.claude.com/settings/keys",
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
