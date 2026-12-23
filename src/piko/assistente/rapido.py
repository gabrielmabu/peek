"""Comandos que não precisam de IA: rodam na hora, sem custo e sem internet.

Só valem quando a frase inteira é o comando. "Abre o Excel e soma a coluna B"
vai para a IA.
"""

from __future__ import annotations

import re

from ..texto import na_janela, normalizar
from .ferramentas import PROGRAMAS
from .receitas import SITES

_ENFEITE = re.compile(r"^(por favor|agora|entao|ai|e|a|o) |( por favor| pra mim| para mim| ai| agora)$")

_REGRAS: list[tuple[str, str, str]] = [
    (r"(rola|role|rolar|desce|desca|descer)( mais)?( um pouco)?( (a |na )?(tela|pagina))?( (pra|para) baixo)?( mais)?", "rolar", "baixo"),
    (r"(sobe|suba|subir)( mais)?( um pouco)?( (a |na )?(tela|pagina))?( mais)?", "rolar", "cima"),
    (r"(rola|role|rolar)( (a |na )?(tela|pagina))?( mais)?( (pra|para) cima)( mais)?", "rolar", "cima"),
    (r"(vai|desce|rola)( la)? (pro|para o|ate o|ao) (fim|final)( da (tela|pagina))?", "teclas", "ctrl+end"),
    (r"(vai|sobe|volta)( la)? (pro|para o|ate o|ao) (topo|comeco|inicio)( da (tela|pagina))?", "teclas", "ctrl+home"),
    (r"(minimiza|minimize|minimizar)( (a|essa|esta) (janela|tela))?", "janela", "minimizar"),
    (r"(maximiza|maximize|maximizar)( (a|essa|esta) (janela|tela))?", "janela", "maximizar"),
    (r"(poe|coloca|joga)( (a|essa) janela)? (na|pra|para a) (esquerda)", "janela", "metade_esquerda"),
    (r"(poe|coloca|joga)( (a|essa) janela)? (na|pra|para a) (direita)", "janela", "metade_direita"),
    (r"(aumenta|aumente|sobe) o (volume|som)( mais)?( um pouco)?", "som", "aumentar"),
    (r"(abaixa|abaixe|baixa|diminui|diminua) o (volume|som)( mais)?( um pouco)?", "som", "abaixar"),
    (r"(tira|corta|desliga|liga|volta) o som|muta|mudo", "som", "mudo"),
    (r"(pausa|pause|pausar|para|continua|continue|solta|da play n)( ?[oa]| ess[ea])? (video|musica|aula|audio|filme|podcast)", "som", "pausar"),
    (r"(pula|passa)( a| essa)? (musica|faixa)|proxima( musica| faixa)", "som", "proxima"),
    (r"(volta a |musica|faixa)( ?musica)?( anterior)", "som", "anterior"),
    (r"(cancela|cancele|apaga|esquece)( todos)?( os| o| meus)* (avisos?|lembretes?)", "avisos", "todos"),
    (r"(quais( sao)?|mostra|lista|tem)( os| algum| meus)* (avisos?|lembretes?)( combinados?)?", "avisos", ""),
    (r"(desfaz|desfaca|desfazer)( isso)?", "teclas", "ctrl+z"),
    (r"(desfaz|desfaca|volta)( a| os)? (ultima )?(arrumacao|organizacao|arquivos)", "arrumacao", ""),
    (r"(dorme|durma|pode dormir|vai dormir|para de ouvir|pare de ouvir|desliga o microfone)", "dormir", ""),
    (r"(vou|quero|deixa eu|posso)( te)? (contar|me apresentar|falar)( sobre| de| do| da)?( o| a)?( meu| minha)? (dia|rotina|trabalho|funcao).*|quero me apresentar|me entrevista", "contar", ""),
    (r"(limpa|apaga|tira)( os| o| esses| esse)? (desenhos?|rabiscos?|marcacoes|circulo)", "limpar", ""),
    (r"(faz|mostra|me mostra)( a| uma)? (demonstracao|apresentacao)|se apresenta|(o )?que voce (faz|sabe fazer)", "tour", ""),
]  # fmt: skip
REGRAS = [(re.compile(p), acao, valor) for p, acao, valor in _REGRAS]
_LEMBRAR = re.compile(
    r"me (?:avisa|avise|lembra|lembre|chama|chame|acorda) (?:daqui a|daqui|em|dentro de) (meia|\w+) ?(minutos?|horas?)?( e meia)?"
    r"(?: (?:de|para|pra|que) (.+))?"
)
_NUMEROS = "zero um dois tres quatro cinco seis sete oito nove dez onze doze treze quatorze quinze".split()
_NUMEROS = {n: i for i, n in enumerate(_NUMEROS)} | {
    "uma": 1,
    "duas": 2,
    "vinte": 20,
    "trinta": 30,
    "quarenta": 40,
    "meia": 30,
}
_PASTA = re.compile(
    r"(?:abre|abra|abrir|mostra)(?: a| o| os| as| minha| meus| minhas)*(?: pasta)?(?: de| dos| das)? "
    r"(downloads|documentos|area de trabalho|imagens|videos|musicas)"
)
_ABRIR = re.compile(
    r"(abre|abra|abrir|inicia|liga)(?: ai| (?:pra|para) mim| por favor)*( o| a| os| as| um| uma| meu| minha)? (.+)"
)
# “Abre o navegador Google Chrome”: o tipo não faz parte do nome.
_TIPO = re.compile(r"(navegador|programa|aplicativo|app|software|site)(?: do| da| de)? (.+)")
# “Você pode abrir…”, “quero que você abra…”: é uma ordem, com educação.
_PEDE = re.compile(
    r"^(?:(?:sera que )?(?:voce |vc |tu )?(?:pode|poderia|consegue|da pra|da para)(?: me)?"
    r"|(?:eu )?(?:quero|queria|preciso)(?: que)?(?: voce| vc| tu)?) "
)
_DIZ = r"(?:voce )?(?:me )?(?:diz|diga|dizer|fala|fale|falar|informa|mostra|sabe)(?: me)?(?: dizer)? "
_HORA = re.compile(
    rf"(?:{_DIZ})?(?:(?:que|quantas) horas? (?:e|sao|tem|temos|sera)|qual(?: e)? a hora(?: certa)?)|{_DIZ}as? horas?"
)
_DIA = re.compile(
    rf"(?:{_DIZ})?(?:que dia(?: da semana| do mes)?(?: e| sera)?(?: hoje)?|que data e hoje|qual(?: e)? a data(?: de hoje)?"
    r"|hoje e que dia)"
)


