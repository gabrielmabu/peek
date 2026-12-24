# Piko para celular

O Piko no Android. Você fala, e ele abre o aplicativo, lê a tela, toca e escreve, como faria com o seu dedo.

> **Versão experimental (0.3).** Testada em celulares simulados, com Android 11, 14 e 16. O banco, o mensageiro e a IA
> desses testes são de mentira. Comece pelo simples, e faça o primeiro Pix de R$ 1, para uma pessoa sua.

| Você diz | Ele faz | Quem termina |
| --- | --- | --- |
| "Manda um Pix de 50 reais pra Maria" | Monta o Pix com a chave e o valor, se desliga e abre o seu banco | Você confere, confirma e põe a senha |
| "Avisa o João no WhatsApp que eu chego às 8" | Acha o contato e escreve a mensagem do seu jeito | Você diz "pode enviar" ou toca |
| "Tira uma selfie e manda pra Ana" | Abre a câmera, tira a foto e prepara o envio | Você diz "pode enviar" ou toca |
| "Anuncia meu carro com as últimas 7 fotos" | Preenche o anúncio e escolhe as fotos da câmera | Você toca no cartão antes de publicar |
| "Apaga o boleto de maio dos downloads" | Acha o arquivo e mostra qual é | Você toca. Vai para a lixeira, e dá para recuperar |
| "Me avisa em 10 minutos", "Liga a lanterna" | Faz na hora, sem usar a IA | |
| Qualquer outra coisa | Abre o aplicativo e vai tocando até chegar lá | Você, se for enviar, pagar, salvar ou apagar |

## Instalar

Precisa de Android 11 ou mais novo. Não existe versão para iPhone: a Apple não deixa um aplicativo usar os outros.

O Piko pede a permissão de acessibilidade, a mesma que golpistas usam para controlar o celular dos outros. Por isso o
Android dificulta a instalação fora da loja, e no Brasil o Play Protect costuma bloquear.

