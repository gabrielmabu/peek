package piko.celular

import android.Manifest
import android.app.AlertDialog
import android.app.NotificationManager
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import piko.nucleo.Falta
import piko.nucleo.LINHA_DO_CABO
import piko.nucleo.liberacao
import piko.nucleo.oQueFalta

/** Deixa o celular pronto, um passo por vez. A tela percebe sozinha o que já está feito e pula o que não vale neste celular. */
class PrepararActivity : Pagina() {
    private val config by lazy { Config(this) }

    override fun montar() {
        lista.addView(texto("Preparar o celular", 24f, forte = true))
        val opcoes = Settings.Global.DEVELOPMENT_SETTINGS_ENABLED
        when (oQueFalta(Volta.sozinha(this), PikoServico.vivo != null, ajuste(opcoes), ajuste(Settings.Global.ADB_ENABLED), PareadorServico.xiaomi(), config.semLiberacao)) {
            Falta.OPCOES -> abrirOpcoes()
            Falta.DEPURACAO -> depuracaoDaXiaomi()
            Falta.PAREAR -> parear()
            Falta.LIGAR -> ligar()
            Falta.NADA -> pronto()
        }
    }

    private fun explicar(texto: String) = lista.addView(texto(texto, 16f, cor = Painel.CLARO), embaixo(6))

    private fun abrirOpcoes() {
        explicar("Passo 1 de 2: a liberação. É uma vez só, sem cabo e sem computador.")
        val onde = if (PareadorServico.xiaomi()) "“Versão do MIUI” ou “Versão do SO”" else "“Número da versão”. Em alguns celulares, ele fica dentro de “Informações do software”"
        etapa(
            "Mostrar as opções do desenvolvedor",
            "Na tela que vai abrir, toque sete vezes em $onde. Ele pode pedir a senha do celular. Depois volte aqui.",
            true, "Abrir “Sobre o telefone”" to { abrir(Intent(Settings.ACTION_DEVICE_INFO_SETTINGS)) },
        )
        outrosCaminhos()
    }

    private fun depuracaoDaXiaomi() {
        explicar("Passo 1 de 2: a liberação. Nos celulares Xiaomi, Redmi e Poco há um ajuste a mais.")
        etapa(
            "Ligar as duas depurações USB",
            "Na tela que vai abrir, ligue “Depuração USB” e “Depuração USB (Configurações de segurança)”. A segunda pode pedir a conta da Xiaomi e o chip. " +
                "Nada disso precisa de cabo. Depois volte aqui.",
            true, "Abrir" to { abrirDesenvolvedor("enable_adb") },
        )
        outrosCaminhos()
    }

    private fun parear() {
        explicar("Passo 1 de 2: a liberação. É uma vez só, sem cabo e sem computador. O celular precisa estar no Wi-Fi.")
        if (PareadorServico.ultimoErro.isNotEmpty()) etapa("Ainda não deu", PareadorServico.ultimoErro, false)
        etapa(
            "Depuração por Wi-Fi",
            "1. Na tela que vai abrir, toque em “Depuração por Wi-Fi” (ou “sem fio”) e ligue.\n\n2. Nela, toque em “Parear dispositivo com código de pareamento” (não é o do código QR). Vai aparecer um " +
                "código.\n\n3. Sem sair dali, puxe as notificações para baixo e digite o código na do Piko. Se o campo não aparecer, toque na setinha do aviso.",
            true, "Abrir" to ::comecar,
        )
        if (PareadorServico.xiaomi()) {
            etapa(
                "O campo não aparece na notificação?",
                "Em Configurações, “Notificações e Central de controle”, mude o estilo das notificações para “Android”. Depois dá para voltar ao que era.",
                false,
            )
        }
        val lista = liberacao(packageName, PareadorServico.xiaomi(), Build.VERSION.SDK_INT).joinToString("\n") { "• ${it.explica}" }
        etapa(
            "O que isso libera",
            "$lista\n\nNo fim, eu mesmo desligo a “Depuração por Wi-Fi”. A liberação deixa mudar ajustes do Android, e eu só a uso para isso. " +
                "Ela acaba se você me desinstalar. O microfone fica de fora: esse, só você permite.",
            false,
        )
        outrosCaminhos()
    }

