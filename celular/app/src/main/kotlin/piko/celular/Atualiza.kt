package piko.celular

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageInstaller
import android.content.pm.PackageManager
import android.os.Build
import android.os.PowerManager
import android.util.Log
import piko.nucleo.App
import piko.nucleo.PAGINA_DAS_VERSOES
import piko.nucleo.Regras
import piko.nucleo.baixar
import piko.nucleo.horaDeInstalar
import piko.nucleo.problemaDaVersao
import piko.nucleo.versaoNova
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.security.MessageDigest
import kotlin.concurrent.thread

/**
 * Procura uma versão nova na página do projeto, confere de quem ela é e a deixa pronta. Ela entra quando ninguém está usando o celular.
 * Só o Android instala: ele confere a assinatura de novo, e em alguns celulares ainda pede um toque da pessoa.
 */
object Atualiza {
    private const val TAREFA = 1
    private const val AVISO = 3
    private const val CANAL = "versao"
    private const val MAIOR = 80_000_000L // o Piko tem uns 10 MB
    private const val DIA = 24 * 3_600_000L

    private fun pronta(contexto: Context) = File(contexto.filesDir, "versao-nova.apk")

    /** A versão que já está baixada e conferida, ou vazio. */
    fun baixada(contexto: Context): String = if (pronta(contexto).exists()) Config(contexto).versaoPronta else ""

