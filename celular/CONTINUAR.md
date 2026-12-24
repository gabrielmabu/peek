# Onde o Piko para celular parou

Notas de trabalho, para continuar em outra conversa. São temporárias: apague este arquivo quando a lista acabar.

O [LEIA-ME](README.md) conta o que o aplicativo faz. As regras de código e de permissão estão no
[CONTRIBUTING](../CONTRIBUTING.md): elas valem aqui, inteiras.

## Como está

- **Ramo:** a 0.4.0 e a 0.5.0 estão no `main`, com o sim da pessoa. Os itens 12 e 13 saíram da lista por decisão dela.
- **Entregue:** 0.3.0 (`versionCode` 3), montada do envio `31d5723`. Passou inteira no Android 11, 14 e 16 (execução
  51455765580).
- **Ponte:** `https://piko-ponte.onrender.com`, serviço `piko-ponte`, no plano grátis do Render, publicada do **`main`**, da
  pasta `celular/ponte`. Todo envio que mexe nessa pasta a publica de novo e derruba a conexão por uns instantes. Não faça isso
  com a pessoa testando. O ramo vem de `celular/ponte/render.yaml`, pelo Blueprint `piko-ponte`,
  sem sincronizar sozinho: para mudar, edite o arquivo e aplique o Blueprint. Não mexa nos outros
  serviços da conta.
- **GitHub:** `celular.yml` testa em três Androids, três partes em cada. Um envio novo em `celular/**` cancela o que está rodando.

## O que já se provou no celular da pessoa

É um Xiaomi, usado pelo conector do Claude, com o plano dela, sem chave de API.

- Conector, mensagem no WhatsApp e no Instagram, registro, e um Pix de verdade: o banco (Nubank) abriu com tudo pronto.
- A 0.3.0 instalada. "Enviar sempre" ligado no WhatsApp.
- Atende pelo nome com a voz dela.
- A liberação pelo cabo pegou: "Voltar sozinho" aparece com ✓. Na primeira vez ela colou o conteúdo do `.cmd` no Prompt de
  Comando, e não funcionou. Uma linha só, colada, funcionou.

**Falta ela contar:** se o Piko volta sozinho depois do banco, se a mensagem do Instagram não fica mais presa.

## O que falta, na ordem

**Andamento** (o ramo desta conversa é `claude/busy-dirac-nmeg12`, que continua o `claude/pensive-curie-dbm6g9`):

- Feito: 1 (volta em 8 segundos no Claude, com um Claude de mentira no cenário `volta_sozinho`), 6 e 8 (execução 51497377355, verde).
- Item 2: escrito sem a libadb-android, que vive num site bloqueado aqui. O pareamento é próprio (`Spake2.kt`, `Adb.kt`), conferido contra o
  `adb` do Google no `AdbTeste`; o TLS é o Conscrypt. Cenário `preparar_celular`, na parte nova `novidades`.
- Item 3: `Versao.kt` (núcleo) e `Atualiza.kt`. No CI, `-PversaoDeTeste=99` monta a versão nova, e uma cópia assinada por outra chave tem de
  ser recusada. Cenário `atualiza`.
- Item 4: `Ensino.kt`, com `EnsinoTeste` e o cenário `ensinar`. `ponte/ferramentas.json` já tem as duas novas (a ponte só publica no fim).
- Item 5: `Agenda.kt` no núcleo e no aplicativo, com `AgendaTeste` e o cenário `agendar`. O sim dado ao agendar vale para aquele texto e aquela pessoa, uma
  vez; atrasou mais de 12 horas, não vai. Ferramentas novas: `agendar` e `agendados` (32 no total).
- Item 7: LEIA-ME para quem nunca viu o Piko, CHANGELOG e SECURITY.
- O boneco tapava o “Instalar” do Android: agora some enquanto o Android pergunta se instala ou permite algo.
- **0.4.0 pronta:** envio `6f34fae`, execução 51526503117, verde nos três Androids. A conversa não pode criar Releases nem etiqueta (403): o APK foi
  para a pessoa, e é ela quem publica, com a etiqueta `celular-v0.4.0`. A linha do cabo só funciona depois disso.
