# Piko para celular

Você fala, e o Piko usa o seu Android: abre o aplicativo, lê a tela, toca e escreve, como faria com o seu dedo. É grátis
e de código aberto.

**[Baixar o Piko-celular.apk](https://github.com/gabrielmabu/piko/releases?q=celular)** · Android 11 ou mais novo ·
[Instalar](#instalar) · [O que ele não faz](#o-que-ele-não-faz) · [O que sai do celular](#o-que-sai-do-celular)

> **Versão experimental (0.5).** Testada em celulares simulados, com Android 11, 14 e 16. O banco, o mensageiro e a IA
> desses testes são de mentira. Comece pelo simples, e faça o primeiro Pix de R$ 1, para uma pessoa sua.

Quem pensa por ele é uma IA que você escolhe: o Claude, com o plano que você já tem, ou o Gemini, com uma chave grátis.
**Enviar, pagar e apagar sempre abrem um cartão, e quem decide é você.**

| Você diz | Ele faz | Quem termina |
| --- | --- | --- |
| "Manda um Pix de 50 reais pra Maria" | Monta o Pix com a chave e o valor, se desliga e abre o seu banco | Você confere, confirma e põe a senha |
| "Avisa o João no WhatsApp que eu chego às 8" | Acha o contato e escreve a mensagem do seu jeito | Você diz "pode enviar" ou toca |
| "Tira uma selfie e manda pra Ana" | Abre a câmera, tira a foto e prepara o envio | Você diz "pode enviar" ou toca |
| "Anuncia meu carro com as últimas 7 fotos" | Preenche o anúncio e escolhe as fotos da câmera | Você toca no cartão antes de publicar |
| "Apaga o boleto de maio dos downloads" | Acha o arquivo e mostra qual é | Você toca. Vai para a lixeira, e dá para recuperar |
| "Amanhã às 8 manda bom dia pra Maria" | Agenda a mensagem e a envia na hora | Você aprova ao agendar |
| "Responde a Maria que já vou" | Responde pela notificação, sem abrir o aplicativo | Você diz "pode enviar" ou toca |
| "Quando eu chegar em casa, me avisa de tirar o lixo" | Avisa, ou começa o que você ensinou, na hora certa | Você aprova ao combinar |
| "Vou te ensinar a mandar o bom dia" | Faz cada passo que você fala, anota e depois repete | Você, a cada envio |
| "Me avisa em 10 minutos", "Liga a lanterna" | Faz na hora, sem usar a IA | |
| Qualquer outra coisa | Abre o aplicativo e vai tocando até chegar lá | Você, se for enviar, pagar, salvar ou apagar |

## Instalar

Não precisa de computador nem de cabo. São três partes: baixar, preparar o celular e escolher a IA.

O Piko pede a permissão de acessibilidade, a mesma que golpistas usam para controlar o celular dos outros. Por isso o
Android dificulta a instalação fora da loja, e no Brasil o Play Protect costuma bloquear. Esses avisos são do Android, e
o Piko não tem como tirá-los.

**1. Baixe e instale**

1. No celular, abra a [página das versões](https://github.com/gabrielmabu/piko/releases?q=celular) e, em
   **Piko para celular**, baixe o arquivo que termina em `.apk`.
2. Abra a **Play Store**, toque na sua foto e em **Play Protect**. Na engrenagem, pause a verificação.
3. Abra o arquivo e instale. Se o Android pedir, deixe o navegador instalar aplicativos. Depois, ligue a verificação de
   novo.

**2. Prepare o celular**

Abra o Piko e toque em **Preparar o celular**. A tela mostra um passo por vez e pula o que já está feito:

1. **Depuração por Wi-Fi.** O Piko abre o ajuste, você toca em **Parear dispositivo com código de pareamento**
   (não no do código QR) e digita o código na notificação dele. É o que o deixa voltar sozinho depois do banco e se atualizar. No fim, ele desliga a depuração.
2. **Ver e tocar na tela.** Com o passo anterior feito, é um toque.

Se as **Opções do desenvolvedor** estiverem escondidas, há uma etapa antes: tocar sete vezes no número da versão do
celular. A tela leva até lá.

- **Xiaomi, Redmi e Poco:** ligue também **Depuração USB (Configurações de segurança)**, que pode pedir a conta da
  Xiaomi e o chip. Se o campo do código não aparecer na notificação, mude o estilo das notificações para **Android**.
  Na bateria do Piko, escolha **Sem restrições**.
- **Samsung:** antes de instalar, desligue o **Bloqueador automático**, em **Configurações > Segurança e privacidade**.
- **"Configuração restrita":** a própria tela explica como liberar.

**3. Escolha a IA** e libere o microfone. As opções estão logo abaixo.

Quem não quiser a depuração pode pular essa parte: o Piko funciona, mas você o liga na mão depois do banco. A
**Proteção Avançada** do Android 17 não deixa ligar, e o Piko não tem como contornar isso.

### Atualizar

Uma vez por dia, no Wi-Fi, o Piko vê se há versão nova nesta página, confere se ela tem a mesma assinatura e a instala
quando ninguém está usando o celular. Alguns celulares pedem um toque. Para desligar, use **Atualizar sozinho**, na tela
dele. Da 0.3 para a 0.4, a primeira vez é na mão: instale por cima, sem desinstalar, e nada se perde.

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

A IA recebe o texto das telas. Os modelos do Gemini são os mesmos do Piko econômico do computador.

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

**Falar com o Piko.** Toque no boneco, ou diga "Piko" e o pedido: ele abre uma conversa nova no Claude e envia. Só envia se o que
está escrito lá for exatamente o que você falou. Se não achar o botão ou se houver um rascunho seu, quem envia é você, e o
**Registro** diz por quê.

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

### Agendar

"Amanhã às 8 manda essa mensagem para o João." O cartão vem na hora de agendar, com a pessoa, o texto e o horário. Na
hora, o Piko abre a conversa, confere se é a mesma pessoa e o mesmo texto, mostra por uns segundos e envia.

- **Celular bloqueado:** ele não mexe na tela. Avisa, e envia quando você desbloquear. Depois de 12 horas, não envia mais.
- Também dá para agendar um aviso ou algo que você ensinou. **Pix, compra e apagar não se agendam.**
- A lista fica em **Agendados**, na tela do Piko, com **Cancelar**.

### Ensinar

Diga "vou te ensinar a mandar o bom dia" e vá falando um passo por vez. Ele faz, anota e mostra a lista. Diga "apaga o
último" para corrigir e "pronto" para guardar. Depois, é só pedir pelo nome. Repetir não dispensa o cartão.

Também dá para ensinar falando com o Claude, até no modo de voz. Aí você fala só com ele, e o Piko mostra a lista na tela.

### Começar sozinho

"Quando chegar mensagem da Maria, me avisa." "Quando eu sair de casa, faz o bom dia." Vale para um aviso ou para algo que
você ensinou, e você aprova ao combinar. O que a notificação diz não vira ordem: ele só vê de quem é. O que for enviar
pergunta de novo, e **o que mexe com dinheiro ou apaga não começa sozinho.**

O lugar é onde você está quando pede, e fica guardado só no celular. O Android olha a localização de tempos em tempos,
então pode demorar uns minutos. A lista fica em **Agendados**, com **Cancelar**.

### Notificações

Com **Ler e responder notificações** ligado na tela do Piko, dá para pedir "o que chegou?" e "responde que já vou". O cartão
é o mesmo de um envio. Notificação de banco e com código de acesso, ele não lê.

### Mensagem sem perguntar

No cartão de uma mensagem, **Enviar sempre** vale para aquele aplicativo, e também o deixa usar o aplicativo sem
perguntar. Daí em diante, ele mostra por três segundos para quem vai e o que diz, e envia. Para impedir, toque em
**Cancelar**, no boneco ou na tela.

Ele ainda pergunta quando a mensagem fala de dinheiro, leva código, senha, documento ou endereço de site, é longa, é
legenda de foto ou vai para um banco; quando não dá para ler quem recebe; e depois de três pessoas em dez minutos. E-mail
e publicação nunca vão direto. Pagar e apagar continuam só com o seu dedo.

O risco: se ele errar a pessoa e você não estiver olhando, a mensagem vai. Para desfazer, na tela do
Piko, **Perguntar antes de enviar**.

### Botão de rotina sem perguntar

No cartão de **enviar, salvar, confirmar ou aprovar um formulário**, **Sempre, contando 3 segundos** vale para aquele botão,
naquela página do site ou tela do aplicativo. Daí em diante, ele mostra o que foi preenchido, conta três segundos e toca.
**Cancelar**, tocar no boneco ou mexer na tela impedem.

Ele ainda pergunta quando há dinheiro na tela, quando o mesmo formulário vai de novo em seguida, depois de dez toques em dez
minutos e quando não dá para saber em que página está. Apagar, publicar, aceitar termos e dar permissão nunca vão sozinhos.
Para desfazer, na tela do Piko, **Voltar a perguntar isto**.

### Atendente

O jeito fácil é contar ao Claude: “prepara o atendente do Piko”, quem atender, o que responder e o que deixar com você. Ele organiza
e manda para o celular, que mostra o resumo. Só vale com o seu toque. Se ele não achar a ferramenta, desligue e ligue o conector.

Ou na tela do Piko, **Atendente > Preparar**. Escreva o que ele pode responder, escolha os aplicativos e quem atender, teste e
ligue. Precisa da permissão de notificações e de quem pense: o Claude da sua conta, pela tarefa do “Conector do Claude” (plano Pro ou
maior; cada mensagem gasta um pouco do limite), ou uma chave do Gemini ou do Claude, que responde mais rápido.

**Quem atender** é uma palavra que está no nome dos seus clientes na agenda, uma lista de nomes, ou as duas. A mensagem das outras
pessoas nem vai para a IA. A palavra só vale no WhatsApp, e nunca para quem não está na agenda.

Quando chega uma mensagem, um aviso mostra o que o cliente falou e a resposta. Você toca em **Enviar**, mesmo sem abrir a
conversa. Se o Android juntar os avisos do Piko num bloco, toque nele para ver os botões. Com **Responder sozinho**, ela vai depois de dez segundos para cancelar, no horário. Ele ainda pergunta quando há dinheiro,
link ou código, e depois de cinco respostas em uma hora para a mesma pessoa. Grupos e bancos ficam de fora.

**Áudio** só vira texto dentro da conversa: com a tela acesa e livre, ele a abre, toca em Transcrever e volta. Bloqueado, avisa você.

**Pedido que começa uma rotina:** o cliente pede, ele pergunta quantos e, com o número, começa a rotina que você ensinou. Do cliente
só entram o nome e a quantidade, que ele precisa ter dito. Acima do máximo, ou no segundo pedido do dia, pergunta a você. Quando a rotina termina, ele confirma ao cliente com a frase que você escolheu. Se não
terminou, avisa só você. O que a
rotina envia segue as mesmas regras de sempre, e com o celular bloqueado ela espera.

A mensagem do cliente e o seu texto vão para a IA. No plano grátis do Gemini, o Google pode usar o que recebe para melhorar os
produtos dele. Responder a muita gente por robô no aplicativo comum pode bloquear o número: para isso existe o WhatsApp oficial
de empresas.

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

O Android só deixa um aplicativo se ligar de novo depois de uma liberação, feita uma vez só. O caminho mais fácil é
**Preparar o celular**, na tela do Piko, sem cabo. Se preferir um computador, dá no mesmo:

No Windows, com a **Depuração USB** ligada, baixe [voltar-sozinho.cmd](voltar-sozinho.cmd), abra **com dois cliques** e
aceite a pergunta que aparece no celular. Se o Windows estranhar o arquivo, toque em **Mais informações** e **Executar
assim mesmo**. Colar o conteúdo dele no Prompt de Comando não funciona. Para colar, use esta linha, que baixa o arquivo
e o abre:

```
cmd /c "cd /d %TEMP% && curl -fLo piko.cmd https://raw.githubusercontent.com/gabrielmabu/piko/celular-v0.5.0/celular/voltar-sozinho.cmd && piko.cmd"
```

No Mac e no Linux, com o
[adb](https://developer.android.com/tools/releases/platform-tools):

```
adb shell pm grant io.github.gabrielmabu.piko android.permission.WRITE_SECURE_SETTINGS
adb shell appops set io.github.gabrielmabu.piko GET_USAGE_STATS allow
```

No fim, desligue a depuração. A liberação deixa mudar ajustes do Android, e o Piko só a usa para se ligar e para desligar
a depuração. A do Wi-Fi também permite que ele instale, do Android 14 em diante, as próprias atualizações e não seja desligado pela economia de
bateria. Tudo acaba quando você o desinstala.

## O que ele não faz

- **Não existe para iPhone.** A Apple não deixa um aplicativo usar os outros.
- **Não põe senha, digital nem rosto,** e não confirma pagamento. Essa parte é sua.
- **Não trabalha com o celular bloqueado** nem com a tela apagada.
- **Não lê gerenciador de senhas** nem aplicativo de código.
- **Pode errar.** Aplicativos mudam de tela, e a IA às vezes entende outra coisa. Leia o cartão antes de tocar.
- **Em 2027, o Google deve exigir registro de quem faz aplicativo fora da loja.** Se isso valer aqui, instalar e
  atualizar pode ficar mais trabalhoso.

## O que sai do celular

| Fica aqui | Vai para a IA que você escolheu |
| --- | --- |
| O que você fala quando o microfone está fechado | O texto do pedido |
| O telefone dos contatos. A IA recebe o nome e um código | O texto das telas que ele lê para atender, **inclusive as do banco** |
| As fotos e o conteúdo dos arquivos | Nome, pasta e data dos arquivos que você mandar procurar |
| A chave da IA, cifrada pelo chip do celular | A imagem da tela, quando o texto não basta. Nunca de banco nem de senha |
| O lugar que você marcou, e onde você está | As notificações, quando você pede. Banco e código ficam de fora |
| O registro do que ele fez, até você mandar para alguém | |

Com o Claude do seu plano, tudo isso passa antes pela **ponte**, um serviço na internet que só repassa: não guarda nem
registra nada. Quem tem a chave do conector usa o seu celular, com o Piko ligado e você vendo. Não mande a chave para
ninguém; se ela escapar, troque na mesma tela.

Uma vez por dia, ele pergunta ao Banco Central quanto vale o dólar, para mostrar o gasto em reais, e ao GitHub se há
versão nova. As perguntas não levam nada seu. O que você agenda e o que ensina ficam guardados no celular, e a IA vê os
passos quando você pede.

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
IA_CHAVE=... python3 testes/ia_real.py . gemini
```

A ponte do projeto é gratuita e pequena. Para ter a sua, rode `python3 ponte.py` em qualquer serviço que publique um
endereço `https` e ponha esse endereço em `PONTE`, no `Config.kt`. Quando uma ferramenta muda,
`ATUALIZAR=1 ./gradlew :nucleo:test` reescreve a lista que a ponte mostra ao Claude.

O que vale para o Piko do computador vale aqui: **as permissões não afrouxam**. Quem decide se algo abre o cartão é
`Regras.kt`, e mudança ali precisa de teste mostrando o caso recusado.
