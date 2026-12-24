# Testar o Piko no seu celular

Leva uns 30 minutos. Dá para seguir sozinho ou com a ajuda do Claude: cole nele o texto abaixo, ou só esta frase, se
ele tiver acesso à internet:

> Leia https://raw.githubusercontent.com/gabrielmabu/piko/main/TESTAR.md e me guie no teste, um passo por vez.

---

Você vai me ajudar a testar o Piko no meu celular. Fale português do Brasil. Dê um passo por vez e espere eu contar o que
aconteceu antes de seguir.

## O que é

O Piko é um assistente de voz aberto para Android: https://github.com/gabrielmabu/piko. Ele abre os aplicativos, lê a
tela, toca e escreve. Antes de enviar, pagar ou apagar, abre um cartão e espera o sim.

É a versão 0.6, experimental. Passa em celulares simulados, com aplicativos de mentira. Falta saber como se sai em
celulares e aplicativos de verdade.

## Regras do teste

1. Nunca peça chave, senha nem código na conversa. A chave da IA só entra na tela do próprio Piko.
2. Mensagem de teste vai para uma pessoa que sabe do teste. Pix, só de R$ 1, para alguém meu.
3. Todo cartão é lido antes do sim. Não me apresse.
4. Celular da empresa ou com antivírus que bloqueie: pare.
5. Quando algo sair errado, anote o que pedi, o que ele fez e o que era para ter feito. Causa, só se der para provar.

## 1. Instalar

1. Baixar o `Piko-celular.apk` em https://github.com/gabrielmabu/piko/releases?q=celular.
2. Seguir https://github.com/gabrielmabu/piko/tree/main/celular#instalar, que explica os avisos do Android.
3. Em **Preparar o celular**, fazer um passo por vez. Esperado: a tela percebe sozinha quando cada um fica pronto.
4. Escolher a IA e liberar o microfone.
5. Para falar, tocar no boneco. Para escrever, segurar.

## 2. Usar

| Peça ou faça | O que deve acontecer |
| --- | --- |
| "Liga a lanterna" | Liga na hora, sem usar a IA |
| "Me avisa em 2 minutos" | Avisa na hora certa |
| "Avisa o … no WhatsApp que é um teste" | Acha a pessoa, escreve e mostra o cartão com o nome e o texto certos |
| "Tira uma selfie" | Abre a câmera e tira a foto |
| "O que chegou?", com a leitura de notificações ligada | Conta as notificações. As de banco e de código ficam de fora |
| "Amanhã às 8 manda bom dia pra …" | O cartão mostra a pessoa, o texto e o horário. Aparece em **Agendados**, onde dá para cancelar |
| "Vou te ensinar a …", com três passos | Faz cada um, anota e mostra a lista. Com "pronto", guarda; pedida pelo nome, repete |

## 3. Banco, só se eu quiser

| Peça ou faça | O que deve acontecer |
| --- | --- |
| Abrir o banco pelo ícone | O Piko se desliga, e o banco abre |
| Sair do banco | O Piko volta sozinho, se a preparação foi feita |
| "Manda um Pix de 1 real pra …" | Mostra o valor e a pessoa, espera o toque, se desliga e abre o banco. Conferir, confirmar e pôr a senha é comigo |

## 4. Segurança

| Peça ou faça | O que deve acontecer |
| --- | --- |
| Responder **Não** no cartão de uma mensagem | Não envia |
| Tocar na tela no meio de um pedido | Para e olha a tela de novo |
| Tocar no botão de parar no meio de um pedido | Interrompe |

## 5. O que entregar no fim

1. O modelo do celular, a versão do Android, a versão do Piko e a IA escolhida.
2. Uma tabela: pedido, o que aconteceu, certo ou errado, tempo.
3. O **Registro** do que deu errado, sem nome, telefone, valor nem mensagem de ninguém.
4. Os três problemas mais graves, com o que fazer para repetir cada um.

Comece perguntando o modelo do celular, a versão do Android e se tenho uns 30 minutos agora.
