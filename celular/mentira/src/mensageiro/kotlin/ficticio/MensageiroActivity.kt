package ficticio

import android.app.NotificationManager
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.provider.MediaStore
import android.text.InputType
import android.util.Log
import android.view.Gravity
import android.view.WindowInsets
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.ImageButton
import android.widget.LinearLayout
import android.widget.ListView

/** Um aplicativo de conversa que não existe e não manda nada: atende pelo mesmo endereço do WhatsApp e conta no log. */
class MensageiroActivity : Pecas() {
    override fun onCreate(guardado: Bundle?) {
        super.onCreate(guardado)
        abrir(intent)
    }

    override fun onNewIntent(novo: Intent) {
        super.onNewIntent(novo)
        abrir(novo)
    }

    private fun abrir(pedido: Intent) {
        pedido.getStringExtra("quem")?.let { quem ->
            getSystemService(NotificationManager::class.java).cancelAll() // abriu a conversa, a notificação some
            return conversa(quem, "", pedido.getBooleanExtra("audio", false))
        }
        val endereco = pedido.data ?: return conversas()
        val numero = endereco.getQueryParameter("phone").orEmpty()
        conversa(PESSOAS[numero] ?: "+$numero", endereco.getQueryParameter("text").orEmpty())
    }

    private fun conversas(): Unit = tela(FUNDO) {
        texto("Mensageiro Fictício", 24f, VERDE)
        PESSOAS.values.forEach { nome -> item(nome, "Toque para conversar") { conversa(nome, "") } }
        item("Lista da festa", "Sessenta convidados") { convidados() }
    }

    /** Uma lista que não cabe na tela. */
    private fun convidados() {
        val lista = ListView(this).apply {
            adapter = ArrayAdapter(this@MensageiroActivity, android.R.layout.simple_list_item_1, List(60) { "convidado ${it + 1}" })
            fitsSystemWindows = true
        }
        setContentView(lista)
    }

    /**
     * Por dentro, como no aplicativo de verdade: o nome mora num botão que se chama outra coisa, e uma mensagem comprida
     * passa por baixo da barra. Só a conversa da Maria diz qual é o nome, para o Piko achar dos dois jeitos.
     */
    private fun conversa(nome: String, rascunho: String, audio: Boolean = false) {
        val mensagens = ArrayAdapter(this, android.R.layout.simple_list_item_1, mutableListOf(COMPRIDA, "Oi! Tudo bem?"))
        val quem = LinearLayout(this).apply {
            contentDescription = "Foto e dados"
            setPadding(dp(8), dp(10), 0, dp(10))
            setOnClickListener { }
            texto(nome, 20f, VERDE).apply { if (nome.startsWith("Maria")) id = R.id.conversation_contact_name }
        }
        val barra = LinearLayout(this).apply {
            gravity = Gravity.CENTER_VERTICAL
            addView(figura("Voltar", android.R.drawable.ic_menu_revert) { conversas() })
            addView(quem, LinearLayout.LayoutParams(0, -2, 1f))
            addView(figura("Mais opções", android.R.drawable.ic_menu_more) { })
        }
        val lista = ListView(this).apply {
            adapter = mensagens
            isStackFromBottom = true
            transcriptMode = ListView.TRANSCRIPT_MODE_ALWAYS_SCROLL
        }
        val campo = EditText(this).apply {
            hint = "Mensagem"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE
            setText(rascunho)
        }
        // O botão é uma figura: só a descrição diz o que ele faz.
        val enviar = figura("Enviar", android.R.drawable.ic_menu_send) {
            val texto = campo.text.toString()
            if (texto.isBlank()) return@figura
            Log.i("MensagemTeste", "$nome|$texto")
            mensagens.add(texto)
            campo.setText("")
        }
        enviar.contarOndeEsta("enviar") { Log.i("MensagemTeste", it) }
        val linha = LinearLayout(this).apply {
            addView(figura("Adicionar fotos", android.R.drawable.ic_menu_gallery, ::pedirFotos))
            addView(campo, LinearLayout.LayoutParams(0, -2, 1f))
            addView(enviar)
        }
        setContentView(
            LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setBackgroundColor(FUNDO)
                addView(barra)
                addView(lista, LinearLayout.LayoutParams(-1, 0, 1f))
                if (audio) addView(Button(context).apply {
                    text = "Transcrever"
                    setOnClickListener {
                        isEnabled = false
                        postDelayed({ mensagens.add("Preciso de cinco caixas") }, 1500)
                    }
                })
                addView(linha)
                setOnApplyWindowInsetsListener { v, bordas ->
                    val b = bordas.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime())
                    v.setPadding(b.left, b.top, b.right, b.bottom)
                    bordas
                }
            },
        )
    }

    /** Quem mostra as fotos é o Android, numa janela dele. */
    private fun pedirFotos() {
        val janela = Intent(MediaStore.ACTION_PICK_IMAGES).putExtra("android.provider.extra.PICK_IMAGES_MAX", 10)
        val antiga = Intent(Intent.ACTION_GET_CONTENT).setType("image/*").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
        startActivityForResult(if (janela.resolveActivity(packageManager) != null) janela else antiga, 1)
    }

    @Deprecated("O jeito novo pede uma biblioteca, e aqui não há nenhuma.")
    override fun onActivityResult(pedido: Int, resposta: Int, dados: Intent?) {
        super.onActivityResult(pedido, resposta, dados)
        val varias = dados?.clipData?.let { c -> List(c.itemCount) { c.getItemAt(it).uri } } ?: listOfNotNull(dados?.data)
        val tamanhos = varias.map { uri -> contentResolver.openInputStream(uri)!!.use { it.readBytes().size } }
        Log.i("MensagemTeste", "fotos ${tamanhos.joinToString(" ")}")
    }

    private fun figura(nome: String, desenho: Int, aoTocar: () -> Unit) = ImageButton(this).apply {
        contentDescription = nome
        setImageResource(desenho)
        setOnClickListener { aoTocar() }
    }

    private companion object {
        val VERDE = Color.parseColor("#1B7F5C")
        val FUNDO = Color.parseColor("#ECF5F0")
        val PESSOAS = mapOf("5511900000001" to "Maria Teste", "5511900000002" to "João Teste")
        val COMPRIDA = "Lista de compras da festa:\n" + List(30) { "item ${it + 1}, duas caixas" }.joinToString("\n")
    }
}
