package piko.celular

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import piko.nucleo.Agendado
import piko.nucleo.chegouAHora
import piko.nucleo.passouDaHora
import java.time.LocalDateTime
import java.time.ZoneId

/**
 * O que a pessoa deixou marcado. O Android me acorda na hora. Aviso sai na mesma hora; mensagem e rotina só com o celular desbloqueado e
 * comigo ligado. Antes disso, uma notificação conta que está esperando.
 */
object Agenda {
    private const val CANAL = "agenda"
    private const val ESPERA = "espera" // o número de um agendado volta a ser usado: o aviso do que já foi não pode passar por este
    private const val PRIMEIRO_AVISO = 1000 // os números menores são dos outros avisos

    private fun relogio(contexto: Context) = contexto.getSystemService(AlarmManager::class.java)

    private fun toque(contexto: Context) = PendingIntent.getBroadcast(
        contexto, 0, Intent(contexto, AgendaReceiver::class.java).setAction(AgendaReceiver.HORA), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )

    /** Marca o próximo no relógio do Android, que esquece tudo quando o celular reinicia. Devolve false se ele pode atrasar uns minutos. */
    fun marcar(contexto: Context): Boolean {
        val relogio = relogio(contexto)
        relogio.cancel(toque(contexto))
        val agora = LocalDateTime.now()
        val exato = Build.VERSION.SDK_INT < 31 || relogio.canScheduleExactAlarms()
        val proximo = Config(contexto).agendados.map { it.quando }.filter { it.isAfter(agora) }.minOrNull() ?: return exato
        acordar(contexto, proximo, exato)
        return exato
    }

    private fun acordar(contexto: Context, quando: LocalDateTime, exato: Boolean) {
        val ms = quando.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
        val relogio = relogio(contexto)
        try {
            if (exato) return relogio.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, ms, toque(contexto))
        } catch (_: SecurityException) {
            // a pessoa tirou a permissão neste instante: vai pelo jeito que pode atrasar
        }
        relogio.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, ms, toque(contexto))
    }

    /** Vê o que já é hora de fazer: quando o relógio toca, quando a pessoa desbloqueia o celular e quando eu ligo. */
    @Synchronized
    fun conferir(contexto: Context) {
        val config = Config(contexto)
        val agora = LocalDateTime.now()
        for (qual in config.agendados.sortedBy { it.quando }) {
            when {
                passouDaHora(qual, agora) -> {
                    tirar(contexto, qual)
                    avisar(contexto, qual, "Não fiz: passou muito da hora", qual.resumo())
                }
                !chegouAHora(qual, agora) -> Unit
                qual.tipo == Agendado.Tipo.AVISO -> {
                    tirar(contexto, qual)
                    avisar(contexto, qual, "Você me pediu para avisar", qual.texto)
                }
                PikoServico.vivo?.atendimento?.fazerAgendado(qual) != true -> esperar(contexto, qual)
            }
        }
        marcar(contexto)
    }

    /** Ainda não dá. Conto uma vez, e ela decide: desbloqueia, ou cancela na lista. */
    private fun esperar(contexto: Context, qual: Agendado) {
        val avisos = contexto.getSystemService(NotificationManager::class.java)
        if (avisos.activeNotifications.any { it.id == PRIMEIRO_AVISO + qual.id && it.tag == ESPERA }) return
        val falta = if (PikoServico.vivo == null) "Estou desligado. Me ligue, e eu faço." else "Desbloqueie o celular, e eu faço."
        avisar(contexto, qual, if (qual.tipo == Agendado.Tipo.MENSAGEM) "Hora da mensagem para ${qual.para}" else "Hora de “${qual.texto}”", falta, ESPERA)
    }

    /** Sai da lista antes de ser feito: se algo falhar no meio, nada vai duas vezes. */
    fun tirar(contexto: Context, qual: Agendado) {
        Config(contexto).apply { agendados = agendados.filter { it.id != qual.id } }
        contexto.getSystemService(NotificationManager::class.java).cancel(ESPERA, PRIMEIRO_AVISO + qual.id)
    }

    fun avisar(contexto: Context, qual: Agendado, titulo: String, texto: String, marca: String = "${System.currentTimeMillis()}") {
        val avisos = contexto.getSystemService(NotificationManager::class.java)
        avisos.createNotificationChannel(NotificationChannel(CANAL, "Agendados", NotificationManager.IMPORTANCE_HIGH))
        val abre = PendingIntent.getActivity(contexto, 0, Intent(contexto, InicioActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val aviso = Notification.Builder(contexto, CANAL).setSmallIcon(R.drawable.mascote_liso).setContentTitle(titulo).setContentText(texto)
            .setStyle(Notification.BigTextStyle().bigText(texto)).setContentIntent(abre).setAutoCancel(true)
            .setVisibility(Notification.VISIBILITY_PRIVATE).setCategory(Notification.CATEGORY_REMINDER).build() // bloqueado, o nome e o texto não aparecem
        avisos.notify(marca, PRIMEIRO_AVISO + qual.id, aviso)
    }
}

/** O relógio tocou, ou a hora do celular mudou. Só o Android fala com este receptor. */
class AgendaReceiver : BroadcastReceiver() {
    override fun onReceive(contexto: Context, recado: Intent) {
        when (recado.action) {
            HORA, Intent.ACTION_TIME_CHANGED, Intent.ACTION_TIMEZONE_CHANGED, PERMISSAO -> Agenda.conferir(contexto)
        }
    }

    companion object {
        const val HORA = "piko.celular.HORA"
        private const val PERMISSAO = "android.app.action.SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED"
    }
}