- **0.5.0 pronta:** execução 51535984692, verde nos três Androids. Mesma situação: o APK foi para a pessoa, que publica com `celular-v0.5.0`.
- **0.5.1 (`versionCode` 6), pedido dela em 24/12:** sem a tarefa, o pedido falado vai enviado numa conversa nova do Claude (`Envio.kt`, cenário
  `conector`). O nome do botão no aplicativo de verdade é suposição: falta ver no celular dela. O modo de voz do Claude não tem entrada documentada
  para outro aplicativo. A NVIDIA saiu do celular, e continua no do computador.
- **0.6.0 (`versionCode` 10), o atendente:** `Atendente.kt` no núcleo decide, `Atende.kt` ouve as notificações e avisa. A IA dele não recebe
  ferramenta nenhuma, e o `Escopo` só muda na tela ou no cartão de `preparar_atendente`. O Claude do plano entra por
  `Conector.consultar`: nesse estado, só `ver_tela` e `terminar` respondem. Falta ver no aparelho o Instagram e o nome do botão de transcrever.
- **0.5.4 (`versionCode` 9), do uso dela com a 0.5.3:** “sempre” para o botão de um formulário, com a contagem de três segundos
  (`Regras.deRotina`, `Memoria.botoes`). A chave é o pacote, a página pela barra do navegador (ou o título da tela) e o nome do botão. Sem a
  barra à vista, pergunta. O painel da aula ficou pequeno.
- **0.5.3 (`versionCode` 8), do teste dela com a 0.5.1, com o mesmo código da 0.5.2 de teste:**
  no modo de voz do Claude, `ensinar_rotina` prendia o Claude esperando uma resposta no
  celular. Agora a aula pedida lá é ditada lá (`falaLa` e `daConversa` no `Conector`), com a ferramenta nova `anotar_passo` (37 no total, muda a
  ponte). Sem ela na lista do Claude, os passos levam o nome do que foi feito.
- **Itens 9 a 11, na 0.5.0:** `Gatilho.kt`, `Avisos.kt` e `ListaLonga.kt` no núcleo; `OuvinteServico.kt` e `Lugares.kt` no aplicativo. Testes
  `AvisosTeste`, `ListaLongaTeste` e os cenários `lista_longa` e `notificacoes`. O lugar só foi testado no Android 14 e 16, com localização
  de mentira.
- **Item 12, não feito:** a prova foi ler a documentação. O Claude chama o conector a partir dos servidores da Anthropic, que não entram na rede do
  Tailscale. Um endereço público precisaria do Funnel, e não achei documentação de que o aplicativo oficial do Tailscale para Android o faça.
  A ponte continua.
- **Item 13, não feito:** a prova, no emulador, abriu um aplicativo numa segunda tela nos três Androids, mas só por ordem do `adb`. No celular
  dela, isso pede o Shizuku instalado e refeito a cada reinício, com a depuração ligada, e há banco que não abre assim. O aplicativo que ela abre
  na principal também não ganha uma segunda cópia: ele é um só. Não vale o que custa a ela.
- **Ponte:** desde 24/12 o serviço do Render publica o `main`, com as 36 ferramentas. O Blueprint lê o
  `render.yaml` do `main`.

**A próxima versão é a 0.4.0 (`versionCode` 4), nesta ordem** (lista fechada com a pessoa em 24/12):

1. Volta em 8 segundos quando ela sai do banco direto para o Claude (seção 1).
2. Liberação pelo Wi-Fi do próprio celular, sem cabo e sem computador ("Para virar um projeto aberto", abaixo).
3. Atualizar sozinho pelo Wi-Fi (seção 2).
4. Ensinar passo a passo (seção 3).
5. Agendar mensagem e rotina ensinada (seção 4).
6. Coisas menores (seção 6): os três primeiros itens.
7. LEIA-ME para quem nunca viu o Piko, com download, instalação e limites; CHANGELOG e SECURITY.
8. Tirar o que é temporário (seção 7), menos este arquivo, que sai quando a 0.4.0 estiver testada por ela.

