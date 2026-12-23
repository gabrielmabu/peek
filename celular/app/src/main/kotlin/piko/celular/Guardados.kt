package piko.celular

import android.Manifest
import android.content.ContentUris
import android.content.ContentValues
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Environment
import android.provider.ContactsContract.CommonDataKinds.Phone
import android.provider.MediaStore
import android.provider.MediaStore.Files.FileColumns
import android.text.format.Formatter
import piko.nucleo.Arquivo
import piko.nucleo.Contato
import piko.nucleo.normalizar
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

/** A agenda e os arquivos do celular, quando a pessoa deu acesso. */
class Guardados(private val contexto: Context) {
    fun contatos(): List<Contato>? {
        if (contexto.checkSelfPermission(Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) return null
        val colunas = arrayOf(Phone.DISPLAY_NAME, Phone.NUMBER, Phone.NORMALIZED_NUMBER, Phone.TYPE, Phone.LABEL)
        val achados = mutableListOf<Contato>()
        // Os que a pessoa mais usa vêm primeiro.
        contexto.contentResolver.query(Phone.CONTENT_URI, colunas, null, null, "${Phone.STARRED} DESC, ${Phone.DISPLAY_NAME}")?.use {
            while (it.moveToNext()) {
                val etiqueta = it.getString(4)
                val semTipo = it.getInt(3) == Phone.TYPE_CUSTOM && etiqueta.isNullOrBlank()
                val tipo = if (semTipo) "telefone" else Phone.getTypeLabel(contexto.resources, it.getInt(3), etiqueta).toString().lowercase()
                achados += Contato(it.getString(0) ?: continue, it.getString(2) ?: it.getString(1) ?: continue, tipo)
            }
        }
        // O mesmo número costuma vir da conta do Google e do WhatsApp.
        return achados.distinctBy { it.nome to it.telefone.filter(Char::isDigit) }
    }

    fun arquivos(nome: String, tipo: String, ate: Int): List<Arquivo>? {
        if (!Environment.isExternalStorageManager()) return null
        val colunas = arrayOf(
            FileColumns._ID, FileColumns.DISPLAY_NAME, FileColumns.RELATIVE_PATH, FileColumns.DATE_TAKEN, FileColumns.DATE_MODIFIED, FileColumns.SIZE,
            FileColumns.MIME_TYPE,
        )
        val filtro = when (tipo) {
            "foto" -> "${FileColumns.MEDIA_TYPE} = ${FileColumns.MEDIA_TYPE_IMAGE}"
            "video" -> "${FileColumns.MEDIA_TYPE} = ${FileColumns.MEDIA_TYPE_VIDEO}"
            "audio" -> "${FileColumns.MEDIA_TYPE} = ${FileColumns.MEDIA_TYPE_AUDIO}"
            "documento" -> "${FileColumns.MIME_TYPE} LIKE 'application/%' OR ${FileColumns.MIME_TYPE} LIKE 'text/%'"
            else -> "${FileColumns.MIME_TYPE} IS NOT NULL" // as pastas não têm tipo
        }
        val procurado = normalizar(nome).split(' ')
        val achados = mutableListOf<Arquivo>()
        // A mesma ordem da janela de fotos do Android: a hora em que a foto foi tirada e, sem ela, a do arquivo.
        val ordem = "COALESCE(${FileColumns.DATE_TAKEN}, ${FileColumns.DATE_MODIFIED} * 1000) DESC, ${FileColumns._ID} DESC"
        contexto.contentResolver.query(TODOS, colunas, filtro, null, ordem)?.use {
            while (it.moveToNext() && achados.size < ate) {
                val dele = it.getString(1) ?: continue
                val limpo = normalizar(dele.replace(Regex("[._-]"), " "))
                if (procurado.any { p -> p !in limpo }) continue
                val pasta = it.getString(2)?.trimEnd('/').orEmpty().ifEmpty { "pasta principal" }
                val onde = ContentUris.withAppendedId(TODOS, it.getLong(0))
                val milissegundos = if (it.isNull(3)) it.getLong(4) * 1000 else it.getLong(3)
                val momento = Instant.ofEpochMilli(milissegundos).atZone(ZoneId.systemDefault()).toLocalDateTime()
                achados += Arquivo(dele, pasta, quando(momento), Formatter.formatShortFileSize(contexto, it.getLong(5)), it.getString(6).orEmpty(), onde, momento)
            }
        }
        return achados
    }

    private fun quando(momento: LocalDateTime): String {
        val hora = momento.format(DateTimeFormatter.ofPattern("HH:mm"))
        return when (momento.toLocalDate()) {
            LocalDate.now() -> "hoje às $hora"
            LocalDate.now().minusDays(1) -> "ontem às $hora"
            else -> momento.format(DateTimeFormatter.ofPattern("dd/MM/yyyy"))
        }
    }

    /** Lixeira do próprio Android: a galeria e o aplicativo de arquivos sabem devolver. */
    fun apagar(arquivos: List<Arquivo>): Int = arquivos.count {
        try {
            val lixo = ContentValues().apply { put(MediaStore.MediaColumns.IS_TRASHED, 1) }
            contexto.contentResolver.update(it.origem as Uri, lixo, null, null) == 1
        } catch (_: SecurityException) {
            false
        } catch (_: IllegalStateException) {
            false
        }
    }

    private companion object {
        val TODOS: Uri = MediaStore.Files.getContentUri(MediaStore.VOLUME_EXTERNAL)
    }
}
