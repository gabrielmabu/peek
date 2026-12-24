package piko.nucleo

import org.conscrypt.Conscrypt
import org.junit.jupiter.api.Assumptions.assumeTrue
import java.io.DataInputStream
import java.io.File
import java.net.ServerSocket
import java.security.KeyPair
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.cert.X509Certificate
import java.security.interfaces.RSAPublicKey
import java.util.concurrent.TimeUnit
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket
import javax.net.ssl.X509TrustManager
import kotlin.concurrent.thread
import kotlin.test.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class AdbTeste {
    private val tls = Tls(Conscrypt.newProvider()) { conexao, rotulo, bytes -> Conscrypt.exportKeyingMaterial(conexao, rotulo, null, bytes) }

    /** A “Depuração por Wi-Fi” de um celular que não existe. Faz o papel do Android nas duas portas. */
    private inner class CelularFalso(private val codigo: String) : AutoCloseable {
        private val porta = ServerSocket(0)
        val numero get() = porta.localPort
        val aceitas = mutableListOf<String>() // as chaves de quem acertou o código
        val rodou = mutableListOf<String>()
        var resposta = "Success\n" to 0

        private fun servir(faz: (java.net.Socket) -> Unit) = thread(isDaemon = true) { runCatching { porta.accept().use(faz) } }

        private fun seguro(linha: java.net.Socket): SSLSocket {
            val chaves: KeyPair = KeyPairGenerator.getInstance("RSA").apply { initialize(2048) }.generateKeyPair()
            val guarda = KeyStore.getInstance("PKCS12").apply { load(null); setKeyEntry("eu", chaves.private, CharArray(0), arrayOf(Adb.certificar(chaves))) }
            val cracha = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm()).apply { init(guarda, CharArray(0)) }
            val todos = object : X509TrustManager {
                override fun checkClientTrusted(c: Array<out X509Certificate>?, t: String?) = Unit

                override fun checkServerTrusted(c: Array<out X509Certificate>?, t: String?) = Unit

                override fun getAcceptedIssuers() = emptyArray<X509Certificate>()
            }
            val contexto = SSLContext.getInstance("TLSv1.3", tls.provedor).apply { init(cracha.keyManagers, arrayOf(todos), null) }
            return (contexto.socketFactory.createSocket(linha, "127.0.0.1", linha.port, true) as SSLSocket).apply {
                useClientMode = false
                needClientAuth = true
                startHandshake()
            }
        }

        fun parear() = servir { linha ->
            val segura = seguro(linha)
            val entra = DataInputStream(segura.inputStream)
            val acordo = Spake2(primeiro = false, Adb.SERVIDOR, Adb.CLIENTE, codigo.toByteArray() + tls.tirarChave(segura, "adb-label\u0000", 64))
            val dele = Adb.lerPacote(entra, Adb.RECADO)
            segura.outputStream.write(Adb.pacote(Adb.RECADO, acordo.recado))
            val cofre = Adb.Cifra(acordo.chave(dele))
            val ficha = cofre.abrir(Adb.lerPacote(entra, Adb.FICHA)) // com o código errado, para aqui e desliga, como o Android
            aceitas += ficha.drop(1).takeWhile { it != 0.toByte() }.toByteArray().decodeToString()
            segura.outputStream.write(Adb.pacote(Adb.FICHA, cofre.fechar(ByteArray(Adb.QUEM).also { it[0] = 1 })))
            segura.outputStream.flush()
        }

        fun atender() = servir { linha ->
            val aberta = Adb.Conexao(linha)
            assertEquals(Adb.CNXN, aberta.receber().comando)
            aberta.mandar(Adb.STLS, 0x01000000, 0)
            assertEquals(Adb.STLS, aberta.receber().comando)
            val segura = seguro(linha)
            val chave = segura.session.peerCertificates[0].publicKey as RSAPublicKey
            if (aceitas.none { it == Adb.chavePublica(chave, "Piko").decodeToString().trimEnd('\u0000') }) return@servir
            val conversa = Adb.Conexao(segura)
            conversa.mandar(Adb.CNXN, 0x01000001, 4096, "device::".toByteArray())
            while (true) {
                val pedido = conversa.receber()
                val comando = pedido.dados.decodeToString().trimEnd('\u0000')
                if (!comando.startsWith("shell:")) continue
                rodou += comando.removePrefix("shell:").substringBefore(" 2>&1")
                val okay = "OKAY".toByteArray().reversedArray().fold(0) { n, b -> (n shl 8) or b.toInt() }
                val wrte = "WRTE".toByteArray().reversedArray().fold(0) { n, b -> (n shl 8) or b.toInt() }
                val clse = "CLSE".toByteArray().reversedArray().fold(0) { n, b -> (n shl 8) or b.toInt() }
                conversa.mandar(okay, 9, pedido.de)
                // A resposta chega em pedaços, e o fim pode vir partido.
                for (pedaco in "${resposta.first}piko-fim:${resposta.second}\n".chunked(7)) conversa.mandar(wrte, 9, pedido.de, pedaco.toByteArray())
                conversa.mandar(clse, 9, pedido.de)
            }
        }

        override fun close() = porta.close()
    }

    @Test
    fun `com o mesmo codigo, os dois lados chegam a mesma chave`() {
        fun lado(primeiro: Boolean, codigo: String) = Spake2(primeiro, "eu".toByteArray(), "ele".toByteArray(), codigo.toByteArray())
        fun outro(codigo: String) = Spake2(false, "ele".toByteArray(), "eu".toByteArray(), codigo.toByteArray())
        val (a, b) = lado(true, "123456") to outro("123456")
        assertContentEquals(a.chave(b.recado), b.chave(a.recado))
        assertEquals(64, a.chave(b.recado).size)
        val errado = outro("123457")
        assertFalse(a.chave(errado.recado).contentEquals(errado.chave(a.recado)))
        assertFalse(lado(true, "123456").recado.contentEquals(a.recado), "cada vez é um recado novo")
        assertFailsWith<IllegalArgumentException> { a.chave(ByteArray(32) { 2 }) }
        assertFailsWith<IllegalArgumentException> { a.chave(ByteArray(5)) }
    }

    @Test
    fun `pareia com o codigo certo e roda os comandos`() {
        CelularFalso("402913").use { celular ->
            val adb = Adb(tls)
            celular.parear()
            adb.parear("127.0.0.1", celular.numero, "402913")
            assertTrue(celular.aceitas.single().endsWith(" Piko"))
            celular.atender()
            adb.entrar("127.0.0.1", celular.numero).use { conexao ->
                assertEquals(0 to "Success", conexao.rodar("pm grant a b"))
                celular.resposta = "Exception: java.lang.SecurityException\n" to 255
                assertEquals(255 to "Exception: java.lang.SecurityException", conexao.rodar("appops set a b allow"))
            }
            assertEquals(listOf("pm grant a b", "appops set a b allow"), celular.rodou)
        }
    }

    @Test
    fun `com o codigo errado, diz que e o codigo, e a chave nao entra`() {
        CelularFalso("402913").use { celular ->
            val adb = Adb(tls)
            celular.parear()
            assertFailsWith<CodigoErrado> { adb.parear("127.0.0.1", celular.numero, "402914") }
            assertEquals(emptyList(), celular.aceitas)
            celular.atender()
            assertFailsWith<java.io.IOException> { adb.entrar("127.0.0.1", celular.numero) }
        }
    }

    /** O outro lado aqui é o programa do Google. Se ele me entende, o Android também entende. */
    @Test
    fun `o adb de verdade pareia comigo`() {
        val programa = File(System.getenv("ANDROID_HOME") ?: "", "platform-tools/adb")
        assumeTrue(programa.canExecute(), "sem o adb neste computador")
        CelularFalso("402913").use { celular ->
            celular.parear()
            val feito = ProcessBuilder(programa.path, "-P", "5599", "pair", "127.0.0.1:${celular.numero}", "402913").redirectErrorStream(true).start()
            assertTrue(feito.waitFor(20, TimeUnit.SECONDS))
            val disse = feito.inputStream.readBytes().decodeToString()
            ProcessBuilder(programa.path, "-P", "5599", "kill-server").start().waitFor(10, TimeUnit.SECONDS)
            assertTrue("Successfully paired" in disse, disse)
            assertEquals(1, celular.aceitas.size)
        }
    }
}