1. Entre no GitHub, abra a última rodada que passou em
   [Actions](https://github.com/gabrielmabu/piko/actions/workflows/celular.yml), baixe **Piko-celular** no fim da página
   e extraia o arquivo `Piko-celular.apk`.
2. No celular, abra a **Play Store**, toque na sua foto e em **Play Protect**. Na engrenagem, pause a verificação.
3. Abra o arquivo no celular e instale. Depois, ligue a verificação de novo.
4. Abra o Piko e siga a tela: escolher a IA, liberar o microfone e ligar **Ver e tocar na tela**. Se aparecer
   "configuração restrita", a própria tela explica como liberar.

Se o celular for **Samsung**, antes desligue o **Bloqueador automático**, em **Configurações > Segurança e
privacidade**. Se for **Xiaomi**, siga também o passo **Continuar ligado** e, na bateria do aplicativo, escolha **Sem
restrições**. Sem isso, o celular desliga o Piko quando você fecha os aplicativos.

Se tiver de ligar **Ver e tocar na tela** toda vez, faça a [liberação pelo cabo](#voltar-sozinho). Depois dela, basta
abrir o Piko.

A **Proteção Avançada** do Android 17 não deixa ligar, e o Piko não tem como contornar isso.

Por enquanto, cada arquivo do GitHub sai com uma assinatura diferente. Para trocar de versão, desinstale a anterior; a
chave da IA sai junto, e você a cola de novo.

<details>
<summary>Não instalou? Pelo cabo costuma dar certo</summary>

1. No celular: **Configurações > Sobre o telefone**, toque sete vezes em **Número da versão**. Volte, abra **Opções do
   desenvolvedor** e ligue **Depuração USB**.
2. No Windows, abra o **Terminal** e instale a ferramenta do Google: `winget install Google.PlatformTools`. Feche o
   Terminal e abra de novo.
3. Ligue o cabo, aceite a pergunta que aparece no celular e rode, na pasta do arquivo: `adb install Piko-celular.apk`
4. Desligue a **Depuração USB** e as **Opções do desenvolvedor**. Alguns bancos não abrem com elas ligadas.

</details>

### Quem pensa por ele

| Opção | Custo | Observação |
| --- | --- | --- |
| Claude com o seu plano, sem chave | nada à parte: usa o limite do plano, até o grátis | você pede na conversa do Claude. Para falar direto com o Piko, crie a tarefa abaixo |
| Gemini, com chave do [Google AI Studio](https://aistudio.google.com/apikey) | grátis com limite, ou por uso | no grátis, o Google pode usar e ler o que recebe |
| Claude, com chave de [platform.claude.com](https://platform.claude.com) | por uso | |
| NVIDIA, com chave de [build.nvidia.com](https://build.nvidia.com) | grátis para testar | só lê texto, às vezes demora, e a NVIDIA pode guardar e usar o que recebe |

A IA recebe o texto das telas. Os modelos do Gemini são os mesmos do Piko econômico do computador. Na NVIDIA, o Nemotron
3 Ultra atende primeiro; se ele emperrar, o Nemotron 3.5 Super continua de onde parou.

### Ligar o Claude do seu plano

Outro aplicativo não pode usar o plano do Claude. O que ele permite é o contrário: um **conector**, por onde o Claude
usa o Piko. Você pede na conversa com o Claude, e ele abre os aplicativos, toca e escreve no celular. Liga-se uma vez
só:

1. No Piko, em **Inteligência artificial**, escolha **Claude com o seu plano**. A tela mostra o endereço e a chave, com
   botões para copiar ou mandar para o computador.
2. No navegador, abra [claude.ai/customize/connectors](https://claude.ai/customize/connectors) e adicione um conector
   personalizado (**Add custom connector**), com o nome Piko e o endereço que a tela mostra.
3. Em **Método de login** (Authentication), escolha **Chave de API** (API key) e cole a chave. Se essa opção não
   aparecer, escolha entrar sem login (No sign-in) e, em **Outras opções** (Advanced), ponha um cabeçalho extra de nome
   `x-api-key`, com a chave no valor.
4. Na página do conector, em **Permissões** (Tool permissions), escolha **Sempre permitir** (Always allow). Sem isso, o Claude para a cada toque e
   espera você na outra tela. O cartão do Piko continua aparecendo antes de enviar, pagar ou apagar.
5. Numa conversa nova, toque no **+**, veja se o Piko está ligado nela e peça.

O Claude só alcança o celular com o Piko ligado e a tela acesa. Quando ninguém usa, a ponte entre os dois dorme, e a
primeira vez pode levar um minuto. No plano grátis do Claude cabe um conector só.

**Falar sem abrir o Claude.** Nos planos Pro ou maiores, dá para criar no Claude uma
[tarefa](https://code.claude.com/docs/en/routines) que o Piko chama quando você fala com ele. Os passos estão na mesma
tela do conector. Ela leva um tempo para começar, e o Claude limita quantas vezes por hora.

## Usar

- **Toque** no boneco e fale. Toque de novo para desistir.
- **Segure** para escrever em vez de falar, abrir os ajustes ou desligar.
- **Arraste** para mudar de lugar.
- No meio do trabalho, toque nele e corrija: "não, é 60". Se você mexer na tela, ele para e olha de novo.
- **Boneco na tela** mostra ou esconde o boneco. Escondido, o Piko continua ligado, e ele só aparece enquanto trabalha,
  junto do botão de parar. Com o Claude do seu plano, ele começa escondido.
- **Chamar pelo nome** (Android 13 ou mais novo): diga tudo de uma vez, "Piko, abre o WhatsApp". Só o nome, sozinho,
  costuma não ser entendido. Se ele não atender, use **Ensinar a minha voz**. Só ouve com a tela acesa.
- O **Registro**, na tela do Piko, conta o que ele fez em cada pedido, quanto demorou e quanto custou, em reais. Quando
  algo der errado, é o que ajuda a corrigir: **Mandar este**.

### Mensagem sem perguntar

No cartão de uma mensagem, **Enviar sempre** vale para aquele aplicativo, e também o deixa usar o aplicativo sem
perguntar. Daí em diante, ele mostra por três segundos para quem vai e o que diz, e envia. Para impedir, toque em
**Cancelar**, no boneco ou na tela.

Ele ainda pergunta quando a mensagem fala de dinheiro, leva código, senha, documento ou endereço de site, é longa, é
legenda de foto ou vai para um banco; quando não dá para ler quem recebe; e depois de três pessoas em dez minutos. E-mail
e publicação nunca vão direto. Pagar e apagar continuam só com o seu dedo.

O risco: se ele errar a pessoa e você não estiver olhando, a mensagem vai. Para desfazer, na tela do
Piko, **Perguntar antes de enviar**.

## Bancos

Muitos bancos não abrem com um aplicativo destes ligado. O Piko não tenta enganar o banco nem se esconder: ele sai da
frente.

- **Num Pix,** ele mostra o valor e para quem vai, e espera o seu toque. Depois se desliga e abre o banco com o Pix
  pronto. Se o banco não aceitar, o código já está copiado: escolha **Pix copia e cola** e cole.
- **Quando você abre o banco por conta própria,** ele também se desliga. O aviso do banco pode piscar antes de ele abrir
  limpo.
- **Quando você sai do banco,** ele volta. Sozinho, se você fizer a liberação abaixo. Sem ela, segure os dois botões de
  volume por três segundos, ou ligue de novo pela tela dele.

Quem confere o nome, confirma e põe a senha, a digital ou o rosto é sempre você.

Se o seu banco abre com o Piko ligado, desmarque-o em **Com o seu banco**. Aí ele preenche tudo na tela e para antes do
último botão. O cartão mostra o valor e o nome que estão na tela do banco e avisa se não forem os que você falou.
Dinheiro só anda com o seu dedo: voz não serve, porque pode ser de outra pessoa.

### Voltar sozinho

O Android só deixa um aplicativo se ligar de novo depois de uma liberação pelo cabo do computador, uma vez só. A tela
**Como liberar** mostra onde fica a **Depuração USB** no seu celular.

No Windows, baixe [voltar-sozinho.cmd](voltar-sozinho.cmd), abra **com dois cliques** e aceite a pergunta que aparece no
celular. Se o Windows estranhar o arquivo, toque em **Mais informações** e **Executar assim mesmo**. Colar o conteúdo dele
no Prompt de Comando não funciona. Para colar, use esta linha, que baixa o arquivo e o abre:

```
cmd /c "cd /d %TEMP% && curl -fLo piko.cmd https://raw.githubusercontent.com/gabrielmabu/piko/celular-v0.4.0/celular/voltar-sozinho.cmd && piko.cmd"
```

No Mac e no Linux, com o
[adb](https://developer.android.com/tools/releases/platform-tools):

```
adb shell pm grant io.github.gabrielmabu.piko android.permission.WRITE_SECURE_SETTINGS
adb shell appops set io.github.gabrielmabu.piko GET_USAGE_STATS allow
```

No fim, desligue a depuração. A liberação deixa o Piko mudar os ajustes do Android, e ele só a usa para se ligar. Ela
acaba quando você o desinstala.

## O que sai do celular

| Fica aqui | Vai para a IA que você escolheu |
| --- | --- |
| O que você fala quando o microfone está fechado | O texto do pedido |
| O telefone dos contatos. A IA recebe o nome e um código | O texto das telas que ele lê para atender, **inclusive as do banco** |
| As fotos e o conteúdo dos arquivos | Nome, pasta e data dos arquivos que você mandar procurar |
| A chave da IA, cifrada pelo chip do celular | A imagem da tela, quando o texto não basta. Nunca de banco nem de senha |
| O registro do que ele fez, até você mandar para alguém | |

Com o Claude do seu plano, tudo isso passa antes pela **ponte**, um serviço na internet que só repassa: não guarda nem
registra nada. Quem tem a chave do conector usa o seu celular, com o Piko ligado e você vendo. Não mande a chave para
ninguém; se ela escapar, troque na mesma tela.

Uma vez por dia, ele pergunta ao Banco Central quanto vale o dólar, para mostrar o gasto em reais. A pergunta não leva
nada seu.

Quem transforma a sua voz em texto é o reconhecimento de fala do celular, em geral o do Google, que pode usar a internet
para isso. Sem um pedido seu, o Piko não lê a tela: só repara em qual aplicativo você abre, para sair da frente do
banco. Gerenciador de senhas e aplicativo de código ficam fora do alcance.

Com **Chamar pelo nome** ligado, o começo do que se fala perto do celular vai para esse reconhecimento de fala, e a frase
inteira se ela começar como uma ordem, tipo "abre" ou "liga".

## Desenvolver

```
nucleo/     o que decide: tela, regras do cartão, ferramentas e conversa. Kotlin puro, com testes
app/        o Android: acessibilidade, mascote, painel e voz
ponte/      leva o pedido do Claude até o celular e traz a resposta. Só Python, sem mais nada
mentira/    um banco e um mensageiro que não existem, para testar
testes/     liga um Android de verdade e passa pelos aplicativos de mentira
```

Precisa do JDK 21 e, para montar o aplicativo, do Android SDK, com `ANDROID_HOME` apontando para ele.

```
./gradlew :nucleo:test
./gradlew :app:assembleRelease
./gradlew :app:assembleDebug :mentira:assembleDebug
testes/emulador.sh 36 && python3 testes/e2e.py .
python3 -m unittest ponte/teste_ponte.py
```

O GitHub faz o mesmo a cada mudança, nos três Androids, e guarda as fotos das telas. Para ver como uma IA de verdade se
sai nesses aplicativos de mentira, com a sua chave:

```
IA_CHAVE=... python3 testes/ia_real.py . nvidia
```

A ponte do projeto é gratuita e pequena. Para ter a sua, rode `python3 ponte.py` em qualquer serviço que publique um
endereço `https` e ponha esse endereço em `PONTE`, no `Config.kt`. Quando uma ferramenta muda,
`ATUALIZAR=1 ./gradlew :nucleo:test` reescreve a lista que a ponte mostra ao Claude.

O que vale para o Piko do computador vale aqui: **as permissões não afrouxam**. Quem decide se algo abre o cartão é
`Regras.kt`, e mudança ali precisa de teste mostrando o caso recusado.