    /** Uma vez por dia, só no Wi-Fi. Vale também depois de o celular reiniciar. */
    fun marcar(contexto: Context) {
        val agenda = contexto.getSystemService(JobScheduler::class.java)
        if (!Config(contexto).atualizar) return agenda.cancel(TAREFA)
        if (agenda.getPendingJob(TAREFA) != null) return
        agenda.schedule(
            JobInfo.Builder(TAREFA, ComponentName(contexto, AtualizaServico::class.java)).setPeriodic(DIA).setPersisted(true)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_UNMETERED).setRequiresBatteryNotLow(true).build(),
        )
    }

    /** Devolve o que dizer à pessoa. Demora: fora da linha principal. */
    @Synchronized
    fun procurar(contexto: Context): String {
        val config = Config(contexto)
        val teste = if (BuildConfig.DEBUG) config.guardado.getString("versoes", null) else null
        val resposta = baixar(teste ?: PAGINA_DAS_VERSOES) ?: return "Não consegui ver se há versão nova. Tento de novo amanhã."
        val nova = (if (teste == null) versaoNova(resposta, BuildConfig.VERSION_NAME) else versaoNova(resposta, BuildConfig.VERSION_NAME, teste))
            ?: return "Esta é a versão mais nova.".also { esquecer(contexto) }
        if (baixada(contexto) == nova.nome) return "A versão ${nova.nome} já está baixada."
        val chegando = File(contexto.filesDir, "versao-chegando.apk")
        try {
            copiar(nova.arquivo, chegando)
            val problema = conferir(contexto, chegando)
            if (problema.isNotEmpty()) {
                Log.w("Piko", "versão ${nova.nome} recusada: $problema")
                return "Não instalei a versão ${nova.nome}: $problema."
            }
            esquecer(contexto)
            config.versaoPronta = nova.nome
            chegando.renameTo(pronta(contexto))
            return "Baixei a versão ${nova.nome}. Ela entra quando você não estiver usando o celular."
        } catch (erro: IOException) {
            Log.w("Piko", "versão ${nova.nome} não chegou", erro)
            return "Não consegui baixar a versão ${nova.nome}. Tento de novo amanhã."
        } finally {
            chegando.delete()
        }
    }

    fun esquecer(contexto: Context) {
        pronta(contexto).delete()
        Config(contexto).apply { versaoPronta = ""; pediToque = false }
        contexto.getSystemService(NotificationManager::class.java).cancel(AVISO)
    }

    private fun copiar(de: String, para: File) {
        val linha = URI(de).toURL().openConnection() as HttpURLConnection
        linha.connectTimeout = 15_000
        linha.readTimeout = 30_000
        linha.setRequestProperty("user-agent", "piko")
        if (linha.responseCode != 200) throw IOException("resposta ${linha.responseCode}")
        linha.inputStream.use { chega ->
            para.outputStream().use { fica ->
                val pedaco = ByteArray(64 * 1024)
                var total = 0L
                while (true) {
                    val n = chega.read(pedaco)
                    if (n < 0) break
                    total += n
                    if (total > MAIOR) throw IOException("grande demais")
                    fica.write(pedaco, 0, n)
                }
            }
        }
    }

    private fun conferir(contexto: Context, arquivo: File): String {
        val nele = contexto.packageManager.getPackageArchiveInfo(arquivo.path, ASSINATURAS)
        val aqui = contexto.packageManager.getPackageInfo(contexto.packageName, ASSINATURAS)
        return problemaDaVersao(nele?.packageName, contexto.packageName, nele?.longVersionCode ?: 0, aqui.longVersionCode, nele.assinadoPor(), aqui.assinadoPor())
    }

    // O jeito antigo vai junto: em alguns Androids, só ele diz quem assinou um arquivo que não está instalado.
    @Suppress("DEPRECATION")
    @SuppressLint("PackageManagerGetSignatures") // aqui só se compara, e o Android confere de novo ao instalar
    private val ASSINATURAS = PackageManager.GET_SIGNING_CERTIFICATES or PackageManager.GET_SIGNATURES

    @Suppress("DEPRECATION")
    private fun PackageInfo?.assinadoPor(): Set<String> = (this?.signingInfo?.apkContentsSigners ?: this?.signatures).orEmpty().filterNotNull()
        .map { quem -> MessageDigest.getInstance("SHA-256").digest(quem.toByteArray()).joinToString("") { "%02x".format(it) } }.toSet()

    /** Instala a que está pronta, se ninguém está usando o celular. Se o Android já pediu o toque da pessoa, espera por ela. */
    fun quandoDer(contexto: Context, trabalhando: Boolean = false, naFrente: App? = null) {
        val config = Config(contexto)
        if (!config.atualizar || config.pediToque || baixada(contexto).isEmpty()) return
        val acesa = contexto.getSystemService(PowerManager::class.java).isInteractive
        val banco = VoltaServico.esperando || naFrente != null && Regras.banco(naFrente.nome, naFrente.pacote)
        if (horaDeInstalar(acesa, trabalhando, banco)) thread(name = "instalar") { instalar(contexto) }
    }

    @Synchronized
    fun instalar(contexto: Context) {
        val arquivo = pronta(contexto)
        try {
            if (conferir(contexto, arquivo).isNotEmpty()) return esquecer(contexto)
            val instalador = contexto.packageManager.packageInstaller
            instalador.mySessions.forEach { instalador.abandonSession(it.sessionId) }
            val como = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL).apply {
                setAppPackageName(contexto.packageName)
                setSize(arquivo.length())
                if (Build.VERSION.SDK_INT >= 31) setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
            }
            val numero = instalador.createSession(como)
            instalador.openSession(numero).use { vez ->
                vez.openWrite("piko", 0, arquivo.length()).use { fica ->
                    arquivo.inputStream().use { it.copyTo(fica) }
                    vez.fsync(fica)
                }
                val conta = Intent(contexto, AtualizaReceiver::class.java).setAction(AtualizaReceiver.COMO_FOI)
                val marca = PendingIntent.FLAG_UPDATE_CURRENT or if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0
                vez.commit(PendingIntent.getBroadcast(contexto, numero, conta, marca).intentSender)
            }
        } catch (erro: IOException) {
            Log.w("Piko", "não instalei a versão nova", erro)
        } catch (erro: SecurityException) {
            Log.w("Piko", "não instalei a versão nova", erro)
        }
    }

    /** O Android quer o sim da pessoa. Com ela no Piko, a pergunta abre já; senão, espera numa notificação. */
    fun pedirToque(contexto: Context, pergunta: Intent) {
        Config(contexto).pediToque = true
        val pagina = PikoServico.pagina
        if (pagina != null) {
            pagina.startActivity(pergunta)
            return
        }
        val toca = PendingIntent.getActivity(contexto, 0, pergunta, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        avisar(contexto, "Há uma versão nova do Piko", "Toque para instalar a ${baixada(contexto)}.", toca)
    }

    fun avisar(contexto: Context, titulo: String, texto: String, abre: PendingIntent) {
        val avisos = contexto.getSystemService(NotificationManager::class.java)
        avisos.createNotificationChannel(NotificationChannel(CANAL, "Versão nova", NotificationManager.IMPORTANCE_LOW))
        // Com grupo próprio, o Android não a esconde junto dos outros avisos do Piko.
        val aviso = Notification.Builder(contexto, CANAL).setSmallIcon(R.drawable.mascote_liso).setContentTitle(titulo).setContentText(texto)
            .setContentIntent(abre).setGroup("atualiza").setAutoCancel(true).build()
        avisos.notify(AVISO, aviso)
    }
}

