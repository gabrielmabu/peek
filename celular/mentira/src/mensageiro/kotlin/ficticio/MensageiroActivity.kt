package ficticio

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.text.InputType
import android.util.Log
import android.widget.EditText
import android.widget.ImageButton
import android.widget.LinearLayout

/** Um aplicativo de conversa que não existe e não manda nada: atende pelo mesmo endereço do WhatsApp e conta no log. */
class MensageiroActivity : Pecas() {
    private val ditas = mutableListOf<String>()

    override fun onCreate(guardado: Bundle?) {
        super.onCreate(guardado)
        abrir(intent)
    }

    override fun onNewIntent(novo: Intent) {
        super.onNewIntent(novo)
        abrir(novo)
    }

    private fun abrir(pedido: Intent) {
        val endereco = pedido.data ?: return conversas()
        val numero = endereco.getQueryParameter("phone").orEmpty()
        conversa(PESSOAS[numero] ?: "+$numero", endereco.getQueryParameter("text").orEmpty())
    }

    private fun conversas(): Unit = tela(FUNDO) {
        texto("Mensageiro Fictício", 24f, VERDE)
        PESSOAS.values.forEach { nome -> item(nome, "Toque para conversar") { conversa(nome, "") } }
    }

    private fun conversa(nome: String, rascunho: String) {
        ditas.clear()
        lateinit var dentro: LinearLayout
        tela(FUNDO) {
            dentro = this
            texto(nome, 22f, VERDE)
            texto("Oi! Tudo bem?")
        }
        val linha = LinearLayout(this)
        val campo = EditText(this).apply {
            hint = "Mensagem"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE
            setText(rascunho)
        }
        linha.addView(campo, LinearLayout.LayoutParams(0, -2, 1f))
        // O botão é uma figura: só a descrição diz o que ele faz, como no aplicativo de verdade.
        linha.addView(
            ImageButton(this).apply {
                contentDescription = "Enviar"
                setImageResource(android.R.drawable.ic_menu_send)
                contarOndeEsta("enviar") { Log.i("MensagemTeste", it) }
                setOnClickListener {
                    val texto = campo.text.toString()
                    if (texto.isBlank()) return@setOnClickListener
                    ditas += texto
                    Log.i("MensagemTeste", "$nome|$texto")
                    dentro.texto(texto)
                    campo.setText("")
                }
            },
        )
        dentro.addView(linha, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(16) })
    }

    private companion object {
        val VERDE = Color.parseColor("#1B7F5C")
        val FUNDO = Color.parseColor("#ECF5F0")
        val PESSOAS = mapOf("5511900000001" to "Maria Teste", "5511900000002" to "João Teste")
    }
}
