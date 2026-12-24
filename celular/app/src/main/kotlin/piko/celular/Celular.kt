package piko.celular

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.app.KeyguardManager
import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Path
import android.graphics.Rect
import android.hardware.camera2.CameraAccessException
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.AudioManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.provider.AlarmClock
import android.provider.CalendarContract
import android.provider.MediaStore
import android.util.Base64
import android.view.Display
import android.view.KeyEvent
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction
import android.view.accessibility.AccessibilityNodeInfo.RangeInfo
import android.view.accessibility.AccessibilityWindowInfo
import android.view.inputmethod.EditorInfo
import piko.nucleo.Abre
import piko.nucleo.Aparelho
import piko.nucleo.App
import piko.nucleo.Arquivo
import piko.nucleo.CLAUDE_DO_CELULAR
import piko.nucleo.Caixa
import piko.nucleo.Destino
import piko.nucleo.Direcao
import piko.nucleo.Foto
import piko.nucleo.Imagem
import piko.nucleo.No
import piko.nucleo.Notificacao
import piko.nucleo.Tecla
import piko.nucleo.botaoDeEnviar
import piko.nucleo.foiEnviado
import piko.nucleo.porQueNaoEnviei
import java.io.ByteArrayOutputStream
import java.time.LocalDateTime
import java.time.ZoneId
import java.util.Optional
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** O celular de verdade, pela acessibilidade. Nada aqui roda na linha principal: ler e tocar demoram. */
class Celular(private val servico: PikoServico, private val painel: Painel) : Aparelho {
    override val meuPacote: String = servico.packageName
    private val pacotes: PackageManager = servico.packageManager
    private val guardados = Guardados(servico)
    val nomes = Nomes(servico)
    private var instalados: Pair<Long, List<App>> = 0L to emptyList()

    @Volatile
    private var ultimaMudanca = 0L

    @Volatile
    private var carregando = false

    fun mudou(evento: AccessibilityEvent) {
        val de = evento.packageName?.toString()
        // O relógio e os ícones da barra de cima mudam o tempo todo, e isso não é a tela carregando.
        val barra = de == Nomes.SISTEMA && evento.eventType == AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED
        if (de != meuPacote && !barra) ultimaMudanca = SystemClock.uptimeMillis()
    }

    // --- ler ---

    override fun marcarAgenda() = Agenda.marcar(servico)

    override fun notificacoes() = OuvinteServico.todas(servico, nomes)

    override fun responder(a: Notificacao, texto: String) = OuvinteServico.responder(servico, a.origem, texto)

    override fun ondeEstou() = Lugares.agora(servico)

    override fun marcarLugares() = Lugares.marcar(servico)

    fun bloqueado() = servico.getSystemService(KeyguardManager::class.java).isKeyguardLocked

    override fun olhar(): Foto {
        val altura = servico.resources.displayMetrics.heightPixels
        if (bloqueado()) {
            return Foto(Nomes.SISTEMA, "Tela de bloqueio", emptyList(), altura, bloqueado = true)
        }
        for (tentativa in 1..6) {
            lerJanelas(altura)?.let { return it }
            Thread.sleep(150) // a janela está trocando
        }
        return Foto("", "", emptyList(), altura)
    }

    private fun lerJanelas(altura: Int): Foto? {
        val todas = servico.windows // de cima para baixo
        val boas = todas.filter {
            it.type != AccessibilityWindowInfo.TYPE_ACCESSIBILITY_OVERLAY && it.type != AccessibilityWindowInfo.TYPE_INPUT_METHOD
        }
        val frente = boas.firstOrNull { it.isFocused } ?: boas.firstOrNull { it.isActive }
            ?: boas.firstOrNull { it.type == AccessibilityWindowInfo.TYPE_APPLICATION } ?: return null
        val raiz = frente.root ?: return null
        val pacote = raiz.packageName?.toString().orEmpty()
        // Um menu aberto é outra janela, por cima da que está em uso.
        val acima = boas.takeWhile { it.id != frente.id }.filter { it.type == AccessibilityWindowInfo.TYPE_APPLICATION }
            .mapNotNull { it.root }.filter { it.packageName?.toString() == pacote }
        val leitura = Leitura()
        val raizes = (listOf(raiz) + acima).map { copiar(it, leitura, 0) }
        carregando = leitura.carregando
        return Foto(pacote, nomes.de(pacote), raizes, altura, todas.any { it.type == AccessibilityWindowInfo.TYPE_INPUT_METHOD })
    }

