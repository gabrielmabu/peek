package piko.nucleo

import java.math.BigInteger
import java.security.MessageDigest
import java.security.SecureRandom

/**
 * Dois lados que sabem o mesmo código curto chegam à mesma chave comprida, e quem escuta no meio não aprende nada. É o SPAKE2 na
 * curva Ed25519, do jeito do BoringSSL, que é o que o Android usa para parear a depuração por Wi-Fi.
 */
class Spake2(private val primeiro: Boolean, private val eu: ByteArray, private val ele: ByteArray, private val codigo: ByteArray, sorte: SecureRandom = SecureRandom()) {
    private val segredo = numero(ByteArray(64).also(sorte::nextBytes)).mod(ORDEM).shiftLeft(3)
    private val doCodigo = numero(sha512(codigo)).mod(ORDEM).let { k ->
        // Soma a ordem até sobrar um múltiplo de oito, porque M e N não são do grupo principal.
        generateSequence(k) { it + ORDEM }.first { it.toInt() and 7 == 0 }
    }

    /** O que mandar para o outro lado. */
    val recado: ByteArray = (BASE * segredo + (if (primeiro) M else N) * doCodigo).bytes()

    /** A chave dos dois, com 64 bytes, a partir do recado dele. Se os códigos são diferentes, as chaves também são. */
    fun chave(dele: ByteArray): ByteArray {
        val ponto = Ponto.ler(dele) ?: throw IllegalArgumentException("o recado não é um ponto da curva")
        val comum = (ponto + (-((if (primeiro) N else M) * doCodigo))) * segredo
        val partes = if (primeiro) listOf(eu, ele, recado, dele) else listOf(ele, eu, dele, recado)
        val conta = MessageDigest.getInstance("SHA-512")
        for (parte in partes + listOf(comum.bytes(), sha512(codigo))) {
            conta.update(ByteArray(8) { (parte.size.toLong() ushr (8 * it)).toByte() })
            conta.update(parte)
        }
        return conta.digest()
    }

    /** Um ponto em coordenadas estendidas: x = X/Z, y = Y/Z, e T = XY/Z. */
    private class Ponto(val x: BigInteger, val y: BigInteger, val z: BigInteger, val t: BigInteger) {
        operator fun plus(o: Ponto): Ponto {
            val a = ((y - x) * (o.y - o.x)).mod(P)
            val b = ((y + x) * (o.y + o.x)).mod(P)
            val c = (t * DOIS * D * o.t).mod(P)
            val d = (z * DOIS * o.z).mod(P)
            val (e, f, g, h) = listOf(b - a, d - c, d + c, b + a)
            return Ponto((e * f).mod(P), (g * h).mod(P), (f * g).mod(P), (e * h).mod(P))
        }

        operator fun unaryMinus() = Ponto(-x, y, z, -t)

        operator fun times(n: BigInteger): Ponto {
            var soma = NADA
            for (bit in n.bitLength() - 1 downTo 0) {
                soma += soma
                if (n.testBit(bit)) soma += this
            }
            return soma
        }

        fun bytes(): ByteArray {
            val inverso = z.modInverse(P)
            val (a, b) = (x * inverso).mod(P) to (y * inverso).mod(P)
            return ByteArray(32) { b.shiftRight(8 * it).toByte() }.also { if (a.testBit(0)) it[31] = (it[31].toInt() or 0x80).toByte() }
        }

        companion object {
            fun ler(bytes: ByteArray): Ponto? {
                if (bytes.size != 32) return null
                val y = numero(bytes).clearBit(255)
                if (y >= P) return null
                val quadrado = ((y * y - UM) * (D * y * y + UM).modInverse(P)).mod(P)
                val raiz = quadrado.modPow((P + BigInteger.valueOf(3)).shiftRight(3), P)
                val x = listOf(raiz, (raiz * RAIZ_DE_MENOS_UM).mod(P)).firstOrNull { (it * it).mod(P) == quadrado } ?: return null
                val certo = if (x.testBit(0) == (bytes[31] < 0)) x else (-x).mod(P)
                return Ponto(certo, y, UM, (certo * y).mod(P))
            }
        }
    }

    private companion object {
        val UM: BigInteger = BigInteger.ONE
        val DOIS: BigInteger = BigInteger.valueOf(2) // o BigInteger.TWO só existe do Android 13 em diante
        val P: BigInteger = UM.shiftLeft(255) - BigInteger.valueOf(19)
        val ORDEM: BigInteger = UM.shiftLeft(252) + BigInteger("27742317777372353535851937790883648493")
        val D: BigInteger = (BigInteger.valueOf(-121665) * BigInteger.valueOf(121666).modInverse(P)).mod(P)
        val RAIZ_DE_MENOS_UM: BigInteger = DOIS.modPow((P - UM).shiftRight(2), P)
        val NADA = Ponto(BigInteger.ZERO, UM, UM, BigInteger.ZERO)
        val BASE = Ponto.ler(ByteArray(32) { if (it == 0) 0x58 else 0x66 })!!

        // Os dois pontos saem de um texto conhecido, para ninguém ter escondido nada neles.
        val M = Ponto.ler(sha256("edwards25519 point generation seed (M)"))!!
        val N = Ponto.ler(sha256("edwards25519 point generation seed (N)"))!!

        fun numero(bytes: ByteArray) = BigInteger(1, bytes.reversedArray())

        fun sha256(texto: String): ByteArray = MessageDigest.getInstance("SHA-256").digest(texto.toByteArray())

        fun sha512(bytes: ByteArray): ByteArray = MessageDigest.getInstance("SHA-512").digest(bytes)
    }
}
