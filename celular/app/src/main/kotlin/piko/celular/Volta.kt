package piko.celular

import android.Manifest
import android.app.AppOpsManager
import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.os.Handler
import android.os.Looper
import android.os.Process
import android.provider.Settings.Global
import android.provider.Settings.Secure

/**
 * Como o Piko volta depois de se desligar para um banco abrir. O Android não deixa um aplicativo ligar sozinho o “Ver e tocar
 * na tela”, e faz bem: um vírus faria isso. A exceção é a pessoa liberar, uma vez só, pela depuração do Android: por Wi-Fi, com o
 * PareadorServico, ou pelo cabo do computador, com o voltar-sozinho.cmd.
 */
object Volta {
    /** Posso me ligar? */
    fun liberada(contexto: Context) = contexto.checkSelfPermission(Manifest.permission.WRITE_SECURE_SETTINGS) == PackageManager.PERMISSION_GRANTED

    /** Posso me ligar na hora certa? Para isso, preciso saber também quando um aplicativo sai da frente. */
    fun sozinha(contexto: Context): Boolean {
        val uso = contexto.getSystemService(AppOpsManager::class.java)
            .unsafeCheckOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), contexto.packageName)
        return liberada(contexto) && uso == AppOpsManager.MODE_ALLOWED
    }

    /** O que dizer à pessoa quando me desligo. */
    fun como(contexto: Context) = when {
        sozinha(contexto) -> "Volto sozinho quando você sair do banco"
        PikoServico.volumeLiga(contexto) -> "Para eu voltar, segure os dois botões de volume"
        else -> "Para eu voltar, abra o Piko"
    }

    /** A depuração só servia para a liberação. Quem ainda quiser usar liga de novo nos ajustes. */
    fun desligarDepuracao(contexto: Context) = try {
        Global.putInt(contexto.contentResolver, "adb_wifi_enabled", 0)
        Global.putInt(contexto.contentResolver, Global.ADB_ENABLED, 0)
    } catch (_: SecurityException) {
        false
    }

    fun ligar(contexto: Context) {
        val ajustes = contexto.contentResolver
        val eu = ComponentName(contexto, PikoServico::class.java)
        val outros = Secure.getString(ajustes, Secure.ENABLED_ACCESSIBILITY_SERVICES).orEmpty().split(':')
            .filter { it.isNotEmpty() && ComponentName.unflattenFromString(it) != eu }
        fun gravar(quais: List<String>) = Secure.putString(ajustes, Secure.ENABLED_ACCESSIBILITY_SERVICES, quais.joinToString(":"))
        fun comigo() {
            gravar(outros + eu.flattenToString())
            Secure.putInt(ajustes, Secure.ACCESSIBILITY_ENABLED, 1)
        }
        try {
            if (!PikoServico.permitido(contexto)) return comigo()
            // O celular me matou e deixou a chave ligada. O Android só me chama de novo se vir a chave mudar.
            gravar(outros)
            Handler(Looper.getMainLooper()).postDelayed(::comigo, 700)
        } catch (_: SecurityException) {
            // O fabricante não respeitou a liberação. A pessoa ainda liga nos ajustes do Android.
        }
    }
}
