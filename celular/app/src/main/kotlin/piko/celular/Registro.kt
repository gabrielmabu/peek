package piko.celular

import android.content.Context
import java.io.File

/** Os últimos pedidos, um texto para cada, num arquivo que só o Piko lê. */
class Registro(contexto: Context) {
    private val arquivo = File(contexto.filesDir, "registro.txt")

    fun ler(): List<String> = synchronized(CADEADO) { if (arquivo.exists()) arquivo.readText().split(SEPARA).filter { it.isNotBlank() } else emptyList() }

    fun guardar(relato: String) = synchronized(CADEADO) { arquivo.writeText((ler() + relato).takeLast(50).joinToString(SEPARA)) }

    fun apagar() = synchronized(CADEADO) { arquivo.delete() }

    private companion object {
        val CADEADO = Any() // o serviço escreve enquanto a tela lê
        const val SEPARA = "\u001E"
    }
}
