# Novidades

## 0.3.1

- **Não clica mais no lugar de antes.** Depois de cada clique, ele espera a tela responder e olha de novo. O botão mudar
  de cor, o relógio da página ou a barra do navegador ainda não contam como resposta. Se a tela mudou desde a imagem em
  que a IA escolheu o ponto, ele não clica: mostra a tela nova e escolhe outra vez. Se a página ainda estava carregando,
  ele espera um segundo e confere o botão de novo. Em vídeo e animação, que mudam sem parar, o clique vale na segunda
  tentativa.
- **Avisa quando nada mudou** depois de um clique, em vez de seguir como se tivesse dado certo.
- **"Salvar como" e outras janelas que o programa abre por cima** são lidas na hora, também quando quem abre é um site.
  Enquanto uma delas está aberta, ele não clica na de trás. Se o relatório demora, ele espera e volta assim que ela
  abre, mesmo que tenha aberto enquanto a IA pensava. Antes, ficava dez segundos parado.
- **Troca o nome do arquivo** em "Salvar como" escrevendo no campo. Antes, procurava o nome novo na lista dos já usados.
  Numa pasta cheia, os arquivos contavam como campos e escondiam o do nome. Agora vão à parte, e só o nome deles.
- **Gasta menos com o Gemini.** A tela lida vai inteira uma vez. Das antigas, vai só o que já não está na nova. Um
  pedido novo leva o que foi dito, não as telas do anterior. A primeira resposta espera a cópia das instruções, que
  custa um décimo.
- **Dois jeitos de usar o Gemini**, no menu Modelo: econômico, com o 3.5 Flash-Lite, que agora é o padrão, e mais
  capaz, com o 3.6 e o 3.8 Flash de antes.
- **NVIDIA no menu Modelo**, com a chave grátis de teste deles. Esse modelo só recebe texto: usa o que está escrito na
  tela, e pede para você mostrar o que não achar. Não serve para dado sigiloso.
- **Limite de gasto por dia:** passou de US$ 1, ele pergunta antes de continuar, também no meio de um pedido. O valor
  muda em Ajustes.
- "Okay", "tá bom" e "obrigado" não vão mais para a IA. "Abre o…", com o nome exato de um atalho, também não.
- **Histórico dos pedidos:** o que você pediu, onde ele mexeu e o que respondeu. Fica no computador por uma semana, sem
  o que foi digitado, e vai junto do diagnóstico só se você escolher.
- **Menos cartões:** o sim para abrir um programa já vale para o mouse e o teclado nele, naquele pedido. A janela que
  ele abre por cima não pergunta de novo. Site ganhou "sempre". Salvar, enviar e apagar continuam com cartão próprio.
- **Nome parecido:** "Cloud Desktop" vira a pergunta "Abrir o programa Claude?".
- **"Contar o meu dia" por voz** espera quem parou para pensar, entende "só essas por enquanto" e volta com "volta". O
  que foi contado pode ser apagado em **O que eu sei de você**.
- A chave guardada vale na hora, sem fechar e abrir. O diagnóstico conta quando ela não foi guardada.
- Em programa que desenha os nomes dos campos, um nome que o leitor de imagem pula não deixa mais o campo sem nome.
- Quando o microfone está mudo, o aviso diz qual é ele e onde olhar.

## 0.3.0

- **Usa mouse, teclado e imagem** quando a tela não mostra os controles: clicar num ponto, arrastar, rolar, digitar.
- **WhatsApp, Instagram, e-mail e agenda:** abre a conversa, a mensagem ou o compromisso já escrito. Enviar espera o sim.
- **Sites:** lê só a página, sem os botões do navegador, e digita como gente, para o site perceber.
- **Abre pelo nome do atalho** da área de trabalho ou do menu Iniciar: "abre o sistema de pedidos".
- **Grade de itens de ERP:** digita a tabela célula por célula, ou cola de uma vez onde o programa aceita.
- **Excel aberto:** lê, escreve, seleciona e cria gráfico. Relatórios novos também saem com gráfico.
- **Arquivos do computador:** procura pelo jeito que você fala, navega nas pastas, abre, anexa na conversa e lê PDF,
  Word, PowerPoint, Excel, foto e nota fiscal.
- **Arruma pastas** depois de mostrar o plano, sem apagar nada, e desfaz quando você pedir.
- **Notas fiscais em XML** viram uma planilha com os totais, sem usar a IA.
- **Avisos:** numa hora, quando um texto aparecer ou sumir numa janela, ou quando um download terminar. O computador
  vigia sozinho.
- **Gemini como opção para ouvir:** começa em segundos, sem baixar 620 MB, e só ouve depois do toque.
- **Mostra na tela:** o mascote voa até o botão, circula e desenha para explicar.
- **Corrige o rumo:** fale ou escreva no meio do trabalho, sem começar de novo.
- **Comandos na hora, sem IA:** rolar, volume, pausar vídeo e música, lembrete simples, abrir programa, hora e data.
- **Instruções e anotações suas,** com tela para ver e apagar.
- Atalho Ctrl+Alt+P, Esc duas vezes para parar, estimativa de gasto do dia e diagnóstico para copiar.
- Instalador que não pede senha de administrador.
- O que foi lido numa janela não vai para um site sem um cartão mostrando o texto, a origem e o destino.

## 0.2.0

- Relatórios em Excel a partir de uma planilha, Gemini e modelos locais, uso pelo aplicativo do Claude.

## 0.1.0

- Mascote que ouve, preenche telas do Windows e pede autorização antes de salvar.
