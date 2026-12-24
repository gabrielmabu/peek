package piko.celular

import android.Manifest
import android.annotation.SuppressLint
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationManager
import android.os.Build
import android.os.SystemClock
import piko.nucleo.Gatilho
import piko.nucleo.Lugar
import piko.nucleo.NaoDeu
import piko.nucleo.descansou
import piko.nucleo.disparar
import java.time.LocalDateTime
import java.util.Optional
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit

/** O que começa quando a pessoa chega a um lugar ou sai dele. Quem vigia é o Android. O lugar fica neste celular. */
@SuppressLint("MissingPermission") // toda entrada passa por `permitido`
object Lugares {
    private const val RAIO = 150f // metros
    private const val ASSENTA = 60_000L // logo depois de marcado, o Android conta onde ela já está: isso não é chegar

    private val marcados = mutableMapOf<Int, Long>()

    private fun tem(contexto: Context, qual: String) = contexto.checkSelfPermission(qual) == PackageManager.PERMISSION_GRANTED

    fun permitido(contexto: Context) = tem(contexto, Manifest.permission.ACCESS_FINE_LOCATION) && tem(contexto, Manifest.permission.ACCESS_BACKGROUND_LOCATION)

    fun agora(contexto: Context): Lugar {
        if (!permitido(contexto)) throw NaoDeu("falta a permissão de localização. Peça para a pessoa abrir o Piko e permitir em “Lugares”")
        val mapa = contexto.getSystemService(LocationManager::class.java)
        val fontes = listOfNotNull(LocationManager.FUSED_PROVIDER.takeIf { Build.VERSION.SDK_INT >= 31 }, LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)
            .filter { it in mapa.allProviders && mapa.isProviderEnabled(it) }
        if (fontes.isEmpty()) throw NaoDeu("a localização do celular está desligada. Peça para a pessoa ligar")
        for (fonte in fontes) {
            val chega = ArrayBlockingQueue<Optional<Location>>(1)
            mapa.getCurrentLocation(fonte, null, contexto.mainExecutor) { chega.offer(Optional.ofNullable(it)) }
            chega.poll(20, TimeUnit.SECONDS)?.orElse(null)?.let { return Lugar(it.latitude, it.longitude) }
        }
        throw NaoDeu("não consegui saber onde o celular está. Peça para a pessoa tentar perto de uma janela")
    }

    private fun recado(contexto: Context, id: Int) = PendingIntent.getBroadcast(
        contexto, id, Intent(contexto, LugarReceiver::class.java).putExtra("id", id),
        PendingIntent.FLAG_UPDATE_CURRENT or if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0, // o Android escreve nele se chegou ou saiu
    )

    /** O Android esquece quando o celular reinicia ou o Piko é atualizado. */
    fun marcar(contexto: Context) {
        val mapa = contexto.getSystemService(LocationManager::class.java)
        val lugares = Config(contexto).gatilhos.filter { it.quando != Gatilho.Quando.NOTIFICACAO }
        (marcados.keys - lugares.map { it.id }.toSet()).toList().forEach { esquecer(contexto, it) }
        if (!permitido(contexto)) return
        for (g in lugares) {
            if (g.id in marcados) continue
            mapa.removeProximityAlert(recado(contexto, g.id))
            mapa.addProximityAlert(g.lugar.latitude, g.lugar.longitude, RAIO, -1, recado(contexto, g.id))
            marcados[g.id] = SystemClock.elapsedRealtime()
        }
    }

    private fun esquecer(contexto: Context, id: Int) {
        contexto.getSystemService(LocationManager::class.java).removeProximityAlert(recado(contexto, id))
        marcados.remove(id)
    }

    /** O Android disse que ela entrou ou saiu do lugar deste gatilho. */
    fun mudou(contexto: Context, id: Int, entrou: Boolean) {
        val config = Config(contexto)
        val g = config.gatilhos.firstOrNull { it.id == id } ?: return esquecer(contexto, id)
        val antes = config.guardado.getBoolean("dentro$id", false)
        config.guardado.edit().putBoolean("dentro$id", entrou).apply()
        val assentando = SystemClock.elapsedRealtime() - (marcados[id] ?: 0) < ASSENTA
        if (antes == entrou || entrou && assentando || (g.quando == Gatilho.Quando.CHEGAR) != entrou) return
        val ms = System.currentTimeMillis()
        if (descansou(g, ms) && disparar(g, config, ms, LocalDateTime.now())) Agenda.conferir(contexto)
    }
}

/** Só o Android fala com este receptor, pelo recado que o Piko deixou com ele. */
class LugarReceiver : BroadcastReceiver() {
    override fun onReceive(contexto: Context, recado: Intent) {
        if (!recado.hasExtra(LocationManager.KEY_PROXIMITY_ENTERING)) return
        Lugares.mudou(contexto, recado.getIntExtra("id", 0), recado.getBooleanExtra(LocationManager.KEY_PROXIMITY_ENTERING, false))
    }
}