_ONDE = re.compile(
    r"(?:me mostra |me diz )?(?:onde|em que botao|qual botao)(?: e que| que)?(?: eu| a gente)? "
    r"(?:clico|aperto|clica|fica|esta|acho|vou)(?: o| a)?(?: botao)?(?: de| do| da)?(?: pra| para)? ?(.+)"
)
_CLICA = re.compile(
    r"(?:clica|clique|clicar|aperta|aperte|aciona|acione)(?: no| na| em| o| a| nesse| ai)*(?: botao| menu| aba| link)?(?: de| do| da)? (.+)"
)
# Isso é procurar arquivo, tecla ou assunto do mundo, ou é mais de um passo.
_NAO_E_BOTAO = re.compile(
    r"\b(arquivo|pasta|planilha|documento|foto|enter|esc|tab|ctrl|alt|e|depois|duas vezes|direito|site|link)\b"
)


def alvo_na_tela(texto: str) -> tuple[str, str] | None:
    """("apontar" ou "clicar", o que a pessoa disse), quando o pedido inteiro é achar um botão na tela."""
    limpo = normalizar(na_janela(texto)[1])  # “No Pedido, onde…”: quem confere a janela é `no_alvo`
    while (menor := _ENFEITE.sub("", limpo).strip()) != limpo:
        limpo = menor
    for padrao, acao in ((_ONDE, "apontar"), (_CLICA, "clicar")):
        if (m := padrao.fullmatch(limpo)) and not _NAO_E_BOTAO.search(m[1]):
            return acao, m[1]
    return None


_ORDINAIS = "primeiro segundo terceiro quarto quinto sexto setimo oitavo nono decimo".split()
_EU_VOU = r"(?:,? ?(?:e|eh|vai ser|agora|entao))?(?: (?:eu )?(?:vou|quero|preciso|tenho que))?"
_PASSO = re.compile(
    rf"(?:o |agora o |esse e o |entao )?(?:({'|'.join(_ORDINAIS)}|proximo|novo|outro|ultimo) passo|passo (\w+)){_EU_VOU}"
    r"(?: (.+))?"
)
_APAGA_PASSO = re.compile(
    r"(?:apaga|apague|tira|tire|remove|desfaz|cancela|esquece)(?: esse| este| o| ultimo| o ultimo)* passo(?: anterior)?"
    r"|errei (?:esse|este|o|nesse|no)(?: ultimo)? passo"
)


def passo_dito(texto: str) -> tuple[str, int, str] | None:
    """Enquanto ensina: (“novo” ou “apagar”, o número que ela disse ou 0, o nome do passo).

    “Segundo passo, abrir o Saibweb” -> ("novo", 2, "Abrir o Saibweb")."""
    limpo = normalizar(texto)
    if _APAGA_PASSO.fullmatch(limpo):
        return "apagar", 0, ""
    if not (m := _PASSO.fullmatch(limpo)):
        return None
    ordem, numero, nome = m.groups()
    qual = _ORDINAIS.index(ordem) + 1 if ordem in _ORDINAIS else 0
    if numero:
        qual = int(numero) if numero.isdigit() else _NUMEROS.get(numero, 0)
        if not qual:
            return None  # “passo o cursor”: não era o número de um passo
    nome = _com_acento(texto, nome) if nome else ""
    return "novo", qual, nome[:1].upper() + nome[1:80]