    private class Leitura {
        var quantos = 0
        var carregando = false
        val prazo = SystemClock.uptimeMillis() + 3000
    }

    private fun copiar(n: AccessibilityNodeInfo, leitura: Leitura, fundo: Int): No {
        leitura.quantos++
        val r = Rect().also(n::getBoundsInScreen)
        val visivel = n.isVisibleToUser
        if (visivel && n.className == "android.widget.ProgressBar" && semFim(n.rangeInfo)) leitura.carregando = true
        val desce = (visivel || r.isEmpty) && fundo < 80 && leitura.quantos < 5000 && SystemClock.uptimeMillis() < leitura.prazo
        val filhos = if (desce) (0 until n.childCount).mapNotNull(n::getChild).map { copiar(it, leitura, fundo + 1) } else emptyList()
        val texto = if (n.isShowingHintText) "" else n.text?.toString().orEmpty()
        // O estado, como “Ativado” num atalho do sistema, vem separado do nome. Na chave, `marcado` já diz.
        val estado = if (n.isCheckable) "" else n.stateDescription?.toString().orEmpty()
        val descricao = listOf(n.contentDescription?.toString().orEmpty(), estado).filter { it.isNotBlank() }.joinToString(", ")
        return No(
            texto = texto,
            descricao = descricao.ifEmpty { if (texto.isEmpty() && filhos.isEmpty()) n.tooltipText?.toString().orEmpty() else "" },
            dica = n.hintText?.toString().orEmpty(),
            recurso = n.viewIdResourceName.orEmpty(),
            caixa = Caixa(r.left, r.top, r.right, r.bottom),
            clicavel = n.isClickable,
            editavel = n.isEditable,
            marcavel = n.isCheckable,
            marcado = @Suppress("DEPRECATION") n.isChecked,
            rolavel = n.isScrollable,
            senha = n.isPassword,
            ligado = n.isEnabled,
            visivel = visivel,
            selecionado = n.isSelected,
            focado = n.isFocused,
            filhos = filhos,
            origem = n,
            abre = abre(n),
            lista = n.collectionInfo != null || LISTAS.containsMatchIn(n.className ?: ""),
        )
    }

    /** O Chrome diz o papel de cada pedaço da página. Nos aplicativos, quem diz é a classe. */
    private fun abre(n: AccessibilityNodeInfo): Abre {
        val papel = n.extras.getCharSequence("AccessibilityNodeInfo.chromeRole")?.toString()
        return when (papel) {
            "date" -> Abre.CALENDARIO
            "comboBoxSelect", "comboBoxMenuButton" -> Abre.OPCOES
            // Um Chrome antigo chama a lista de botão, mas dá a ela a mesma classe dos aplicativos.
            null, "popUpButton" -> if (n.className == "android.widget.Spinner") Abre.OPCOES else Abre.NADA
            else -> Abre.NADA
        }
    }

    /** A roda que gira sem dizer quanto falta. Do Android 16 em diante, ela diz que é desse tipo. */
    private fun semFim(quanto: RangeInfo?) =
        quanto == null || (Build.VERSION.SDK_INT >= 36 && quanto.type == RangeInfo.RANGE_TYPE_INDETERMINATE)

    override fun esperarQuieta() {
        val comeco = SystemClock.uptimeMillis()
        fun passou() = SystemClock.uptimeMillis() - comeco
        Thread.sleep(250)
        while (passou() < 2500) {
            val parada = SystemClock.uptimeMillis() - ultimaMudanca
            if (parada >= 350) break
            Thread.sleep(350 - parada)
        }
        // Uma roda girando quer dizer que o conteúdo ainda vem.
        while (passou() < 8000) {
            olhar()
            if (!carregando) return
            Thread.sleep(400)
        }
    }