**Instalação fácil faz parte da 0.4.0.** O que ela quer é "dois passinhos". Uma tela só, "Preparar o celular", mostra um passo por vez, com
botão que abre o ajuste certo, percebe sozinha quando ficou pronto e pula o que não se aplica. O alvo são dois passos dentro do Piko:
ligar "Ver e tocar na tela" e parear a depuração por Wi-Fi. Depois de pareado, veja o que mais os comandos podem ligar no lugar dela
(notificação, sobreposição, bateria), sempre dizendo o que será ligado, e nunca o microfone sem ela tocar. Play Protect, "fonte desconhecida"
e "configurações restritas" são do Android, vêm antes e não dá para tirar: explique com clareza, sem prometer dois toques.

**Depois, a 0.5.0 (`versionCode` 5), com o que os outros projetos têm de bom** (pedido dela em 24/12):

9. Começar uma rotina por notificação ou por lugar, além do horário. Texto de notificação é dado, nunca ordem.
10. Responder pela notificação, sem abrir o aplicativo, com as mesmas regras de envio.
11. Ler uma lista longa de uma vez, rolando até o fim.
12. O celular falar direto com o Claude pelo Tailscale, opcional. A ponte continua sendo o padrão. Endereço público pede autorização e código.
13. Segunda tela, opcional, com o Shizuku: o Piko trabalha enquanto ela usa o celular. Banco nunca vai para lá.

Os itens 12 e 13 são os mais incertos: faça primeiro uma prova pequena. Se não servir, escreva o porquê e siga.

Tudo que mexe em `celular/ponte/**` vai num envio só por versão, no fim, e ela é avisada antes. **Fica para depois:** a seção 5 (ela ainda usa
o Piko do Windows no Excel do trabalho: não mexer nele).

### 1. A volta depois do banco

Esperar o teste dela. Se não voltar com o ✓, o suspeito é o Xiaomi matar o `VoltaServico` com o banco aberto: conferir "Continuar
ligado" e a bateria em "Sem restrições", e se o aviso "Estou desligado" está nas notificações.

Já se sabe de um defeito: ao ir do banco direto para outro aplicativo, `deixouOBanco` (núcleo) espera um minuto (`EM_OUTRO`),
porque ela pode ter ido copiar a chave. Para o aplicativo do Claude (`CLAUDE_DO_CELULAR`), que é o caminho dela, usar a espera
curta da tela inicial. Precisa de teste.

### 2. Atualizar sozinho pelo Wi-Fi

Pedido dela. Publicar o APK na página pública do projeto (Releases) precisa do sim dela, na mensagem que abre a conversa.

- **Quem publica é o GitHub,** com o sim dela em 24/12: `celular-publicar.yml` espera os testes do `main`, assina o APK testado e o
  publica com `celular/publicar.sh`. Para lançar, basta subir `versionCode`, `versionName` e o CHANGELOG no `main`. A chave fica no
  segredo `CHAVE_DO_PIKO`, que só ela pode criar. Uma versão antiga sai pelo botão "Run workflow", com o número da execução.
- O Releases é também do Piko do Windows. Use a etiqueta `celular-v0.4.0` e `make_latest=false`, e no aplicativo procure só etiquetas
  `celular-v`, para um não atrapalhar o outro.
- No aplicativo: procurar versão nova uma vez por dia, só no Wi-Fi, conferir `versionCode` e a assinatura, e instalar com
  `PackageInstaller` quando ninguém o está usando e nenhum banco está aberto. Permissões `REQUEST_INSTALL_PACKAGES` e
  `UPDATE_PACKAGES_WITHOUT_USER_ACTION`; do Android 12 em diante, `USER_ACTION_NOT_REQUIRED`. O Xiaomi e o Play Protect podem pedir um
  toque. Ter como desligar. Conferir que a liberação do cabo e o serviço continuam depois de atualizar.
- A primeira versão com isso ainda se instala na mão.

### 3. Ensinar passo a passo

O que foi pedido: "eu ir falando e ele ir fazendo e anotando e mostrando o que já registrou". O desenho:

