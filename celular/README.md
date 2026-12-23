# Piko para celular

O Piko no Android. Você fala, e ele abre o aplicativo, lê a tela, toca e escreve, como faria com o seu dedo.

> **Versão experimental (0.1).** Testada em celulares simulados, com Android 11, 14 e 16. O banco, o mensageiro e a IA
> desses testes são de mentira. Comece pelo simples, e faça o primeiro Pix de R$ 1, para uma pessoa sua.

| Você diz | Ele faz | Quem termina |
| --- | --- | --- |
| "Manda um Pix de 50 reais pra Maria" | Abre o seu banco, preenche a chave e o valor e confere a tela | Você toca no cartão e põe a senha do banco |
| "Avisa o João no WhatsApp que eu chego às 8" | Acha o contato e escreve a mensagem do seu jeito | Você diz "pode enviar" ou toca |
| "Tira uma selfie e manda pra Ana" | Abre a câmera, tira a foto e prepara o envio | Você diz "pode enviar" ou toca |
| "Apaga o boleto de maio dos downloads" | Acha o arquivo e mostra qual é | Você toca. Vai para a lixeira, e dá para recuperar |
| "Me avisa em 10 minutos", "Liga a lanterna" | Faz na hora, sem usar a IA | |
| Qualquer outra coisa | Abre o aplicativo e vai tocando até chegar lá | Você, se for enviar, pagar, salvar ou apagar |

## Instalar

Precisa de Android 11 ou mais novo. Não existe versão para iPhone: a Apple não deixa um aplicativo usar os outros.

O Piko pede a permissão de acessibilidade, a mesma que golpistas usam para controlar o celular dos outros. Por isso o
Android dificulta a instalação fora da loja, e no Brasil o Play Protect costuma bloquear quem tenta instalar direto pelo
arquivo. O caminho mais garantido é por um computador, com um cabo.

Se o celular for **Samsung**, antes desligue o **Bloqueador automático**, em **Configurações > Segurança e privacidade**.
Ele não deixa instalar nem pelo cabo. No fim, ligue de novo.

1. Entre no GitHub, abra a última rodada que passou em
   [Actions](https://github.com/gabrielmabu/piko/actions/workflows/celular.yml), baixe **Piko-celular** no fim da página
   e extraia o arquivo `Piko-celular.apk`.
2. No celular: **Configurações > Sobre o telefone**, toque sete vezes em **Número da versão**. Volte, abra **Opções do
   desenvolvedor** e ligue **Depuração USB**.
3. No Windows, abra o **Terminal** e instale a ferramenta do Google: `winget install Google.PlatformTools`. Feche o
   Terminal e abra de novo.
4. Ligue o cabo, aceite a pergunta que aparece no celular e rode, na pasta do arquivo: `adb install Piko-celular.apk`
5. Desligue a **Depuração USB** e as **Opções do desenvolvedor**. Alguns bancos não abrem com elas ligadas.

Depois, abra o Piko e siga a tela: escolher a IA e colar a chave, liberar o microfone e ligar **Ver e tocar na tela**. Se
aparecer "configuração restrita", a própria tela explica como liberar. A **Proteção Avançada** do Android 17 não deixa
ligar, e o Piko não tem como contornar isso.

Por enquanto, cada arquivo sai com uma assinatura diferente. Para trocar de versão, desinstale a anterior; a chave da IA
sai junto, e você a cola de novo.

Se o mascote sumir sozinho, o celular pode ter desligado o Piko para poupar bateria. Na bateria do aplicativo, escolha
**Sem restrições**.

### Qual IA escolher

| Opção | Custo | Observação |
| --- | --- | --- |
| Gemini, com chave do [Google AI Studio](https://aistudio.google.com/apikey) | grátis com limite, ou por uso | no grátis, o Google pode usar e ler o que recebe |
| Claude, com chave de [platform.claude.com](https://platform.claude.com) | por uso | |
| NVIDIA, com chave de [build.nvidia.com](https://build.nvidia.com) | grátis para testar | só lê texto, às vezes demora, e a NVIDIA pode guardar e usar o que recebe |

A IA recebe o texto das telas, e isso inclui as do banco. Para o Pix, use o Claude ou o Gemini pago. Os modelos do Gemini
são os mesmos do Piko econômico do computador. Na NVIDIA, o Nemotron 3 Ultra atende primeiro; se ele emperrar, o Nemotron
3.5 Super continua de onde parou.

## Usar

- **Toque** no mascote e fale. Toque de novo para desistir.
- **Segure** para escrever em vez de falar, abrir os ajustes ou desligar.
- **Arraste** para mudar de lugar.
- No meio do trabalho, toque nele e corrija: "não, é 60". Se você mexer na tela, ele para e olha de novo.

## Bancos

Ele abre o banco, preenche tudo e para antes do último botão. O cartão mostra o valor e o nome que estão na tela do
banco e avisa se não forem os que você falou. Dinheiro só anda com o seu dedo no cartão: voz não serve, porque pode ser
de outra pessoa. A senha, a digital e o rosto são sempre com você, e ele não consegue digitá-los.

Alguns bancos se protegem de aplicativos como este:

| O que acontece | O que o Piko faz |
| --- | --- |
| O banco esconde os botões | Percebe que não vê nada e pede para você fazer aquele passo |
| O banco reclama ou não abre com um serviço de acessibilidade ligado | Copia a chave Pix, abre o banco e se desliga. Você cola e termina. Para ligá-lo de novo, abra o Piko |

Ele não tenta enganar o banco nem se esconder dele.

## O que sai do celular

| Fica aqui | Vai para a IA que você escolheu |
| --- | --- |
| O que você fala quando o microfone está fechado | O texto do pedido |
| O telefone dos contatos. A IA recebe o nome e um código | O texto das telas que ele lê para atender, **inclusive as do banco** |
| As fotos e o conteúdo dos arquivos | Nome, pasta e data dos arquivos que você mandar procurar |
| A chave da IA, cifrada pelo chip do celular | A imagem da tela, quando o texto não basta. Nunca de banco nem de senha |

Quem transforma a sua voz em texto é o reconhecimento de fala do celular, em geral o do Google, que pode usar a internet
para isso. Sem um pedido seu, o Piko não lê a tela. Gerenciador de senhas e aplicativo de código ficam fora do alcance.

## Desenvolver

```
nucleo/     o que decide: tela, regras do cartão, ferramentas e conversa. Kotlin puro, com testes
app/        o Android: acessibilidade, mascote, painel e voz
mentira/    um banco e um mensageiro que não existem, para testar
testes/     liga um Android de verdade e passa pelos aplicativos de mentira
```

Precisa do JDK 21 e, para montar o aplicativo, do Android SDK, com `ANDROID_HOME` apontando para ele.

```
./gradlew :nucleo:test
./gradlew :app:assembleRelease
./gradlew :app:assembleDebug :mentira:assembleDebug
testes/emulador.sh 36 && python3 testes/e2e.py .
```

O GitHub faz o mesmo a cada mudança, nos três Androids, e guarda as fotos das telas. Para ver como uma IA de verdade se
sai nesses aplicativos de mentira, com a sua chave:

```
IA_CHAVE=... python3 testes/ia_real.py . nvidia
```

O que vale para o Piko do computador vale aqui: **as permissões não afrouxam**. Quem decide se algo abre o cartão é
`Regras.kt`, e mudança ali precisa de teste mostrando o caso recusado.
