<p align="center"><img src="docs/imagens/icone.png" width="120" alt=""></p>
<h1 align="center">Piko</h1>
<p align="center">Fale o que precisa. Ele usa o celular.<br>Assistente de voz aberto e em português para Android.</p>
<p align="center"><a href="https://github.com/gabrielmabu/piko/releases?q=celular"><b>Baixar para Android</b></a> · <a href="https://gabrielmabu.github.io/piko/">Página do projeto</a> · <a href="celular/README.md">Guia completo</a></p>

<p align="center"><img src="docs/imagens/capa.png" width="800" alt="Um celular com uma conversa pronta e o cartão do Piko, que pergunta: Enviar esta mensagem?"></p>

O Piko é um mascote que mora na tela do seu Android. Você fala, e ele abre os aplicativos, lê, toca e escreve por você.
Antes de enviar, pagar ou apagar, ele mostra um cartão e espera o seu sim. É grátis e de código aberto.

Você pode liberar um **sempre** para mensagens e rotinas. Aí ele mostra o que vai fazer, conta uns segundos e segue, com
tempo de cancelar. Dinheiro e apagar perguntam toda vez.

> **Versão experimental (0.6).** Testada em celulares simulados, com Android 11, 14 e 16. O banco, o mensageiro e a IA
> desses testes são de mentira. Comece pelo simples, e faça o primeiro Pix de R$ 1, para uma pessoa sua.

## O que dá para pedir

| Você diz | Ele faz |
| --- | --- |
| "Avisa o João no WhatsApp que eu chego às 8" | Acha o contato, escreve a mensagem e pergunta antes de enviar |
| "Manda um Pix de 50 reais pra Maria" | Monta o Pix, se desliga e abre o seu banco. Você confere, confirma e põe a senha |
| "Tira uma selfie e manda pra Ana" | Abre a câmera, tira a foto e prepara o envio |
| "Amanhã às 8 manda bom dia pra Maria" | Agenda, com o seu sim, e envia na hora |
| "Vou te ensinar a mandar o bom dia" | Faz e anota cada passo que você fala. Depois, repete quando você pede |
| Ligar o **Atendente** | Prepara a resposta de quem você escolher no WhatsApp e no Instagram, no que você deixou responder |

A lista inteira está no [guia](celular/README.md).

## Instalar

Precisa de Android 11 ou mais novo. Não precisa de computador nem de cabo.

1. No celular, baixe o `Piko-celular.apk` na [página das versões](https://github.com/gabrielmabu/piko/releases?q=celular).
2. Siga o [passo a passo](celular/README.md#instalar). O Android dificulta a instalação fora da loja, e o guia explica
   cada aviso, com o que muda em Xiaomi e Samsung.
3. Abra o Piko, toque em **Preparar o celular** e escolha quem pensa por ele: o Claude, com o plano que você já tem, ou o
   Gemini, com uma chave grátis.

Depois, ele se atualiza sozinho pelo Wi-Fi.

## Antes de usar, saiba

- **Quem manda é você.** Senha, digital e rosto são sempre seus, e dinheiro só anda com o seu dedo.
- **O texto das telas que ele lê vai para a IA que você escolheu,** inclusive o do banco. Veja
  [tudo o que sai do celular](celular/README.md#o-que-sai-do-celular).
- **Não existe para iPhone,** e ele não mexe na tela com o celular bloqueado.
- **Pode errar.** Leia o cartão antes de tocar. O resto está em [o que ele não faz](celular/README.md#o-que-ele-não-faz).

## O que há aqui

```
celular/nucleo/    o que decide: tela, regras do cartão, ferramentas e conversa
celular/app/       o Android: acessibilidade, mascote, painel e voz
celular/ponte/     leva o pedido do Claude até o celular e traz a resposta
celular/mentira/   um banco e um mensageiro que não existem, para testar
celular/testes/    liga um Android e passa pelos aplicativos de mentira
docs/              a página do projeto
```

Para montar e testar, veja [Desenvolver](celular/README.md#desenvolver).

## Participar

- [Testar no seu celular](TESTAR.md) é o que mais ajuda.
- [Contribuir](CONTRIBUTING.md) · [Segurança](SECURITY.md) · [Novidades](CHANGELOG.md) · [O que o Piko usa](LICENCAS.md)

O Piko do Windows mudou de casa: agora fica em [piko-windows](https://github.com/gabrielmabu/piko-windows).

Projeto de Gabriel Burgo, sob [licença MIT](LICENSE).