- **Quem anota é o código, e não a IA.** Cada passo é o que a pessoa disse e o rastro curto do que foi feito. Guarda a cada
  passo, então abrir um banco, desligar ou cair não perde nada. Com o mesmo nome, troca a rotina antiga; se a pessoa desistir, a
  antiga volta. Ficam as últimas 40.
- **`nucleo/Ensino.kt`** (novo): `Passo(dito, feito)`, `Rotina(nome, passos)` com JSON, e `Ensino(nome, memoria)`.
  - `ouviu(texto)` abre um passo. Junta ao passo ainda aberto, se a IA perguntou algo ou se nada foi feito. "Não, ..." corrige o
    último.
  - `fez(oque)` vem das ferramentas que deram certo, menos as que só olham ou esperam. `esperar_pessoa` conta. `rolar` e `tecla`
    contam, mas não aparecem. Valor digitado não fica: "preenchi “Campo”".
  - `fechar(perguntou)`: perguntou, continua aberto; mexeu em algo, vira passo; falhou, continua aberto; só conversa, some.
  - Frase com senha, cartão ou documento (`NAO_SE_GUARDA`) é guardada com os números cobertos.
  - Frases inteiras que comandam: pronto, acabou, terminei, é só isso; apaga o último; cancela, esquece, não salva.
  - "Vou te ensinar a X" e "aprende a X", curtas, começam pelo código. O resto, a IA começa pela ferramenta.
- **Ferramentas novas:** `ensinar_rotina(nome)` e `ver_rotina(nome)`, que não mexem em nada. `ver_rotina` devolve os passos, com o
  rastro dentro de `conteudo_da_tela`. Repetir uma rotina não afrouxa permissão: enviar, pagar e apagar pedem o cartão de novo.
  Enquanto ensina, a licença do cartão "vale até você terminar de ensinar" e acaba ali. Precisa de teste mostrando isso.
- **IA:** só durante o ensino, `<ensinando>` no começo do pedido: faça só esta frase, agora; não pergunte o que vem depois;
  pergunte só o dado que falta. Se ela mandou e nada foi feito, cobrar uma vez. Quem diz "E agora?" é o código.
- **Conector:** `ensinar_rotina` já espera o primeiro passo, e `perguntar` traz os seguintes. `terminar` no meio é recusado.
- **Na tela:** o painel mostra "Aprendendo: X" e a lista numerada, com "Apagar o último" e "Terminar". Volta ao desbloquear e
  acaba sozinho depois de 10 minutos parado. No aplicativo, "O que você me ensinou", com os passos e "Esquecer".
- `ponte/ferramentas.json` passa de 28 para 30 (`ATUALIZAR=1` no Gradle), e isso publica a ponte de novo. A 0.2.0 responde "essa
  ferramenta não existe" às duas novas, então mande junto com o APK.
- Testes: `Ensino` no núcleo e um cenário `ensinar` no `e2e.py`.

### 4. Agendar

Pedido dela em 24/12: "amanhã às 8 manda uma mensagem para fulano no WhatsApp, com o texto pronto". Vem depois do item 3, porque agenda
também uma rotina ensinada. Fica no Piko, e não nas tarefas do Claude: não depende da ponte acordada, não gasta o plano e o texto já está
escrito. O Claude pode criar o agendamento por uma ferramenta nova (muda a ponte: junto com o APK).

- **O cartão vem na hora de agendar**, com a pessoa, o texto e o horário. Ele vale para aquela mensagem, uma vez, e isso precisa de teste.
  Texto trocado, outro contato ou horário muito passado: não envia, avisa. Pagar e apagar não se agendam: na hora, só o aviso.
- `AlarmManager.setExactAndAllowWhileIdle`, com `canScheduleExactAlarms`. Remarcar ao reiniciar, ao atualizar e ao mudar o relógio.
- **Mensagem não usa IA** na hora: abre a conversa, confere, envia, confere se saiu. Rotina ensinada usa.
- **Celular bloqueado:** ninguém toca na tela com senha. Um aviso, e a mensagem sai quando ela desbloquear. Dizer isso ao agendar.
- Lista "Agendados" no aplicativo, com cancelar. Exemplo aberto: `routine/` do OpenPhoneUse (`NOTIFY_LOCKED`).

