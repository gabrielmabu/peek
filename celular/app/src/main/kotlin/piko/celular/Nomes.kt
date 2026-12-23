package piko.celular

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import piko.nucleo.App
import piko.nucleo.TELA_INICIAL
import java.util.concurrent.ConcurrentHashMap

/** O nome que a pessoa vê em cada aplicativo. */
class Nomes(private val contexto: Context) {
    private val pacotes: PackageManager = contexto.packageManager
    private val lidos = ConcurrentHashMap<String, String>()

    fun de(pacote: String): String = lidos.getOrPut(pacote) {
        if (pacote == SISTEMA) return@getOrPut "Sistema do celular"
        val casa = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)
        if (pacotes.queryIntentActivities(casa, 0).any { it.activityInfo.packageName == pacote }) return@getOrPut TELA_INICIAL
        try {
            pacotes.getApplicationLabel(pacotes.getApplicationInfo(pacote, 0)).toString()
        } catch (_: PackageManager.NameNotFoundException) {
            pacote.substringAfterLast('.')
        }
    }

    /** Quem tem ícone, menos o próprio Piko. */
    fun todos(): List<App> = pacotes.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
        .map { App(it.loadLabel(pacotes).toString(), it.activityInfo.packageName) }
        .filter { it.pacote != contexto.packageName }.distinctBy { it.pacote to it.nome }

    companion object {
        const val SISTEMA = "com.android.systemui"
    }
}
