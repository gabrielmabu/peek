package piko.celular

import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.PersistableBundle
import android.widget.Toast
import piko.nucleo.CLAUDE_DO_CELULAR
import piko.nucleo.INSTRUCOES_DA_TAREFA
import piko.nucleo.Linha
import piko.nucleo.Tarefa
import piko.nucleo.chaveDoClaude

/** Liga o Claude do plano da pessoa a este celular: se ele já chegou, o endereço, a chave e os passos. */
class ConectorActivity : Pagina() {
    private lateinit var config: Config
    private lateinit var chave: String
    private val endereco get() = "${config.ponte}/mcp"

    override fun montar() {
        config = Config(this)
        chave = chaveDoClaude(config.segredo())
        lista.addView(texto("Claude com o seu plano", 24f, forte = true))
        lista.addView(
            texto(
                "O Claude pensa, e eu faço aqui no celular. Não precisa de chave de IA nem tem cobrança à parte: usa o limite do seu plano, até o grátis.",
                16f, cor = Painel.CLARO,
            ),
            embaixo(6),
        )
        comoEsta()
        passos()
        if (config.claudeVeio) falando()
        etapa(
            "Quem tem a chave usa o seu celular",
            "Só enquanto eu estiver ligado, com a tela acesa, e sempre com você vendo. Não mande a chave para ninguém. Se ela escapar, troque e ponha a " +
                "nova no conector.\n\nO que o Claude lê na tela passa pela ponte, um serviço na internet que não guarda nada, e vai para a sua conta do Claude.",
            false, "Trocar a chave" to ::trocar,
        )
    }

    private fun comoEsta() {
        val atendimento = PikoServico.vivo?.atendimento
        val linha = atendimento?.linha ?: Linha.DESLIGADA
        val pronto = linha == Linha.LIGADA && config.claudeVeio
        val (titulo, explica) = when {
            atendimento == null -> "Falta me ligar" to "Volte uma tela e ligue o “Ver e tocar na tela”. Sem isso, eu não tenho como atender o Claude."
            linha == Linha.SEM_PONTE -> "Não achei a ponte" to "É por ela que o Claude chega até aqui. Confira a internet do celular. Eu continuo tentando."
            linha != Linha.LIGADA -> "Acordando a ponte…" to "É por ela que o Claude chega até aqui. Quando ninguém usa, ela dorme, e acordar leva até um minuto."
            pronto -> "O Claude já me achou" to "É só pedir na conversa com ele. Deixe o celular desbloqueado: com a tela apagada, eu não atendo."
            else -> "A ponte está pronta" to "Agora falta o Claude. Siga os passos abaixo, uma vez só."
        }
        etapa(titulo, explica, false, pronta = pronto)
    }

    private fun passos() {
        etapa(
            "1. Abra os conectores do Claude",
            "É uma página do site claude.ai, e não do aplicativo. Entre com a conta do seu plano. Num computador é mais fácil, mas dá por aqui também.",
            true, "Abrir a página" to { abrirSite(CONECTORES) }, "Mandar para o computador" to ::mandar,
        )
        etapa(
            "2. Adicione um conector personalizado",
            "O nome é Piko. O endereço é este:\n$endereco",
            true, "Copiar o endereço" to { copiar("Endereço copiado", endereco) },
        )
        etapa(
            "3. Cole a chave",
            "Em “Método de login” (Authentication), escolha “Chave de API” (API key) e cole. Deixe o “Enviar como” do jeito que está. Esta chave é uma senha " +
                "que eu criei aqui para o Claude me achar, e não custa nada.\n\nSe essa opção não aparecer, escolha entrar sem login (No sign-in) e, em " +
                "“Outras opções” (Advanced), adicione um cabeçalho extra (Request headers) de nome x-api-key, com a chave no valor.",
            true, "Copiar a chave" to { copiar("Chave copiada", chave, secreto = true) },
        )
        etapa(
            "4. Deixe sempre permitido",
            "Na página do conector, em “Permissões” (Tool permissions), escolha “Sempre permitir” (Always allow) em todos os grupos. Sem isso, o Claude para " +
                "a cada toque e espera você na outra tela. Antes de enviar, pagar ou apagar, quem pergunta sou eu, aqui.",
            false,
        )
        etapa(
            "5. Peça no Claude",
            "Numa conversa nova, toque no + e veja se o Piko está ligado nela. Depois peça como quiser: “abre o WhatsApp e escreve pro João que eu chego às 8”.",
            true, "Abrir o Claude" to ::abrirClaude,
        )
    }