/** A procura de todo dia. */
class AtualizaServico : JobService() {
    override fun onStartJob(vez: JobParameters): Boolean {
        thread(name = "versao") {
            Atualiza.procurar(this)
            Atualiza.quandoDer(this, PikoServico.vivo?.atendimento?.trabalhando == true)
            jobFinished(vez, false)
        }
        return true
    }

    override fun onStopJob(vez: JobParameters) = false // amanhã tem outra
}

/** O Android conta como foi a instalação, e que o Piko foi trocado ou o celular religado. */
class AtualizaReceiver : BroadcastReceiver() {
    @SuppressLint("UnsafeIntentLaunch") // a pergunta vem do instalador do Android: este receptor não aceita recado de outro aplicativo
    override fun onReceive(contexto: Context, recado: Intent) {
        when (recado.action) {
            COMO_FOI -> comoFoi(contexto, recado)
            Intent.ACTION_MY_PACKAGE_REPLACED -> {
                Atualiza.esquecer(contexto)
                val abre = PendingIntent.getActivity(contexto, 0, Intent(contexto, InicioActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
                Atualiza.avisar(contexto, "O Piko foi atualizado", "Agora é a versão ${BuildConfig.VERSION_NAME}.", abre)
                religar(contexto)
            }
            Intent.ACTION_BOOT_COMPLETED -> Unit
            else -> return
        }
        Atualiza.marcar(contexto)
        if (recado.action != COMO_FOI) {
            Agenda.conferir(contexto)
            Lugares.marcar(contexto)
        }
    }

    private fun comoFoi(contexto: Context, recado: Intent) {
        val fim = recado.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)
        if (fim == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            @Suppress("DEPRECATION") // o jeito novo só existe do Android 13 em diante
            val pergunta = recado.getParcelableExtra<Intent>(Intent.EXTRA_INTENT) ?: return
            return Atualiza.pedirToque(contexto, pergunta.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
        if (fim != PackageInstaller.STATUS_SUCCESS) Log.w("Piko", "a versão nova não entrou: ${recado.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)}")
    }

    /** O Android costuma me chamar de volta depois da troca. Se não chamar, e a pessoa me quer ligado, eu mesmo me ligo. */
    private fun religar(contexto: Context) {
        if (!Config(contexto).ligar || !Volta.liberada(contexto)) return
        val espera = goAsync()
        android.os.Handler(contexto.mainLooper).postDelayed(
            {
                if (PikoServico.vivo == null) Volta.ligar(contexto)
                android.os.Handler(contexto.mainLooper).postDelayed(espera::finish, 1500)
            },
            4000,
        )
    }

    companion object {
        const val COMO_FOI = "piko.celular.COMO_FOI"
    }
}
