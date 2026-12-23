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
import android.text.format.Formatter
import piko.nucleo.Arquivo
import piko.nucleo.Contato
import piko.nucleo.normalizar
import java.time.Instant
import java.time.LocalDate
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

    fun arquivos(nome: String, tipo: String): List<Arquivo>? {
        if (!Environment.isExternalStorageManager()) return null
        val colunas = arrayOf(
            MediaStore.Files.FileColumns._ID, MediaStore.Files.FileColumns.DISPLAY_NAME, MediaStore.Files.FileColumns.RELATIVE_PATH,
            MediaStore.Files.FileColumns.DATE_MODIFIED, MediaStore.Files.FileColumns.SIZE, MediaStore.Files.FileColumns.MIME_TYPE,
        )
        val filtro = "${MediaStore.Files.FileColumns.MIME_TYPE} " + when (tipo) {
            "foto" -> "LIKE 'image/%'"
            "video" -> "LIKE 'video/%'"
            "audio" -> "LIKE 'audio/%'"
            "documento" -> "LIKE 'application/%' OR ${MediaStore.Files.FileColumns.MIME_TYPE} LIKE 'text/%'"
            else -> "IS NOT NULL" // as pastas não têm tipo
        }
        val procurado = normalizar(nome).split(' ')
        val achados = mutableListOf<Arquivo>()
        contexto.contentResolver.query(TODOS, colunas, filtro, null, "${MediaStore.Files.FileColumns.DATE_MODIFIED} DESC")?.use {
            while (it.moveToNext() && achados.size < 40) {
                val dele = it.getString(1) ?: continue
                val limpo = normalizar(dele.replace(Regex("[._-]"), " "))
                if (procurado.any { p -> p !in limpo }) continue
                val pasta = it.getString(2)?.trimEnd('/').orEmpty().ifEmpty { "pasta principal" }
                val onde = ContentUris.withAppendedId(TODOS, it.getLong(0))
                achados += Arquivo(dele, pasta, quando(it.getLong(3)), Formatter.formatShortFileSize(contexto, it.getLong(4)), it.getString(5).orEmpty(), onde)
            }
        }
        return achados
    }

    private fun quando(segundos: Long): String {
        val momento = Instant.ofEpochSecond(segundos).atZone(ZoneId.systemDefault())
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