    private fun comecar() {
        if (Build.VERSION.SDK_INT >= 33 && !tem(Manifest.permission.POST_NOTIFICATIONS)) return pedir(Manifest.permission.POST_NOTIFICATIONS)
        if (!getSystemService(NotificationManager::class.java).areNotificationsEnabled()) {
            return abrir(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
        }
        PareadorServico.comecar(this)
        abrirDesenvolvedor("toggle_adb_wireless")
    }

    override fun permitiram(permissao: String) = comecar()

    /** As opções do desenvolvedor, já com o ajuste à vista nos celulares que sabem fazer isso. */
    private fun abrirDesenvolvedor(ajuste: String) {
        val realce = Bundle().apply { putString(":settings:fragment_args_key", ajuste) }
        abrir(
            Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS).putExtra(":settings:fragment_args_key", ajuste).putExtra(":settings:show_fragment_args", realce),
        )
    }

    private fun outrosCaminhos() = etapa(
        "Outro jeito",
        "Com um computador com Windows e um cabo, dá no mesmo. Sem nenhum dos dois eu também funciono, mas você me liga na mão depois do banco.",
        false, "Prefiro pelo cabo" to ::explicarCabo,
        "Pular esta parte" to {
            config.semLiberacao = true
            refazer()
        },
    )

    private fun ligar() {
        explicar("Passo 2 de 2.")
        val liberada = Volta.liberada(this)
        etapa("Ver e tocar na tela", getString(R.string.servico), true, (if (liberada) "Concordo, ligar" else "Concordo, abrir") to { if (liberada) Volta.ligar(this) else abrirAcessibilidade() })
        if (liberada) return
        explicar("Na próxima tela, toque em Piko (pode estar em “Apps baixados” ou “Apps instalados”) e ligue a chave.")
        ajudaDaAcessibilidade()
        etapa("Voltar um passo", "Com a liberação, este passo vira um toque só, aqui mesmo.", false, "Fazer a liberação" to { config.semLiberacao = false; refazer() })
    }

    private fun pronto() {
        val voltaSozinho = Volta.sozinha(this)
        etapa(
            "Celular pronto",
            if (voltaSozinho) "Eu me desligo quando o banco abre e volto sozinho quando você sai dele." else "Depois do banco, você me liga de novo.",
            false, "Continuar" to ::finish, pronta = true,
        )
        if (voltaSozinho && (ajuste(Settings.Global.ADB_ENABLED) || ajuste("adb_wifi_enabled"))) {
            etapa("Desligue a depuração", "Ela já não serve para nada, e há banco que não abre com ela ligada.", true, "Desligar" to { Volta.desligarDepuracao(this); refazer() })
        }
        if (!voltaSozinho) etapa("Quer que eu volte sozinho?", "É a liberação, sem cabo e uma vez só.", false, "Fazer a liberação" to { config.semLiberacao = false; refazer() })
    }

    private fun explicarCabo() {
        val passo = if (PareadorServico.xiaomi()) "“Depuração USB” e também “Depuração USB (Configurações de segurança)”" else "“Depuração USB”"
        AlertDialog.Builder(this).setTitle("Liberar pelo cabo").setMessage(
            "1. Nas “Opções do desenvolvedor”, ligue $passo.\n\n2. Ligue o cabo no computador e abra nele o arquivo voltar-sozinho.cmd, com dois cliques. Colar o que " +
                "está dentro dele não funciona: para colar, use a linha que eu mando no botão abaixo, no Prompt de Comando.\n\n3. Aceite a pergunta que " +
                "aparecer aqui no celular.\n\n4. Quando ele disser que deu certo, volte aqui.",
        ).setPositiveButton("Abrir as opções") { _, _ -> abrirDesenvolvedor("enable_adb") }.setNeutralButton("Mandar a linha") { _, _ ->
            abrir(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, LINHA_DO_CABO), "Mandar para o computador"))
        }.setNegativeButton("Fechar", null).show()
    }
}