    /** O pedido falado comigo, sem abrir o Claude. É outra coisa a ligar, e só faz sentido depois do conector. */
    private fun falando() {
        val tarefa = config.tarefa
        lista.addView(texto("Falar comigo, sem abrir o Claude", 20f, forte = true), embaixo(28))
        if (!tarefa.pronta) {
            lista.addView(
                texto("Isto é opcional. Sem a tarefa, quando você fala comigo, eu abro uma conversa nova no Claude e envio o seu pedido.", 16f, cor = Painel.CLARO),
                embaixo(6),
            )
        }
        if (tarefa.pronta) {
            return etapa(
                "Pode falar comigo",
                (if (config.boneco) "Toque no boneco e fale" else "Mostre o boneco e toque nele, ou ligue “Chamar pelo nome”, na primeira tela") +
                    ": eu chamo o Claude, e ele faz por aqui. Ele leva um tempo para começar.",
                false, "Esquecer" to { guardar(Tarefa("", "")) }, pronta = true,
            )
        }
        etapa(
            "1. Crie uma tarefa no Claude",
            "Precisa do plano Pro ou de um maior. Na página, crie uma tarefa (New task) com o nome Piko e cole as instruções que eu copio. No gatilho " +
                "(Trigger), escolha API. Se houver uma linha de repositório (Repository), escolha um seu: ele não é usado. Nos conectores (Connectors, " +
                "dentro de Advanced settings), deixe só o Piko.",
            false, "Copiar as instruções" to { copiar("Instruções copiadas", INSTRUCOES_DA_TAREFA) }, "Abrir as tarefas" to { abrirSite(TAREFAS) },
        )
        fun marca(tem: Boolean) = if (tem) "já tenho" else "falta"
        etapa(
            "2. Traga a ficha e o endereço",
            "Ao criar (Create), ele mostra a ficha (API token) uma vez só: copie, volte aqui e toque em Colar. Depois, abra a tarefa para editar (Edit). O " +
                "endereço (Fire URL) está no gatilho API: copie, volte e cole também.\n\n" +
                "Endereço: ${marca(tarefa.endereco.isNotEmpty())}\nFicha: ${marca(tarefa.ficha.isNotEmpty())}",
            false, "Colar" to ::colar,
        )
    }

    private fun colar() {
        val copiado = getSystemService(ClipboardManager::class.java).primaryClip?.getItemAt(0)?.coerceToText(this)?.toString().orEmpty()
        val antes = config.tarefa
        val nova = antes.com(copiado)
        if (nova.endereco == antes.endereco && nova.ficha == antes.ficha) {
            return Toast.makeText(this, "O que está copiado não é o endereço nem a ficha da tarefa.", Toast.LENGTH_LONG).show()
        }
        guardar(nova)
    }

    private fun guardar(tarefa: Tarefa) {
        config.tarefa = tarefa
        PikoServico.vivo?.atendimento?.mostrarBoneco() // com a tarefa pronta, ele passa a servir para alguma coisa
        refazer()
    }

    /** O aplicativo do Claude pode pegar os endereços do site dele, e lá não há esta página. Por isso abro no navegador. */
    private fun abrirSite(pagina: String) {
        fun site(endereco: String) = Intent(Intent.ACTION_VIEW, Uri.parse(endereco)).addCategory(Intent.CATEGORY_BROWSABLE)
        val navegador = packageManager.resolveActivity(site("https://example.com"), PackageManager.MATCH_DEFAULT_ONLY)?.activityInfo?.packageName
        abrir(site(pagina).apply { if (navegador != null && navegador != "android") setPackage(navegador) })
    }

    private fun abrirClaude() {
        packageManager.getLaunchIntentForPackage(CLAUDE_DO_CELULAR)?.let { return abrir(it) }
        Toast.makeText(this, "Não achei o aplicativo do Claude neste celular.", Toast.LENGTH_LONG).show()
    }

    private fun mandar() {
        val texto = "Conector do Piko\nPágina: $CONECTORES\nNome: Piko\nEndereço: $endereco\nChave: $chave\nA chave é só sua: apague esta mensagem depois de usar."
        abrir(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, texto), "Mandar para o seu computador"))
    }

    private fun copiar(aviso: String, texto: String, secreto: Boolean = false) {
        val copia = ClipData.newPlainText("Piko", texto)
        if (secreto) copia.description.extras = PersistableBundle().apply { putBoolean("android.content.extra.IS_SENSITIVE", true) }
        getSystemService(ClipboardManager::class.java).setPrimaryClip(copia)
        if (Build.VERSION.SDK_INT < 33) Toast.makeText(this, aviso, Toast.LENGTH_SHORT).show() // do Android 13 em diante, ele mesmo avisa
    }

    private fun trocar() {
        AlertDialog.Builder(this).setTitle("Trocar a chave?")
            .setMessage("A antiga para de funcionar agora. Para o Claude voltar a me achar, remova o Piko dos conectores e adicione de novo, com a chave nova.")
            .setPositiveButton("Trocar") { _, _ ->
                config.segredo(novo = true)
                PikoServico.vivo?.atendimento?.trocarSegredo()
                refazer()
            }.setNegativeButton("Cancelar", null).show()
    }

    private companion object {
        const val CONECTORES = "https://claude.ai/customize/connectors"
        const val TAREFAS = "https://claude.ai/code/routines"
    }
}
