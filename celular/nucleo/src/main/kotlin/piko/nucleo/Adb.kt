package piko.nucleo

import java.io.DataInputStream
import java.io.EOFException
import java.io.IOException
import java.math.BigInteger
import java.net.InetSocketAddress
import java.net.Socket
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.KeyPair
import java.security.KeyPairGenerator
import java.security.Principal
import java.security.PrivateKey
import java.security.Provider
import java.security.SecureRandom
import java.security.Signature
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.security.interfaces.RSAPublicKey
import java.util.Base64
import javax.crypto.AEADBadTagException
import javax.crypto.Cipher
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLEngine
import javax.net.ssl.SSLSocket
import javax.net.ssl.X509ExtendedKeyManager
import javax.net.ssl.X509ExtendedTrustManager

/** O TLS que sabe tirar uma chave da conexão. O do Android sabe, mas não deixa um aplicativo usar; por isso vem de fora. */
class Tls(val provedor: Provider, val tirarChave: (conexao: SSLSocket, rotulo: String, bytes: Int) -> ByteArray)

/** O código digitado não é o que está na tela, ou já venceu. */
class CodigoErrado : IOException("o código não confere")

/**
 * Fala com a “Depuração por Wi-Fi” deste mesmo celular, como o adb do computador falaria: pareia com o código que a pessoa lê na tela e
 * roda os comandos da liberação. A chave nasce aqui, vive só na memória e some no fim.
 */
class Adb(private val tls: Tls, private val nome: String = "Piko") {
    private val chaves: KeyPair = KeyPairGenerator.getInstance("RSA").apply { initialize(2048) }.generateKeyPair()
    private val certificado = certificar(chaves)

    /** Mostra ao Android que a pessoa deixou: os dois lados sabem o mesmo código. Daí em diante, ele aceita a minha chave. */
    fun parear(casa: String, porta: Int, codigo: String) = conectar(casa, porta).use { linha ->
        val segura = comTls(linha, casa, porta)
        val senha = codigo.toByteArray() + tls.tirarChave(segura, "adb-label\u0000", 64)
        val acordo = Spake2(primeiro = true, CLIENTE, SERVIDOR, senha)
        val (sai, entra) = segura.outputStream to DataInputStream(segura.inputStream)
        sai.write(pacote(RECADO, acordo.recado))
        val cofre = Cifra(acordo.chave(lerPacote(entra, RECADO)))
        val eu = ByteArray(QUEM).also { ficha -> chavePublica(chaves.public as RSAPublicKey, nome).copyInto(ficha, 1) } // o primeiro zero diz que é uma chave
        try {
            sai.write(pacote(FICHA, cofre.fechar(eu)))
            cofre.abrir(lerPacote(entra, FICHA))
        } catch (_: AEADBadTagException) {
            throw CodigoErrado()
        } catch (_: EOFException) {
            throw CodigoErrado() // quem não abriu a minha ficha desliga sem dizer nada
        }
        Unit
    }

    /** Entra com a chave já aceita. */
    fun entrar(casa: String, porta: Int): Conexao {
        val linha = conectar(casa, porta)
        try {
            val aberta = Conexao(linha)
            aberta.mandar(CNXN, VERSAO, LIMITE, "host::features=shell_v2,cmd\u0000".toByteArray())
            if (aberta.receber().comando != STLS) throw IOException("a depuração não é a do Wi-Fi")
            aberta.mandar(STLS, VERSAO_TLS, 0)
            val segura = Conexao(comTls(linha, casa, porta))
            if (segura.receber().comando != CNXN) throw IOException("a depuração não me aceitou")
            return segura
        } catch (erro: IOException) {
            linha.close()
            throw erro
        }
    }

    private fun conectar(casa: String, porta: Int) = Socket().apply {
        soTimeout = 15_000
        connect(InetSocketAddress(casa, porta), 5_000)
    }

    private fun comTls(linha: Socket, casa: String, porta: Int): SSLSocket {
        val contexto = SSLContext.getInstance("TLSv1.3", tls.provedor)
        contexto.init(arrayOf(Cracha(certificado, chaves.private)), arrayOf(Qualquer), null)
        return (contexto.socketFactory.createSocket(linha, casa, porta, true) as SSLSocket).apply {
            enabledProtocols = arrayOf("TLSv1.3")
            startHandshake()
        }
    }

    /** Uma conversa de adb aberta. Roda um comando por vez. */
    class Conexao internal constructor(private val linha: Socket) : AutoCloseable {
        private val entra = DataInputStream(linha.getInputStream())
        private var canal = 0