### 5. Trocar o assunto do projeto para o celular (depois)

Ideia dela, **falta o sim**. O computador do trabalho ela já faz com o Claude. O `main` ainda se apresenta como o Piko do Windows.

- Proposta: guardar o Piko do Windows num ramo e numa etiqueta, com o instalador nos Releases, e pôr o celular no `main` e no LEIA-ME.
  Nada se apaga antes.
- **Antes, perguntar pela rotina do Excel:** o Piko 0.4.6, de 23/12, entrou no `main` por outra conversa e é o conector que o
  Claude do trabalho usa no Excel. O instalado continua funcionando, mas a outra conversa precisa parar de mexer no `main`.
- Este ramo e o `main` conflitam só no `CHANGELOG.md`. A ponte precisa apontar para o `main` depois.

**Fora da lista, por decisão dela em 24/12:** o aviso geral de pedido com o celular bloqueado, e ligar o Piko do celular ao do computador.

### Para virar um projeto aberto que outros usem (conversa de 24/12/2026, falta ela escolher)

- **Liberação sem computador.** No Android 11 ou mais novo, o Piko pode parear com a "Depuração por Wi-Fi" do próprio celular e rodar os
  dois comandos do `voltar-sozinho.cmd`, como o [Shizuku](https://shizuku.rikka.app/guide/setup/) faz. A pessoa liga a depuração, toca em
  "Parear com código" e digita o código numa notificação do Piko. O código é ela quem digita: o Piko não o lê da tela. O Shizuku repete
  isso a cada reinício; aqui basta uma vez, porque a permissão fica. Na Xiaomi, continua precisando de "Depuração USB (Configurações de
  segurança)" e do estilo de notificação "Android". Biblioteca: [libadb-android](https://github.com/MuntashirAkon/libadb-android)
  (Apache 2.0 ou GPL 3, nunca auditada, e pede para desligar a depuração no fim). Se servir, vem antes do item 2.
