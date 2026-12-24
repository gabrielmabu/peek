package ficticio

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.text.InputType
import android.util.Log
import android.widget.EditText

/** Ocupa o lugar do aplicativo do Claude: recebe um texto compartilhado e conta o que foi enviado, sem conversar com ninguém. */
class ClaudeActivity : Pecas() {
    private lateinit var escrito: EditText

    override fun onCreate(guardado: Bundle?) {
        super.onCreate(guardado)
        tela(Color.WHITE) {
            texto("Claude de mentira")
            escrito = campo("Fale com o Claude", InputType.TYPE_CLASS_TEXT)
            botao("Enviar para", Color.GRAY) { Log.i("MensagemTeste", "para outro lugar") }
            botao("↑", Color.BLACK) {
                Log.i("MensagemTeste", "claude|${escrito.text}")
                escrito.setText("")
            }.contentDescription = "Enviar mensagem"
        }
        receber(intent)
    }

    override fun onNewIntent(novo: Intent) {
        super.onNewIntent(novo)
        receber(novo)
    }

    /** O `rascunho` é do teste: algo que a pessoa já tinha escrito ali. */
    private fun receber(pedido: Intent) {
        pedido.getStringExtra("rascunho")?.let(escrito::setText)
        if (pedido.action == Intent.ACTION_SEND) escrito.append(pedido.getStringExtra(Intent.EXTRA_TEXT).orEmpty())
    }
}