        /** Roda no celular e devolve o que ele respondeu e o número do fim: zero é que deu certo. */
        fun rodar(comando: String): Pair<Int, String> {
            val meu = ++canal
            mandar(OPEN, meu, 0, "shell:$comando 2>&1; echo \"$FIM\$?\"\u0000".toByteArray())
            val saida = StringBuilder()
            while (true) {
                val veio = receber()
                if (veio.para != meu) continue
                when (veio.comando) {
                    WRTE -> {
                        saida.append(veio.dados.decodeToString())
                        mandar(OKAY, meu, veio.de)
                    }
                    CLSE -> break
                }
            }
            val fim = saida.lastIndexOf(FIM)
            if (fim < 0) throw IOException("o celular não respondeu ao comando")
            return (saida.substring(fim + FIM.length).trim().toIntOrNull() ?: -1) to saida.substring(0, fim).trim()
        }

        internal class Mensagem(val comando: Int, val de: Int, val para: Int, val dados: ByteArray)

        internal fun mandar(comando: Int, a: Int, b: Int, dados: ByteArray = ByteArray(0)) {
            val cabeca = ByteBuffer.allocate(24 + dados.size).order(ByteOrder.LITTLE_ENDIAN)
            cabeca.putInt(comando).putInt(a).putInt(b).putInt(dados.size).putInt(dados.sumOf { it.toInt() and 0xff }).putInt(comando.inv()).put(dados)
            linha.getOutputStream().run { write(cabeca.array()); flush() }
        }

        internal fun receber(): Mensagem {
            val cabeca = ByteBuffer.wrap(ByteArray(24).also(entra::readFully)).order(ByteOrder.LITTLE_ENDIAN)
            val (comando, a, b, tamanho) = List(4) { cabeca.getInt() }
            if (tamanho !in 0..LIMITE) throw IOException("a resposta veio estragada")
            return Mensagem(comando, a, b, ByteArray(tamanho).also(entra::readFully))
        }

        override fun close() = linha.close()
    }

    /** A chave do código fecha e abre os pacotes, cada lado com a sua conta. */
    internal class Cifra(comum: ByteArray) {
        private val chave = SecretKeySpec(hkdf(comum, "adb pairing_auth aes-128-gcm key").copyOf(16), "AES")
        private var saem = 0L
        private var entram = 0L

        fun fechar(texto: ByteArray) = passar(Cipher.ENCRYPT_MODE, saem++, texto)

        fun abrir(texto: ByteArray) = passar(Cipher.DECRYPT_MODE, entram++, texto)

        private fun passar(modo: Int, vez: Long, texto: ByteArray): ByteArray {
            val conta = ByteBuffer.allocate(12).order(ByteOrder.LITTLE_ENDIAN).putLong(vez).array()
            return Cipher.getInstance("AES/GCM/NoPadding").apply { init(modo, chave, GCMParameterSpec(128, conta)) }.doFinal(texto)
        }

        private fun hkdf(segredo: ByteArray, para: String): ByteArray {
            fun hmac(chave: ByteArray, dados: ByteArray) = Mac.getInstance("HmacSHA256").run { init(SecretKeySpec(chave, "HmacSHA256")); doFinal(dados) }
            return hmac(hmac(ByteArray(32), segredo), para.toByteArray() + 1)
        }
    }

    private class Cracha(private val certificado: X509Certificate, private val chave: PrivateKey) : X509ExtendedKeyManager() {
        override fun getClientAliases(tipo: String?, quem: Array<out Principal>?) = arrayOf("piko")

        override fun chooseClientAlias(tipos: Array<out String>?, quem: Array<out Principal>?, linha: Socket?) = "piko"

        override fun chooseEngineClientAlias(tipos: Array<out String>?, quem: Array<out Principal>?, motor: SSLEngine?) = "piko"

        override fun getServerAliases(tipo: String?, quem: Array<out Principal>?) = arrayOf("piko")

        override fun chooseServerAlias(tipo: String?, quem: Array<out Principal>?, linha: Socket?) = "piko"

        override fun chooseEngineServerAlias(tipo: String?, quem: Array<out Principal>?, motor: SSLEngine?) = "piko"

        override fun getCertificateChain(nome: String?) = arrayOf(certificado)

        override fun getPrivateKey(nome: String?) = chave
    }

    /** O Android se apresenta com um certificado que ele mesmo inventou. Quem prova que é ele é o código do pareamento, e a conversa não sai do celular. */
    private object Qualquer : X509ExtendedTrustManager() {
        override fun checkClientTrusted(c: Array<out X509Certificate>?, t: String?) = Unit

        override fun checkClientTrusted(c: Array<out X509Certificate>?, t: String?, l: Socket?) = Unit

