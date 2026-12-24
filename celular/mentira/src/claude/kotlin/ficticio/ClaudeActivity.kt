package ficticio

import android.graphics.Color
import android.os.Bundle

/** Ocupa o lugar do aplicativo do Claude, sem conversar com ninguém. */
class ClaudeActivity : Pecas() {
    override fun onCreate(guardado: Bundle?) {
        super.onCreate(guardado)
        tela(Color.WHITE) { texto("Claude de mentira") }
    }
}