    override fun dormir(ms: Long) = Thread.sleep(ms)

    override fun pessoaTocou() = painel.tocaramFora.getAndSet(false)

    override fun imagem(): Imagem? {
        val chegou = ArrayBlockingQueue<Optional<Bitmap>>(1)
        painel.sumir(true)
        try {
            Thread.sleep(150)
            servico.takeScreenshot(
                Display.DEFAULT_DISPLAY,
                servico.mainExecutor,
                object : AccessibilityService.TakeScreenshotCallback {
                    override fun onSuccess(foto: AccessibilityService.ScreenshotResult) {
                        foto.hardwareBuffer.use { chegou.offer(Optional.ofNullable(Bitmap.wrapHardwareBuffer(it, foto.colorSpace)?.copy(Bitmap.Config.ARGB_8888, false))) }
                    }

                    override fun onFailure(codigo: Int) {
                        chegou.offer(Optional.empty())
                    }
                },
            )
            val inteira = chegou.poll(5, TimeUnit.SECONDS)?.orElse(null) ?: return null
            val escala = minOf(1.0, 1280.0 / maxOf(inteira.width, inteira.height))
            val menor = Bitmap.createScaledBitmap(inteira, (inteira.width * escala).toInt(), (inteira.height * escala).toInt(), true)
            val bytes = listOf(75, 50, 25).firstNotNullOf { q ->
                ByteArrayOutputStream().also { menor.compress(Bitmap.CompressFormat.JPEG, q, it) }.toByteArray().takeIf { it.size < IMAGEM || q == 25 }
            }
            return Imagem(Base64.encodeToString(bytes, Base64.NO_WRAP), menor.width, menor.height, escala)
        } finally {
            painel.sumir(false)
        }
    }

    // --- agir ---

    /** O pedaço da tela como está agora. null se ele sumiu ou se já diz outra coisa. */
    private fun atual(no: No): AccessibilityNodeInfo? {
        val n = no.origem as? AccessibilityNodeInfo ?: return null
        if (!n.refresh()) return null
        val texto = if (n.isShowingHintText) "" else n.text?.toString().orEmpty()
        return n.takeIf { no.editavel || texto == no.texto }
    }

    override fun tocar(no: No, segurar: Boolean): Boolean {
        val n = atual(no) ?: return false
        val acao = if (segurar) AccessibilityAction.ACTION_LONG_CLICK else AccessibilityAction.ACTION_CLICK
        if (acao in n.actionList && painel.tocando { n.performAction(acao.id) }) return true
        val r = Rect().also(n::getBoundsInScreen)
        return !r.isEmpty && passarODedo(r.exactCenterX(), r.exactCenterY(), duracao = if (segurar) 900 else 60)
    }

    override fun tocarEm(x: Int, y: Int) = passarODedo(x.toFloat(), y.toFloat(), duracao = 60)