        override fun checkClientTrusted(c: Array<out X509Certificate>?, t: String?, m: SSLEngine?) = Unit

        override fun checkServerTrusted(c: Array<out X509Certificate>?, t: String?) = Unit

        override fun checkServerTrusted(c: Array<out X509Certificate>?, t: String?, l: Socket?) = Unit

        override fun checkServerTrusted(c: Array<out X509Certificate>?, t: String?, m: SSLEngine?) = Unit

        override fun getAcceptedIssuers() = emptyArray<X509Certificate>()
    }

    internal companion object {
        const val RECADO = 0
        const val FICHA = 1
        const val QUEM = 8192 // a ficha tem sempre este tamanho
        val CLIENTE = "adb pair client\u0000".toByteArray()
        val SERVIDOR = "adb pair server\u0000".toByteArray()
        private const val VERSAO = 0x01000001
        private const val VERSAO_TLS = 0x01000000
        private const val LIMITE = 1024 * 1024
        private const val FIM = "piko-fim:"
        val CNXN = comando("CNXN")
        val STLS = comando("STLS")
        private val OPEN = comando("OPEN")
        private val OKAY = comando("OKAY")
        private val WRTE = comando("WRTE")
        private val CLSE = comando("CLSE")

        private fun comando(nome: String) = ByteBuffer.wrap(nome.toByteArray()).order(ByteOrder.LITTLE_ENDIAN).getInt()

        fun pacote(tipo: Int, dados: ByteArray): ByteArray = ByteBuffer.allocate(6 + dados.size).put(1).put(tipo.toByte()).putInt(dados.size).put(dados).array()

        fun lerPacote(entra: DataInputStream, tipo: Int): ByteArray {
            val (versao, veio, tamanho) = Triple(entra.readUnsignedByte(), entra.readUnsignedByte(), entra.readInt())
            if (versao != 1 || veio != tipo || tamanho !in 1..2 * QUEM) throw IOException("o pareamento respondeu outra coisa")
            return ByteArray(tamanho).also(entra::readFully)
        }

        /** A chave pública no formato que o adb guarda: contas já feitas para a verificação, de trás para a frente. */
        fun chavePublica(chave: RSAPublicKey, nome: String): ByteArray {
            val palavra = BigInteger.ONE.shiftLeft(32)
            fun ByteBuffer.numero(n: BigInteger) = apply { repeat(256) { put(n.shiftRight(8 * it).toByte()) } }
            val dentro = ByteBuffer.allocate(524).order(ByteOrder.LITTLE_ENDIAN).putInt(64).putInt(palavra.subtract(chave.modulus.modInverse(palavra)).toInt())
                .numero(chave.modulus).numero(BigInteger.ONE.shiftLeft(4096).mod(chave.modulus)).putInt(chave.publicExponent.toInt()).array()
            return "${Base64.getEncoder().encodeToString(dentro)} $nome\u0000".toByteArray()
        }

        /** Um certificado que eu mesmo assino, só para o TLS carregar a minha chave. */
        fun certificar(chaves: KeyPair): X509Certificate {
            fun der(tipo: Int, vararg partes: ByteArray): ByteArray {
                val dentro = partes.fold(ByteArray(0)) { junto, parte -> junto + parte }
                val n = dentro.size
                val tamanho = if (n < 128) byteArrayOf(n.toByte()) else if (n < 256) byteArrayOf(0x81.toByte(), n.toByte()) else byteArrayOf(0x82.toByte(), (n shr 8).toByte(), n.toByte())
                return byteArrayOf(tipo.toByte()) + tamanho + dentro
            }
            fun oid(vararg n: Int) = der(0x06, n.map(Int::toByte).toByteArray())
            val sha256ComRsa = der(0x30, oid(0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x01, 0x0b), der(0x05))
            val eu = der(0x30, der(0x31, der(0x30, oid(0x55, 0x04, 0x03), der(0x0c, "Piko".toByteArray()))))
            val validade = der(0x30, der(0x18, "20200101000000Z".toByteArray()), der(0x18, "20991231235959Z".toByteArray()))
            val serie = der(0x02, BigInteger(64, SecureRandom()).setBit(0).toByteArray())
            val corpo = der(0x30, der(0xa0, der(0x02, byteArrayOf(2))), serie, sha256ComRsa, eu, validade, eu, chaves.public.encoded)
            val assinado = Signature.getInstance("SHA256withRSA").run { initSign(chaves.private); update(corpo); sign() }
            val inteiro = der(0x30, corpo, sha256ComRsa, der(0x03, byteArrayOf(0), assinado))
            return CertificateFactory.getInstance("X.509").generateCertificate(inteiro.inputStream()) as X509Certificate
        }
    }
}
