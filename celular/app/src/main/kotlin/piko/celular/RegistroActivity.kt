package piko.celular

import android.app.AlertDialog
import android.content.Intent
import android.widget.LinearLayout

/** O que aconteceu em cada pedido, do mais novo para o mais velho. */
class RegistroActivity : Pagina() {
    private lateinit var registro: Registro

    override fun montar() {
        registro = Registro(this)
        val relatos = registro.ler().reversed()
        lista.addView(texto("Registro", 24f, forte = true))
        lista.addView(
            texto(
                "Cada pedido, com os passos, o tempo e o gasto. Fica só neste celular. Quando algo dá errado, ele guarda também o que estava na tela, " +
                    "e isso pode ter nomes e mensagens: olhe antes de mandar para alguém.",
                16f, cor = Painel.CLARO,
            ),
            embaixo(6),
        )
        if (relatos.isEmpty()) {
            quadro { addView(texto("Ainda não há nada aqui. Peça alguma coisa ao Piko.", 17f)) }
            return
        }
        val botoes = LinearLayout(this)
        botoes.addView(pilula("Mandar tudo", forte = true).apply { setOnClickListener { mandar(relatos.reversed().joinToString("\n\n")) } }, LinearLayout.LayoutParams(0, -2, 1f))
        botoes.addView(pilula("Apagar tudo", forte = false).apply { setOnClickListener { apagar() } }, LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(10) })
        lista.addView(botoes, embaixo(16))
        relatos.forEach { relato ->
            quadro {
                addView(texto(relato, 15f).apply { setTextIsSelectable(true) })
                addView(pilula("Mandar este", forte = false).apply { setOnClickListener { mandar(relato) } }, embaixo(12))
            }
        }
    }

    private fun mandar(texto: String) {
        val envio = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, texto).putExtra(Intent.EXTRA_SUBJECT, "Registro do Piko")
        volta = true
        startActivity(Intent.createChooser(envio, "Mandar o registro"))
    }

    private fun apagar() {
        AlertDialog.Builder(this).setTitle("Apagar o registro?").setMessage("Os pedidos anotados somem. O resto do Piko continua igual.")
            .setPositiveButton("Apagar") { _, _ -> registro.apagar(); refazer() }.setNegativeButton("Cancelar", null).show()
    }
}