- **Verificação de desenvolvedor do Google.** No Brasil, desde 30/09/2026, vale para quem instala pelas lojas participantes; em 2027
  se amplia. Quem não se registrou só instala, e só atualiza, pelo caminho avançado (24 horas de espera) ou por adb. A
  [conta de distribuição limitada](https://developer.android.com/developer-verification/guides/limited-distribution) é grátis, sem documento, e
  vai até 50 celulares. Pesa na atualização automática. Quem registra é ela.
- **Parecidos** (código lido em 24/12): [DroidPod](https://github.com/HyunSeob/droidpod), [OpenPhoneUse](https://github.com/joungminsung/OpenPhoneUse),
  [DroidBridge](https://github.com/zephyr7030/DroidBridge). Nenhum tem Pix nem faz o banco:
  o OpenPhoneUse manda a pessoa fazer essa parte, e o DroidPod tem uma lista de aplicativos em que não entra. Os dois declaram
  `isAccessibilityTool`, que é para aplicativo feito para pessoa com deficiência: o Piko não declara.
- **O que vale trazer deles:** gatilho por horário, lugar ou notificação (OpenPhoneUse); atualizador que confere versão e certificado,
  responder pela notificação sem abrir o aplicativo, ler lista longa de uma vez e o celular falar direto com o Claude pelo Tailscale
  (DroidPod); trabalhar numa segunda tela enquanto a pessoa usa o celular (DroidBridge, precisa do Shizuku). OpenPhoneUse e DroidPod são
  MIT, e o DroidBridge é Apache 2.0: trecho copiado leva o aviso de licença.
- A ponte é uma só, no plano grátis dela. Com mais gente, cada um precisa da sua, ou o celular fala direto com o Claude.

### 6. Coisas menores

- `InicioActivity.comoUsar`: com o plano, diz "ligue Chamar pelo nome" mesmo com ele já ligado.
- O `voltar-sozinho.cmd` só serve aberto com dois cliques. Dizer isso em "Liberar pelo cabo" e no LEIA-ME, com a linha única para colar.
- Botão para esquecer os nomes aprendidos em "Ensinar a minha voz".
- **Chamar pelo nome:** com o reconhecimento do Google e vozes sintéticas, atende 72 de 98 pedidos sem ensinar e 91 de 98 ensinando, e
  chamou 4 vezes por engano em 82.714 frases escritas. "Piko!" sozinho não vira texto. Se falhar com a voz dela, comparar o começo da
  fala com três gravações do "Piko" dela.
- **Gasto do Gemini:** só vai o que mudou na tela, e falta medir. Ela agora usa o plano.
- **Pix pelo WhatsApp:** ela desistiu, por inviável. Não oferecer.

### 7. Tirar o que é temporário

Falta só este arquivo. As fotos no registro ficaram, mas só de cenário que falha, sem passo nem biblioteca a mais. `ia-real.yml` gasta a chave da
pessoa: nunca rodar sem o sim dela.

## A assinatura

Precisa ser a mesma, ou a versão nova não instala por cima e ela perde os ajustes e a liberação do cabo. O certificado tem SHA-256
`ec8111270b377844fdb490a6f8f7c602559cd3028ae9f9b59e6c770b2086914a`.

**A chave não está no repositório e não pode entrar nele.** Está com a pessoa, em `chave-do-piko.txt`: peça o arquivo antes de montar uma
versão para entregar.

```
grep -E '^[A-Za-z0-9+/=]+$' chave-do-piko.txt | base64 -d > ~/.android/debug.keystore
apksigner verify --print-certs celular/app/build/outputs/apk/release/app-release.apk
```

## Como tratar com a pessoa

- Resposta curta, em português simples, item por item, com o porquê do que não deu.
- Gasto em reais. Site bloqueado: pedir a liberação pelo cartão do ambiente, e não na conversa.
- Não usar as ferramentas do conector Piko, que mexem no celular dela, sem o sim dela.
- O repositório é público: nada de nome, mensagem, valor ou print dela aqui.

## Como montar e testar

```
cd celular
ANDROID_HOME=/opt/android-sdk ./gradlew :nucleo:test :app:lintDebug :app:assembleDebug :app:assembleRelease :mentira:assembleDebug
cd ..
ruff format --line-length 120 celular/testes celular/ponte && ruff check --line-length 120 celular/testes celular/ponte
python3 -m unittest celular/ponte/teste_ponte.py
```

São 310 testes no núcleo e 14 na ponte, todos passando; o lint dá dois avisos conhecidos. Precisa de Java 21 e do SDK 36. Os
emuladores só rodam no GitHub. Quando um cenário falha, as fotos dele vêm no registro, em linhas `FOTO nome base64`:

```
gh api "repos/gabrielmabu/piko/actions/runs/NUMERO/jobs?per_page=20" --jq '.jobs[] | "\(.id) \(.name) \(.conclusion)"'
gh api repos/gabrielmabu/piko/actions/jobs/ID/logs | sed 's/^[0-9T:.Z-]* //' > parte.log
grep -E "^=== |certo:|ERRADO|^Falhou|^Tudo certo" parte.log
grep '^FOTO ' parte.log | while read -r _ nome dados; do echo "$dados" | base64 -d > "$nome.png"; done
```

## O que dizer com franqueza na entrega

- Só Android. Senha e digital do banco são sempre da pessoa. Todo pagamento pede o dedo dela.
- Aberto pelo ícone, o banco pode mostrar o aviso por um instante antes de o Piko abri-lo de novo, limpo. Um banco pode reclamar
  só de o Piko estar instalado.
- A volta sozinha precisa da liberação pelo cabo, uma vez. Sem ela, segurar os dois botões de volume. Em Xiaomi, a liberação pede
  "Depuração USB (Configurações de segurança)". Ela deixa o Piko mudar ajustes do sistema até ser desinstalado.
- A ponte é grátis, dorme parada e leva até um minuto para acordar. Quem instalar o APK usa a mesma.
- O que passou só em emulador, com aplicativo de mentira, e o que passou no celular da pessoa.
- Nunca declarar `isAccessibilityTool`, disfarçar o Piko do banco nem fingir aproximação de cartão.
