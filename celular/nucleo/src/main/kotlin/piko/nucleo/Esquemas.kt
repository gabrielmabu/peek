package piko.nucleo

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject

/** Uma ferramenta que a IA pode usar. Nenhuma aprova, desliga ou contorna o cartão. */
class Ferramenta(val nome: String, val descricao: String, val campos: Map<String, JsonObject>) {
    fun esquema(fechado: Boolean): JsonObject = buildJsonObject {
        put("type", "object")
        put("properties", JsonObject(campos))
        putJsonArray("required") { campos.keys.forEach { add(it) } }
        if (fechado) put("additionalProperties", false)
    }

    /** Devolve o que está errado no pedido da IA, ou null. */
    fun problema(dados: JsonObject): String? {
        for ((campo, tipo) in campos) {
            val valor = dados[campo] ?: return "faltou $campo"
            val certo = when ((tipo["type"] as JsonPrimitive).content) {
                "string" -> valor is JsonPrimitive && valor.isString &&
                    (tipo["enum"] as? JsonArray)?.contains(valor) != false
                "number" -> valor is JsonPrimitive && valor.doubleOrNull != null
                "boolean" -> valor is JsonPrimitive && valor.booleanOrNull != null
                else -> valor is JsonArray && valor.all { it is JsonPrimitive }
            }
            if (!certo) return "$campo veio num formato que não serve"
        }
        return null
    }
}

private fun texto(descricao: String) = buildJsonObject { put("type", "string"); put("description", descricao) }

private fun numero(descricao: String) = buildJsonObject { put("type", "number"); put("description", descricao) }

private fun simNao(descricao: String) = buildJsonObject { put("type", "boolean"); put("description", descricao) }

private fun escolha(vararg opcoes: String) = buildJsonObject {
    put("type", "string")
    putJsonArray("enum") { opcoes.forEach { add(it) } }
}

private fun lista(descricao: String) = buildJsonObject {
    put("type", "array")
    putJsonObject("items") { put("type", "string") }
    put("description", descricao)
}

private fun f(nome: String, descricao: String, vararg campos: Pair<String, JsonObject>) =
    nome to Ferramenta(nome, descricao, linkedMapOf(*campos))

private val ALVO = texto("id que aparece na tela, como t12, ou o texto exato que está escrito")
private val PARA = texto("código de procurar_contato, como c1, ou o número com DDD que a pessoa disse")

