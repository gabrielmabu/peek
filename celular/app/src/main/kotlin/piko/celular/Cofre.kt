package piko.celular

import android.content.SharedPreferences
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.GeneralSecurityException
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Guarda as chaves de IA cifradas. Quem cifra é uma chave que mora no chip do celular e não sai dele. */
class Cofre(private val guardado: SharedPreferences) {
    private fun segredo(): SecretKey {
        val chaveiro = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (chaveiro.getKey(NOME, null) as SecretKey?)?.let { return it }
        val gerador = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        val uso = KeyGenParameterSpec.Builder(NOME, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
        gerador.init(uso.build())
        return gerador.generateKey()
    }

    fun guardar(nome: String, valor: String) {
        if (valor.isEmpty()) {
            guardado.edit().remove("cofre_$nome").apply()
            return
        }
        val cifra = Cipher.getInstance(CIFRA).apply { init(Cipher.ENCRYPT_MODE, segredo()) }
        val pacote = cifra.iv + cifra.doFinal(valor.toByteArray())
        guardado.edit().putString("cofre_$nome", Base64.encodeToString(pacote, Base64.NO_WRAP)).apply()
    }

    /** Vazio se nunca foi guardada, ou se o celular trocou a chave que a cifrava. */
    fun ler(nome: String): String {
        val pacote = guardado.getString("cofre_$nome", null)?.let { Base64.decode(it, Base64.NO_WRAP) } ?: return ""
        return try {
            val cifra = Cipher.getInstance(CIFRA)
            cifra.init(Cipher.DECRYPT_MODE, segredo(), GCMParameterSpec(128, pacote, 0, 12))
            String(cifra.doFinal(pacote, 12, pacote.size - 12))
        } catch (_: GeneralSecurityException) {
            ""
        }
    }

    private companion object {
        const val NOME = "piko"
        const val CIFRA = "AES/GCM/NoPadding"
    }
}