    override fun escrever(no: No, texto: String): Boolean {
        val n = atual(no) ?: return false
        if (n.isPassword) return false
        if (!n.isFocused) n.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
        val antes = escrito(n)
        val dados = Bundle().apply { putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, texto) }
        n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, dados)
        // O aplicativo pode formatar o que recebe: “50,00” vira “R$ 50,00”. Quem confere é o núcleo; aqui basta ter mudado.
        fun mudou(): Boolean {
            for (i in 1..6) {
                n.refresh()
                if (escrito(n).let { it == texto || it != antes }) return true
                Thread.sleep(80)
            }
            return false
        }
        if (mudou()) return true
        if (!n.isFocused) painel.tocando { n.performAction(AccessibilityNodeInfo.ACTION_CLICK) }
        if (Build.VERSION.SDK_INT >= 33) {
            val teclado = servico.inputMethod?.currentInputConnection
            if (teclado != null) {
                teclado.setSelection(0, antes.length)
                teclado.commitText(texto, 1, null)
                if (mudou()) return true
            }
        }
        servico.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("Piko", texto))
        val tudo = Bundle().apply {
            putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_START_INT, 0)
            putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_END_INT, antes.length)
        }
        n.performAction(AccessibilityNodeInfo.ACTION_SET_SELECTION, tudo)
        n.performAction(AccessibilityNodeInfo.ACTION_PASTE)
        return mudou()
    }

    private fun escrito(n: AccessibilityNodeInfo) = if (n.isShowingHintText) "" else n.text?.toString().orEmpty()

    override fun enter(no: No): Boolean {
        val n = atual(no) ?: return false
        if (!n.isFocused) n.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
        n.refresh()
        if (AccessibilityAction.ACTION_IME_ENTER in n.actionList && n.performAction(AccessibilityAction.ACTION_IME_ENTER.id)) return true
        if (Build.VERSION.SDK_INT < 33) return false
        val teclado = servico.inputMethod ?: return false
        val campo = teclado.currentInputEditorInfo ?: return false
        teclado.currentInputConnection?.performEditorAction(campo.imeOptions and EditorInfo.IME_MASK_ACTION) ?: return false
        return true
    }

    override fun rolar(no: No, direcao: Direcao): Boolean {
        val n = (no.origem as? AccessibilityNodeInfo)?.takeIf { no.rolavel && it.refresh() }
        if (n != null) {
            val (certa, antiga) = when (direcao) {
                Direcao.BAIXO -> AccessibilityAction.ACTION_SCROLL_DOWN to AccessibilityAction.ACTION_SCROLL_FORWARD
                Direcao.CIMA -> AccessibilityAction.ACTION_SCROLL_UP to AccessibilityAction.ACTION_SCROLL_BACKWARD
                Direcao.DIREITA -> AccessibilityAction.ACTION_SCROLL_RIGHT to AccessibilityAction.ACTION_SCROLL_FORWARD
                Direcao.ESQUERDA -> AccessibilityAction.ACTION_SCROLL_LEFT to AccessibilityAction.ACTION_SCROLL_BACKWARD
            }
            val tem = n.actionList
            listOf(certa, antiga).firstOrNull { it in tem }?.let { return n.performAction(it.id) }
            if (ROLAGENS.any { it in tem }) return false // rola, mas para este lado acabou
        }
        val c = no.caixa
        val (dx, dy) = when (direcao) {
            Direcao.BAIXO -> 0f to -0.3f
            Direcao.CIMA -> 0f to 0.3f
            Direcao.DIREITA -> -0.35f to 0f
            Direcao.ESQUERDA -> 0.35f to 0f
        }
        return passarODedo(c.x - dx * c.largura, c.y - dy * c.altura, c.x + dx * c.largura, c.y + dy * c.altura, 350)
    }

    override fun arrastar(no: No, direcao: Direcao): Boolean {
        if (atual(no) == null) return false
        val c = no.caixa
        val borda = minOf(c.altura / 2, c.largura / 5).toFloat()
        val meio = c.y.toFloat()
        return when (direcao) {
            Direcao.DIREITA -> passarODedo(c.esquerda + borda, meio, c.direita - 4f, meio, 700)
            Direcao.ESQUERDA -> passarODedo(c.direita - borda, meio, c.esquerda + 4f, meio, 700)
            Direcao.BAIXO -> passarODedo(c.x.toFloat(), meio, c.x.toFloat(), meio + c.altura * 2, 500)
            Direcao.CIMA -> passarODedo(c.x.toFloat(), meio, c.x.toFloat(), meio - c.altura * 2, 500)
        }
    }

    /** Um dedo de mentira. O mascote e o painel deixam passar, para o Piko não tocar nele mesmo. */
    private fun passarODedo(x: Float, y: Float, ateX: Float = x, ateY: Float = y, duracao: Long): Boolean = painel.tocando {
        val caminho = Path().apply {
            moveTo(maxOf(x, 0f), maxOf(y, 0f))
            if (x != ateX || y != ateY) lineTo(maxOf(ateX, 0f), maxOf(ateY, 0f))
        }
        val gesto = GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(caminho, 0, duracao)).build()
        val fim = CountDownLatch(1)
        var certo = false
        painel.dedoDoPiko(true)
        try {
            val aceito = servico.dispatchGesture(
                gesto,
                object : AccessibilityService.GestureResultCallback() {
                    override fun onCompleted(feito: GestureDescription?) {
                        certo = true
                        fim.countDown()
                    }

                    override fun onCancelled(feito: GestureDescription?) = fim.countDown()
                },
                null,
            )
            if (aceito) fim.await(duracao + 3000, TimeUnit.MILLISECONDS)
        } finally {
            painel.dedoDoPiko(false)
        }
        certo
    }

    override fun tecla(tecla: Tecla) = servico.performGlobalAction(
        when (tecla) {
            Tecla.VOLTAR -> AccessibilityService.GLOBAL_ACTION_BACK
            Tecla.INICIO -> AccessibilityService.GLOBAL_ACTION_HOME
            Tecla.RECENTES -> AccessibilityService.GLOBAL_ACTION_RECENTS
            Tecla.NOTIFICACOES -> AccessibilityService.GLOBAL_ACTION_NOTIFICATIONS
            Tecla.ATALHOS -> AccessibilityService.GLOBAL_ACTION_QUICK_SETTINGS
        },
    )

    override fun ajustar(o: String): Boolean {
        val som = servico.getSystemService(AudioManager::class.java)
        fun volume(como: Int): Boolean {
            som.adjustStreamVolume(AudioManager.STREAM_MUSIC, como, AudioManager.FLAG_SHOW_UI)
            return true
        }
        fun musica(tecla: Int): Boolean {
            som.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, tecla))
            som.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, tecla))
            return true
        }
        return when (o) {
            "ligar_lanterna" -> lanterna(true)
            "desligar_lanterna" -> lanterna(false)
            "aumentar_volume" -> volume(AudioManager.ADJUST_RAISE) && volume(AudioManager.ADJUST_RAISE)
            "abaixar_volume" -> volume(AudioManager.ADJUST_LOWER) && volume(AudioManager.ADJUST_LOWER)
            "tirar_o_som" -> volume(AudioManager.ADJUST_MUTE)
            "tocar_ou_pausar" -> musica(KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE)
            "proxima_musica" -> musica(KeyEvent.KEYCODE_MEDIA_NEXT)
            "musica_anterior" -> musica(KeyEvent.KEYCODE_MEDIA_PREVIOUS)
            else -> false
        }
    }

    private fun lanterna(ligar: Boolean): Boolean {
        val cameras = servico.getSystemService(CameraManager::class.java)
        return try {
            val comLuz = cameras.cameraIdList.firstOrNull { cameras.getCameraCharacteristics(it)[CameraCharacteristics.FLASH_INFO_AVAILABLE] == true }
            comLuz?.let { cameras.setTorchMode(it, ligar) } != null
        } catch (_: CameraAccessException) {
            false
        }
    }

    // --- abrir ---

    override fun aplicativos(): List<App> {
        val agora = SystemClock.uptimeMillis()
        if (instalados.second.isEmpty() || agora - instalados.first > 60_000) instalados = agora to nomes.todos()
        return instalados.second
    }

    override fun abrir(app: App): Boolean {
        val abre = pacotes.getLaunchIntentForPackage(app.pacote) ?: return false
        return comecar(abre).isEmpty()
    }

    private fun comecar(pedido: Intent, falta: String = "não há um aplicativo para isso neste celular"): String = try {
        servico.startActivity(pedido.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        ""
    } catch (_: ActivityNotFoundException) {
        falta
    } catch (_: SecurityException) {
        "o Android não deixou abrir isso"
    }

    override fun abrir(destino: Destino): String = when (destino) {
        is Destino.Endereco -> comecar(Intent(Intent.ACTION_VIEW, Uri.parse(destino.url)).addCategory(Intent.CATEGORY_BROWSABLE))
        is Destino.Conversa -> {
            val endereco = Uri.Builder().scheme("whatsapp").authority("send").appendQueryParameter("phone", destino.numero)
            if (destino.texto.isNotEmpty()) endereco.appendQueryParameter("text", destino.texto)
            val abre = Intent(Intent.ACTION_VIEW, endereco.build())
            comecar(abre.setPackage(mensageiro()), SEM_WHATSAPP)
        }
        is Destino.Telefone -> comecar(Intent(Intent.ACTION_DIAL, Uri.fromParts("tel", "+${destino.numero}", null)))
        is Destino.Email -> comecar(
            Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:${destino.para}?subject=${Uri.encode(destino.assunto)}&body=${Uri.encode(destino.corpo)}"))
                .putExtra(Intent.EXTRA_EMAIL, destino.para.split(',').filter { it.isNotEmpty() }.toTypedArray())
                .putExtra(Intent.EXTRA_SUBJECT, destino.assunto).putExtra(Intent.EXTRA_TEXT, destino.corpo),
        )
        is Destino.Compromisso -> comecar(
            Intent(Intent.ACTION_INSERT, CalendarContract.Events.CONTENT_URI)
                .putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, quando(destino.inicio))
                .putExtra(CalendarContract.EXTRA_EVENT_END_TIME, quando(destino.fim))
                .putExtra(CalendarContract.Events.TITLE, destino.titulo).putExtra(CalendarContract.Events.EVENT_LOCATION, destino.local),
        )
        is Destino.Alarme -> comecar(
            Intent(AlarmClock.ACTION_SET_ALARM).putExtra(AlarmClock.EXTRA_HOUR, destino.hora).putExtra(AlarmClock.EXTRA_MINUTES, destino.minuto)
                .putExtra(AlarmClock.EXTRA_MESSAGE, destino.nome).putExtra(AlarmClock.EXTRA_SKIP_UI, true),
        )
        is Destino.Contagem -> comecar(
            Intent(AlarmClock.ACTION_SET_TIMER).putExtra(AlarmClock.EXTRA_LENGTH, destino.segundos)
                .putExtra(AlarmClock.EXTRA_MESSAGE, destino.nome).putExtra(AlarmClock.EXTRA_SKIP_UI, true),
        )
        is Destino.Camera -> comecar(
            Intent(MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA).apply {
                if (!destino.frente) return@apply
                // Cada fabricante atende por um nome.
                putExtra("android.intent.extras.CAMERA_FACING", 1)
                putExtra("android.intent.extras.LENS_FACING_FRONT", 1)
                putExtra("android.intent.extra.USE_FRONT_CAMERA", true)
            },
        )
        is Destino.Ver -> {
            val onde = destino.arquivo.origem as Uri
            comecar(Intent(Intent.ACTION_VIEW).setDataAndType(onde, tipo(onde)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
        }
        is Destino.Compartilhar -> compartilhar(destino)
    }

    private fun quando(texto: String) = LocalDateTime.parse(texto).atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()

    private fun tipo(onde: Uri) = servico.contentResolver.getType(onde) ?: "*/*"

    /** O WhatsApp comum, se houver. Senão, quem mais atender por ele, como o WhatsApp Business. */
    private fun mensageiro(): String? {
        val quem = pacotes.queryIntentActivities(Intent(Intent.ACTION_VIEW, Uri.parse("whatsapp://send?phone=0")), 0).map { it.activityInfo.packageName }
        return quem.firstOrNull { it == "com.whatsapp" } ?: quem.firstOrNull()
    }

    private fun compartilhar(destino: Destino.Compartilhar): String {
        val quais = destino.arquivos.map { it.origem as Uri }
        val envia = if (quais.size == 1) {
            Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_STREAM, quais.single())
        } else {
            Intent(Intent.ACTION_SEND_MULTIPLE).putParcelableArrayListExtra(Intent.EXTRA_STREAM, ArrayList(quais))
        }
        envia.type = quais.map(::tipo).distinct().singleOrNull() ?: "*/*"
        envia.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        envia.clipData = ClipData.newUri(servico.contentResolver, "Piko", quais.first()).apply { quais.drop(1).forEach { addItem(ClipData.Item(it)) } }
        if (destino.numero.isNotEmpty()) {
            return comecar(envia.setPackage(mensageiro() ?: return SEM_WHATSAPP).putExtra("jid", "${destino.numero}@s.whatsapp.net"), SEM_WHATSAPP)
        }
        if (destino.app.isNotEmpty()) return comecar(envia.setPackage(destino.app), "esse aplicativo não recebe arquivos assim")
        return comecar(Intent.createChooser(envia, null).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
    }

    // --- agenda e arquivos ---

    override fun contatos() = guardados.contatos()

    override fun arquivos(nome: String, tipo: String, ate: Int) = guardados.arquivos(nome, tipo, ate)

    override fun apagar(arquivos: List<Arquivo>) = guardados.apagar(arquivos)

    // --- sair de cena ---

    override fun recebePix(app: App) = SairActivity.portaDoPix(servico, app.pacote, "") != null

    override fun comoVolto() = Volta.como(servico)

    override fun sairDeCena(app: App, copiar: String, pix: Boolean) {
        if (copiar.isNotEmpty()) {
            servico.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("Piko", copiar))
        }
        VoltaServico.esperar(servico, app.pacote)
        servico.startActivity(SairActivity.para(servico, app, if (pix) copiar else ""))
        servico.disableSelf() // já: o banco pode estar abrindo agora mesmo
    }

    /**
     * Abre uma conversa nova no Claude com o pedido, que também fica copiado, e o envia. É só isso que eu toco ali: o resto daquela tela é da
     * pessoa, porque é lá que ela permite o que ele pode usar. `quer` diz se ela ainda não mandou parar.
     */
    fun levarAoClaude(pedido: String, anotar: (String) -> Unit, quer: () -> Boolean): String {
        servico.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("Piko", pedido))
        val texto = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, pedido).setPackage(CLAUDE_DO_CELULAR)
        if (comecar(texto).isEmpty()) {
            return if (enviarNoClaude(pedido, anotar, quer)) ENVIADO else "Abri o Claude com o seu pedido. Se ele não aparecer escrito, é só colar. Depois, envie."
        }
        val abre = servico.packageManager.getLaunchIntentForPackage(CLAUDE_DO_CELULAR) ?: return "Não achei o aplicativo do Claude neste celular."
        return if (comecar(abre).isEmpty()) "Copiei o seu pedido e abri o Claude. Cole na conversa e envie." else "Copiei o seu pedido, mas não consegui abrir o Claude."
    }

    /** Um toque só: se o texto não sair do campo, tocar de novo poderia enviar duas vezes. */
    private fun enviarNoClaude(pedido: String, anotar: (String) -> Unit, quer: () -> Boolean): Boolean {
        val limite = SystemClock.uptimeMillis() + ABRIR_O_CLAUDE
        while (quer() && SystemClock.uptimeMillis() < limite) {
            Thread.sleep(300)
            val botao = botaoDeEnviar(olhar(), pedido) ?: continue
            if (!quer() || !tocar(botao, segurar = false)) return false
            return (1..15).any {
                Thread.sleep(200)
                foiEnviado(olhar(), pedido)
            }.also { if (!it) anotar("toquei em enviar, e o texto não saiu do campo") }
        }
        if (quer()) anotar(porQueNaoEnviei(olhar(), pedido))
        return false
    }

    companion object {
        const val ENVIADO = "Mandei para o Claude."
        private const val ABRIR_O_CLAUDE = 12_000L
        private const val IMAGEM = 100_000 // maior do que isto, a resposta não cabe no que o Claude aceita de um conector
        private const val SEM_WHATSAPP = "o WhatsApp não está instalado neste celular"
        private val LISTAS = Regex("(?:ListView|RecyclerView|GridView)$")
        private val ROLAGENS = listOf(
            AccessibilityAction.ACTION_SCROLL_FORWARD, AccessibilityAction.ACTION_SCROLL_BACKWARD, AccessibilityAction.ACTION_SCROLL_DOWN,
            AccessibilityAction.ACTION_SCROLL_UP, AccessibilityAction.ACTION_SCROLL_LEFT, AccessibilityAction.ACTION_SCROLL_RIGHT,
        )
    }
}