val FERRAMENTAS: Map<String, Ferramenta> = linkedMapOf(
    f("ver_tela", "Lê a tela de agora. As outras ações já devolvem a tela depois delas."),
    f(
        "tocar",
        "Toca num botão, item de lista, chave ou texto. Com segurar=true, mantém o dedo, para selecionar ou abrir opções.",
        "alvo" to ALVO,
        "segurar" to simNao("quase sempre false"),
    ),
    f(
        "escrever",
        "Põe um valor num campo, no lugar do que havia. Numa lista suspensa, abre e escolhe a opção com esse texto. Numa data, " +
            "escreva como 2026-12-31, e o dia é marcado no calendário. Para o telefone de um contato, escreva o código entre " +
            "chaves: {c1}. enter=true aperta o Enter do teclado no fim: serve para pesquisar, e em conversa isso envia, com autorização.",
        "alvo" to ALVO,
        "texto" to texto("o texto"),
        "enter" to simNao("apertar Enter no fim"),
    ),
    f(
        "rolar",
        "Rola a lista para ver mais. Com um alvo que não é lista, arrasta esse item para o lado, como em “deslize para confirmar”.",
        "direcao" to escolha("baixo", "cima", "esquerda", "direita"),
        "alvo" to texto("vazio para a lista principal, ou um id"),
    ),
    f(
        "ler_lista",
        "Lê uma lista longa de uma vez, rolando até o fim: conversa antiga, extrato, resultados. Para tocar em algo dela, veja a tela depois.",
        "direcao" to escolha("baixo", "cima"),
        "ate" to texto("parar quando aparecer este texto, ou vazio para ler tudo"),
    ),
    f("tecla", "Aperta uma tecla do sistema.", "qual" to escolha("voltar", "inicio", "recentes", "notificacoes", "atalhos")),
    f("abrir_app", "Abre um aplicativo pelo nome.", "nome" to texto("nome, como Nubank ou Galeria")),
    f("abrir_site", "Abre um endereço no navegador do celular.", "endereco" to texto("endereço completo, com https://")),
    f(
        "procurar_contato",
        "Procura na agenda de contatos. Devolve um código para cada um; o número não sai do celular.",
        "nome" to texto("nome ou parte dele"),
    ),
    f(
        "whatsapp",
        "Abre a conversa no WhatsApp com a mensagem já escrita. Não envia: para enviar, toque em Enviar.",
        "contato" to PARA,
        "mensagem" to texto("a mensagem, ou vazio"),
    ),
    f("ligar", "Abre o telefone com o número pronto. Para chamar, toque no botão de ligar.", "contato" to PARA),
    f(
        "email",
        "Abre um e-mail novo já escrito. Não envia.",
        "para" to texto("endereços separados por vírgula, ou vazio"),
        "assunto" to texto("assunto"),
        "corpo" to texto("mensagem"),
    ),
    f(
        "compromisso",
        "Abre um compromisso já preenchido na agenda. Não salva.",
        "titulo" to texto("título"),
        "inicio" to texto("AAAA-MM-DDTHH:MM"),
        "fim" to texto("AAAA-MM-DDTHH:MM"),
        "local" to texto("local ou vazio"),
    ),
    f(
        "alarme",
        "Cria um despertador para uma hora, ou uma contagem de alguns minutos. Serve para “me lembra daqui a…”.",
        "hora" to texto("HH:MM, ou vazio para contar minutos"),
        "minutos" to numero("quantos minutos contar, ou 0 se deu a hora"),
        "nome" to texto("do que é o aviso"),
    ),
    f(
        "tirar_foto",
        "Abre a câmera do celular e tira a foto. Ela fica na galeria.",
        "camera" to escolha("tras", "frente"),
        "segundos" to numero("tempo para a pessoa se arrumar, de 0 a 10. Use 3 se ela não disser"),
    ),
    f(
        "procurar_arquivos",
        "Procura fotos, vídeos, áudios e documentos guardados no celular, dos mais novos para os mais velhos.",
        "nome" to texto("parte do nome, ou vazio para os mais novos"),
        "tipo" to escolha("qualquer", "foto", "video", "audio", "documento"),
    ),
    f("abrir_arquivo", "Abre um arquivo achado em procurar_arquivos.", "arquivo" to texto("código, como a1")),
    f(
        "escolher_fotos",
        "Marca fotos na janela que um aplicativo abriu para escolher fotos, e confirma. Antes, toque no botão de adicionar foto dele.",
        "quantas" to numero("quantas das últimas fotos que a pessoa tirou, ou 0 se você disser quais"),
        "quais" to lista("códigos de procurar_arquivos, como a1, ou vazia para as últimas"),
    ),
    f(
        "compartilhar_arquivos",
        "Abre o envio de arquivos por outro aplicativo. Não envia.",
        "arquivos" to lista("códigos, como a1"),
        "contato" to texto("código do contato para ir direto à conversa do WhatsApp, ou vazio"),
        "app" to texto("nome do aplicativo, ou vazio para a pessoa escolher"),
    ),
    f(
        "apagar_arquivos",
        "Manda arquivos para a lixeira do celular, de onde dá para recuperar por um tempo. A pessoa autoriza com o dedo.",
        "arquivos" to lista("códigos, como a1"),
    ),
    f(
        "ajustar",
        "Mexe direto na lanterna, no volume e na música. Para Wi-Fi, Bluetooth e o resto, use tecla atalhos.",
        "o_que" to escolha(
            "ligar_lanterna", "desligar_lanterna", "aumentar_volume", "abaixar_volume", "tirar_o_som", "tocar_ou_pausar",
            "proxima_musica", "musica_anterior",
        ),
    ),
    f(
        "olhar",
        "Vê a tela como imagem. Use quando o texto não basta: foto, mapa, jogo, ou aplicativo que não mostra os botões. " +
            "Não funciona em banco nem em tela de senha.",
    ),
    f(
        "tocar_em",
        "Toca num ponto da última imagem de olhar. Só quando não há item para tocar pelo nome.",
        "x" to numero("x na imagem"),
        "y" to numero("y na imagem"),
        "descricao" to texto("o que há nesse ponto, como botão Enviar"),
    ),
    f("esperar", "Espera a tela carregar e mostra como ficou.", "segundos" to numero("de 1 a 15")),
    f(
        "esperar_pessoa",
        "Pede para a pessoa fazer uma parte com a mão dela e espera: senha, digital, rosto, código, captcha, login ou uma " +
            "tela que você não consegue ler.",
        "recado" to texto("o que ela precisa fazer, em uma frase curta"),
    ),
    f(
        "lembrar",
        "Guarda uma preferência ou apelido que a pessoa pediu para lembrar, como o banco que ela usa. Nunca guarde senha " +
            "nem número de documento ou cartão.",
        "nota" to texto("uma frase"),
    ),
    f(
        "agendar",
        "Deixa marcado para depois: uma mensagem de WhatsApp já escrita, algo que a pessoa ensinou, ou um aviso. Abre um cartão agora, e na " +
            "hora a mensagem vai sozinha. Pagar e apagar não se agendam: agende um aviso.",
        "quando" to texto("AAAA-MM-DDTHH:MM"),
        "contato" to texto("na mensagem, o código de procurar_contato ou o número com DDD; senão, vazio"),
        "mensagem" to texto("o texto pronto, ou vazio"),
        "rotina" to texto("o nome de algo em rotinas, ou vazio"),
        "aviso" to texto("o que lembrar a pessoa, ou vazio"),
    ),
    f("agendados", "Mostra o que está agendado e o que começa sozinho, e cancela um se a pessoa pedir.", "cancelar" to texto("o número do que cancelar, ou vazio para só ver")),
    f(
        "quando_acontecer",
        "Deixa uma rotina que a pessoa ensinou, ou um aviso, começar sozinho quando chega uma notificação ou quando ela chega a um lugar ou sai " +
            "dele. O lugar é onde ela está agora. Abre um cartão.",
        "evento" to escolha("notificacao", "chegar", "sair"),
        "app" to texto("de qual aplicativo é a notificação, ou vazio"),
        "de" to texto("o que o título dela precisa ter, como o nome de quem escreve, ou vazio para qualquer uma"),
        "lugar" to texto("o nome que ela dá ao lugar, como casa, ou vazio"),
        "rotina" to texto("o nome de algo em rotinas, ou vazio"),
        "aviso" to texto("o que lembrar a pessoa, ou vazio"),
    ),
    f("ver_notificacoes", "Lê as notificações que estão no celular, sem abrir nada. Banco e código de acesso ficam de fora."),
    f(
        "responder_notificacao",
        "Responde uma mensagem pela própria notificação, sem abrir o aplicativo. Abre o mesmo cartão de um envio.",
        "notificacao" to texto("o código que ver_notificacoes deu, como n1"),
        "mensagem" to texto("o texto pronto"),
    ),
    f(
        "ensinar_rotina",
        "A pessoa quer ensinar algo passo a passo, para pedir de novo depois. Ela vai falando, você vai fazendo, e o celular anota. " +
            "Chame antes de fazer o primeiro passo.",
        "nome" to texto("um nome curto, com as palavras dela, como mandar o bom dia"),
    ),
    f("ver_rotina", "Lê os passos de algo que a pessoa ensinou, para repetir aqui no celular, sites também. Chame primeiro quando ela pedir uma tarefa " +
            "do dia a dia, como criar ou aprovar uma solicitação. Se não houver uma com esse nome, vêm os nomes das que há.", "nome" to texto("o nome da rotina")),
    f(
        "ver_atendente",
        "Mostra como está o atendente, que responde sozinho às mensagens que chegam no WhatsApp e no Instagram, e as rotinas que ele pode começar. Chame " +
            "antes de preparar_atendente, para não perder o que ela já deixou.",
    ),
    f(
        "preparar_atendente",
        "Use quando a pessoa disser a quem, sobre o quê ou como o celular dela deve responder às mensagens que chegam. Organize o que ela falou, pergunte " +
            "o que faltar e mande tudo de uma vez: isto troca o que havia. Abre um cartão com o resumo, e só vale com o toque dela.",
        "texto" to texto("o que ele pode responder, com as respostas certas, o tom e o que deixar para ela. Só o que ela disse, em frases curtas"),
        "aplicativos" to lista("nomes, como WhatsApp"),
        "palavra" to texto("atende quem tem esta palavra no nome salvo na agenda, só no WhatsApp, ou vazio"),
        "contatos" to lista("e estas pessoas, com o nome igual ao da notificação"),
        "nunca" to lista("quem ele nunca atende, mesmo com a palavra no nome"),
        "sozinho" to simNao("responder sem ela tocar em Enviar. Só true se ela pediu"),
        "de" to numero("das, hora cheia de 0 a 23"),
        "ate" to numero("até as, hora cheia. Igual a de é o dia todo"),
        "assunto" to texto("o que o cliente pede em quantidade e começa uma rotina, com os nomes que ele usa, ou vazio"),
        "rotina" to texto("o nome de uma rotina que ela ensinou no celular, ou vazio"),
        "maximo" to numero("a maior quantidade que vai sem perguntar a ela. Pergunte. 0 sem rotina"),
        "confirmacao" to texto("o que dizer ao cliente quando a rotina terminar, ou vazio. {quantidade} vira o número"),
    ),
    f(
        "deixar_recado",
        "Quando a pessoa vai dormir, dirigir ou ficar ocupada: responde a quem escrever com um recado fixo, uma vez para cada um, até a hora que ela disser. " +
            "Serve para qualquer contato, menos grupos, com a tela apagada também. Abre um cartão, e só vale com o toque dela. Para conversar com clientes, é preparar_atendente.",
        "mensagem" to texto("o recado curto, como ela falaria a um conhecido. Comece com Oi, {nome}! e o celular põe o nome de cada contato. Vazio desliga o que houver"),
        "aplicativos" to lista("nomes, como WhatsApp"),
        "ate" to texto("AAAA-MM-DDTHH:MM, a próxima vez que der a hora que ela disse, ou vazio para desligar"),
        "menos" to lista("quem não deve receber, com o nome igual ao da notificação"),
    ),
    f(
        "sair_de_cena",
        "Para o banco que não abre com um assistente ligado. Desliga o Piko e só então abre o aplicativo, já com o Pix preenchido " +
            "quando o banco aceita, ou copiado para colar. A pessoa confere e confirma sozinha. É a última coisa do pedido.",
        "app" to texto("nome do aplicativo"),
        "copiar" to texto("a chave Pix, ou o texto que ela vai colar lá, ou vazio. Aceita {c1}"),
        "valor" to texto("o valor do Pix, como 50,00, ou vazio se não for Pix"),
    ),
)

/** Só para o Claude do outro lado do conector: ele não ouve a pessoa, não fala com ela e não sabe avisar que acabou. */
val DE_LONGE: Map<String, Ferramenta> = linkedMapOf(
    f(
        "perguntar",
        "Pergunta algo à pessoa em voz alta, no celular, e devolve o que ela responder. Use sempre que faltar um dado ou uma escolha: " +
            "ela está olhando para o celular, e não para esta conversa.",
        "pergunta" to texto("uma pergunta curta"),
    ),
    f(
        "anotar_passo",
        "Enquanto a pessoa ensina uma rotina falando com você nesta conversa, conta ao celular o que ela disse agora, antes de fazer o passo. " +
            "Serve também para “apaga o último”, “pronto” e “cancela”.",
        "dito" to texto("a frase dela, como ela disse, sem acrescentar nada"),
    ),
    f(
        "terminar",
        "Conta à pessoa em voz alta como ficou o pedido e o encerra no celular. É sempre a última chamada, dê certo ou não.",
        "fala" to texto("uma ou duas frases curtas, sem lista, sem markdown e sem emoji"),
    ),
)