_CONTINUA = {"continua", "continue", "continuar", "pode continuar", "segue", "pode seguir", "retoma", "continua dai"}
_CONTINUA |= {"continua daqui", "continua de onde parou", "continua de onde voce parou", "pode ir", "vai em frente"}
_JA_FIZ = {
    "proximo",
    "proximo passo",
    "pula",
    "pula esse",
    "pula esse passo",
    "ja fiz",
    "ja fiz esse",
    "esse eu ja fiz",
}
_JA_FIZ |= {"ja fiz esse passo", "pode pular", "vai pro proximo", "vai para o proximo", "continua do proximo"}


def continua_dito(texto: str) -> str:
    """Depois que uma tarefa parou no meio: “continua” ou, se a pessoa já fez aquele passo, “proximo”."""
    limpo = normalizar(texto)
    while (menor := _ENFEITE.sub("", limpo).strip()) != limpo:
        limpo = menor
    return "continua" if limpo in _CONTINUA else "proximo" if limpo in _JA_FIZ else ""


_APELIDO = re.compile(
    r"quando eu (?:falar|disser|falo|digo|pedir|chamar)(?: de)? (.+?) (?:e|eu quero dizer|quero dizer|significa|quer dizer|"
    r"(?:eu )?(?:estou|to) falando d[aeo]|me refiro a[o]?)(?: (?:o|a|os|as))? (.+)"
    r"|(.+?) e (?:o mesmo que|a mesma coisa que|igual a|apelido d[aeo]|outro nome d[aeo]|outro nome para)(?: (?:o|a|os|as))? (.+)"
)


def apelido_dito(texto: str) -> tuple[str, str] | None:
    """“Quando eu falar base de vendas, é o relatório do Saibweb” -> ("base de vendas", "relatório do Saibweb")."""
    m = _APELIDO.fullmatch(normalizar(texto)) if "?" not in texto else None
    if not m:
        return None
    apelido, nome = (m[1], m[2]) if m[1] else (m[3], m[4])
    apelido = re.sub(r"^(o|a|os|as) ", "", apelido)
    if len(apelido.split()) > 6 or len(nome.split()) > 8:
        return None
    meio = [p.strip(' .,!?;:“”"') for p in texto.split()]
    junto = [normalizar(p) for p in meio]
    for i in range(len(junto)):  # com os acentos de quem falou
        if junto[i : i + len(apelido.split())] == apelido.split():
            apelido = " ".join(meio[i : i + len(apelido.split())])
            break
    return apelido, _com_acento(texto, nome)


# Ensinar. “Aprende”, “vou te ensinar a…”, “olha como eu faço…”, “deixa eu te mostrar onde fica…”
_QUERO = r"(?:(?:eu )?(?:vou|quero|posso|deixa eu|deixe eu|deixa que eu) )?"
_AULA_ONDE = re.compile(
    rf"{_QUERO}(?:te )?(?:mostrar|mostro|ensinar|ensino)(?: pra voce)? (?:onde|aonde)(?: e que| que)?"
    r" (?:fica|esta|e|eu clico)(?: pra| para)?(?: o| a| os| as)?(?: botao)?(?: de| do| da)?(?: (.+))?"
    r"|aprende onde (?:fica|esta)(?: o| a)?(?: (.+))?"
)
_AULA_COMO = re.compile(
    rf"{_QUERO}te (?:mostrar|ensinar)(?: como)?(?: e que)?(?: eu| se| a gente)?(?: a)?(?: faz| faco| fazer)?(?: a| o| isso)?"
    r"(?: (.+))?"
    r"|(?:olha|veja|ve|presta atencao em|observa) como (?:eu |se |a gente )?(?:faz|faco|fazer)(?: a| o)?(?: (.+))?"
    r"|aprende(?: a| como| isso| ai)*(?: (.+))?|presta atencao|(?:eu )?faco (?:pra|para) voce ver"
)
_ERROU = re.compile(
    r"(?:voce |piko |pico )?errou(?: de novo| feio)?|(?:isso )?(?:ta|esta|ficou) errado"
    r"|nao (?:e|era|foi) (?:isso|assim|esse|essa|ai|aqui)(?: nao)?|(?:voce )?clicou (?:errado|no lugar errado)"
    r"|(?:o )?lugar errado"
)


