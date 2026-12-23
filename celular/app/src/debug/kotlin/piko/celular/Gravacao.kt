package piko.celular

import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** Um microfone que fica mudo até alguém deixar uma gravação neste lugar, e aí a ouve uma vez, no tempo dela. */
class Gravacao(private val arquivo: File) : Fonte {
    override val sessao = 0
    private val comeco = System.nanoTime()
    private var quadros = 0L
    private var som = ShortArray(0)
    private var onde = 0

    override fun ler(quadro: ShortArray): Boolean {
        if (onde >= som.size && arquivo.exists()) {
            val bytes = arquivo.readBytes()
            arquivo.delete()
            som = ShortArray(bytes.size / 2).also { ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().get(it) }
            onde = 0
        }
        quadro.fill(0)
        val vem = minOf(quadro.size, som.size - onde)
        som.copyInto(quadro, 0, onde, onde + vem)
        onde += vem
        val falta = ++quadros * 20 - (System.nanoTime() - comeco) / 1_000_000
        if (falta > 0) Thread.sleep(falta)
        return true
    }

    override fun close() = Unit
}
