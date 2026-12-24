package ficticio

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Person
import android.app.RemoteInput
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import android.os.Build
import android.util.Log

/** Uma mensagem que chega, com o campo de responder na notificação, como no aplicativo de verdade. O computador manda `chega`. */
class RespostaReceiver : BroadcastReceiver() {
    override fun onReceive(contexto: Context, recado: Intent) {
        val avisos = contexto.getSystemService(NotificationManager::class.java)
        recado.getStringExtra("chega")?.let { return chegou(contexto, avisos, it.substringBefore('|'), it.substringAfter('|')) }
        val texto = RemoteInput.getResultsFromIntent(recado)?.getCharSequence("resposta") ?: return
        Log.i("MensagemTeste", "${recado.getStringExtra("quem")}|$texto")
        avisos.cancelAll()
    }

    private fun chegou(contexto: Context, avisos: NotificationManager, quem: String, texto: String) {
        avisos.createNotificationChannel(NotificationChannel("conversa", "Conversas", NotificationManager.IMPORTANCE_HIGH))
        val volta = Intent(contexto, RespostaReceiver::class.java).putExtra("quem", quem)
        val marca = PendingIntent.FLAG_UPDATE_CURRENT or if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0
        val figura = Icon.createWithResource(contexto, android.R.drawable.ic_menu_send)
        val responder = Notification.Action.Builder(figura, "Responder", PendingIntent.getBroadcast(contexto, 0, volta, marca))
            .addRemoteInput(RemoteInput.Builder("resposta").setLabel("Mensagem").build()).build()
        val pessoa = Person.Builder().setName(quem).build()
        val conversa = Notification.MessagingStyle(Person.Builder().setName("Eu").build()).addMessage(texto, System.currentTimeMillis(), pessoa)
        // Como no aplicativo de verdade, a notificação de um áudio não diz o que foi falado.
        val abre = Intent(contexto, MensageiroActivity::class.java).putExtra("quem", quem).putExtra("audio", "voz" in texto)
        val toque = PendingIntent.getActivity(contexto, 1, abre, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        avisos.notify(1, Notification.Builder(contexto, "conversa").setContentIntent(toque).setSmallIcon(android.R.drawable.ic_menu_send).setStyle(conversa).addAction(responder).build())
    }
}
