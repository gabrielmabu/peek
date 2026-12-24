package piko.celular

import android.content.BroadcastReceiver
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import java.io.File
import kotlin.concurrent.thread

/**
 * Só na versão de teste: o computador manda um pedido como se a pessoa tivesse falado, e aponta para uma IA de mentira.
 * A versão que se instala não tem isto. Nem aqui dá para aprovar um cartão: o teste toca na tela, como a pessoa.
 */
class TesteReceiver : BroadcastReceiver() {
    override fun onReceive(contexto: Context, recado: Intent) {
        val config = Config(contexto)
        recado.getStringExtra("ia")?.let { config.ia = it }
        recado.getStringExtra("chave")?.let { config.guardarChave(config.ia, it) }
        recado.getStringExtra("endereco")?.let { config.guardado.edit().putString("endereco", it).commit() }
        recado.getStringExtra("ficoLigadoEm")?.let { config.desligo = mapOf(it to false) }
        if (recado.hasExtra("peloNome")) config.peloNome = recado.getBooleanExtra("peloNome", false)
        recado.getStringExtra("escopo")?.let { config.guardado.edit().putString("escopo", String(android.util.Base64.decode(it, 0))).commit() }
        recado.getStringExtra("recado")?.let { config.guardado.edit().putString("recado", String(android.util.Base64.decode(it, 0))).commit() }
        recado.getStringExtra("rotinas")?.let { config.guardado.edit().putString("rotinas", String(android.util.Base64.decode(it, 0))).commit() }
        if (recado.hasExtra("limpar")) contexto.getSystemService(android.app.NotificationManager::class.java).cancelAll()
        if (recado.hasExtra("ligar")) config.ligar = recado.getBooleanExtra("ligar", true)
        recado.getStringExtra("gravacao")?.let { Escuta.fonte = { Gravacao(File(it)) } }
        recado.getStringExtra("entende")?.let { Escuta.preferido = it }
        if (recado.hasExtra("fala")) config.fala = recado.getBooleanExtra("fala", true)
        recado.getStringExtra("ponte")?.let { config.guardado.edit().putString("ponte", it).commit() }
        recado.getStringExtra("segredo")?.let { Cofre(config.guardado).guardar("ponte", it) }
        recado.getStringExtra("tarefa")?.let { Cofre(config.guardado).guardar("tarefa", it) }
        recado.getStringExtra("copiado")?.let { contexto.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("", it)) }
        if (recado.hasExtra("aviso")) config.guardado.edit().putLong("aviso", recado.getLongExtra("aviso", 3)).apply()
        recado.getStringExtra("versoes")?.let { de ->
            config.guardado.edit().putString("versoes", de).apply()
            thread { Espiao.disse(Atualiza.procurar(contexto)) }
        }
        val atendimento = PikoServico.vivo?.atendimento
        if (recado.hasExtra("segredo")) atendimento?.trocarSegredo()
        if (recado.hasExtra("endereco") || recado.hasExtra("ia")) atendimento?.trocarCerebro()
        if (recado.hasExtra("ficoLigadoEm")) atendimento?.lerIcones()
        if (recado.hasExtra("peloNome")) atendimento?.cuidarDaEscuta()
        recado.getStringExtra("achar")?.let { nome -> PikoServico.pagina?.let { Espiao.achar(it, nome) } }
        recado.getStringExtra("pedido")?.let { atendimento?.pedir(it) }
    }
}