def aula_pedida(texto: str) -> tuple[str, str] | None:
    """("onde", "como" ou "errou", o nome dito), quando a pessoa quer ensinar ou diz só que ele errou."""
    limpo = normalizar(texto)
    if _ERROU.fullmatch(limpo):
        return "errou", ""
    while (menor := _ENFEITE.sub("", limpo).strip()) != limpo:
        limpo = menor
    for padrao, tipo in ((_AULA_ONDE, "onde"), (_AULA_COMO, "como")):
        if m := padrao.fullmatch(limpo):
            nome = next((g for g in m.groups() if g), "")
            return tipo, "" if nome in ("uma tarefa", "uma coisa", "isso", "uma coisa nova") else _com_acento(
                texto, nome
            )
    return None


def _com_acento(original: str, limpo: str) -> str:
    """O fim da frase como a pessoa disse, que é o trecho de onde `limpo` saiu."""
    palavras = original.strip(" .,!?;:").split()
    fim = " ".join(palavras[-len(limpo.split()) :]) if limpo else ""
    return fim if normalizar(fim) == limpo else limpo


# “Okay”, “tá bom”, “hum”: conversa, não pedido. Mandar para a IA custaria uma resposta inteira.
_CONCORDA = re.compile(
    r"(?:(?:ok|okay|oquei|ta|esta|ta bom|esta bom|ta certo|ta otimo|certo|certinho|beleza|blz|show|show de bola|legal|"
    r"otimo|perfeito|excelente|entendi|joia|massa|boa|muito bom|muito bem|maravilha|isso|isso ai|isso mesmo|aham|uhum|"
    r"hum|hm|ah|eh|e|ai|entao|piko|valeu|obrigad[oa]|brigad[oa]|muito|gratidao|tchau|ate mais|ate logo) ?)+"
)
_AGRADECE = re.compile(r"\b(?:valeu|obrigad[oa]|brigad[oa]|gratidao)\b")


def so_concorda(texto: str) -> str | None:
    """Uma fala que não pede nada. Devolve o que responder, vazio quando não precisa, ou None se for um pedido."""
    limpo = normalizar(texto)
    if not _CONCORDA.fullmatch(limpo):
        return None
    return "De nada!" if _AGRADECE.search(limpo) else ""


def interpretar(texto: str) -> tuple[str, str] | None:
    limpo = normalizar(texto)
    while (menor := _ENFEITE.sub("", limpo).strip()) != limpo:
        limpo = menor
    for padrao, acao, valor in REGRAS:
        if padrao.fullmatch(limpo):
            return acao, valor
    if m := _LEMBRAR.fullmatch(limpo):
        return _lembrar(texto, *m.groups())
    if m := _PASTA.fullmatch(limpo):
        return "pasta", m[1]
    limpo = _PEDE.sub("", limpo)
    if _HORA.fullmatch(limpo):
        return "hora", ""
    if _DIA.fullmatch(limpo):
        return "data", ""
    if m := _ABRIR.fullmatch(limpo):
        tipo = _TIPO.fullmatch(m[3])
        if m[3] in PROGRAMAS or m[3] in SITES:
            return "abrir", m[3]
        if tipo and (tipo[2] in SITES or tipo[1] != "site" and tipo[2] in PROGRAMAS):
            return "abrir", tipo[2]
    return None


def programa_pedido(texto: str) -> tuple[str, ...]:
    """“Abre o programa Gestor” -> (“programa gestor”, “gestor”). Se houver um atalho com um desses nomes, nem
    precisa da IA. Vazio quando a frase não é só abrir um programa."""
    limpo = normalizar(texto)
    while (menor := _ENFEITE.sub("", limpo).strip()) != limpo:
        limpo = menor
    m = _ABRIR.fullmatch(_PEDE.sub("", limpo))
    if not m or len(m[3].split()) > 5 or _NAO_E_BOTAO.search(m[3]):
        return ()
    tipo = _TIPO.fullmatch(m[3])
    return (m[3], tipo[2]) if tipo else (m[3],)


def _lembrar(texto: str, numero: str, unidade: str | None, e_meia: str | None, recado: str | None):
    """“Me lembra em 10 minutos de ligar pra Ana” -> ("lembrar", "10|ligar pra Ana"). Na dúvida, fica com a IA."""
    n = int(numero) if numero.isdigit() else _NUMEROS.get(numero)
    if n is None or (numero == "meia") != (unidade == "hora" and not e_meia and n == 30) or (n != 30 and not unidade):
        return None
    minutos = n if numero == "meia" or unidade.startswith("minuto") else n * 60
    minutos += 30 if e_meia and unidade.startswith("hora") else 0
    if not 0 < minutos <= 24 * 60:
        return None
    # O recado volta com os acentos de quem falou: são as últimas palavras da frase.
    palavras = texto.split()[-len(recado.split()) :] if recado else []
    return "lembrar", f"{minutos}|{' '.join(palavras).rstrip('.!?')}"
