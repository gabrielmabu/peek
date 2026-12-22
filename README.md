# Peek

Um mascote que flutua na tela do Windows, ouve você e usa os programas no seu lugar: abre a tela, preenche os
campos, confere e só salva depois do seu "sim". Powered by Claude.

![O mascote em repouso, ouvindo, pensando, falando e dormindo](docs/imagens/estados.png)

> **Versão inicial.** Testada com formulários de teste no Windows e no Linux. Com o seu ERP, comece por um
> ambiente de teste.

## Instalar no Windows

1. Baixe `Peek-windows.zip` em **Releases**, ou em **Actions**, na última execução com ✓ (precisa estar
   logado no GitHub). Extraia a pasta inteira.
2. Abra `Peek.exe`. Ele ainda não é assinado, então o Windows pode avisar: **Mais informações > Executar assim mesmo**.
3. Escolha como ele vai pensar, na tabela abaixo. Para o jeito padrão, cole sua chave da API do Claude, criada em [platform.claude.com](https://platform.claude.com). Ela fica no cofre do
   Windows, e o uso é cobrado pela Anthropic, à parte da assinatura.
4. Toque no mascote para ligar o microfone. Na primeira vez ele baixa cerca de 620 MB de modelos de voz.

| Jeito | Custo | Como ligar |
| --- | --- | --- |
| API do Claude, com voz e mascote | por uso; Haiku 5.5 é o mais barato | menu **Chave do Claude** e **Modelo** |
| Aplicativo do Claude, no seu plano | usa os limites do plano | menu **Usar no aplicativo do Claude**; o pedido é feito lá |
| Gemini, com a sua chave | tem opção gratuita, mas o Google pode usar os dados | menu **Modelo > Gemini** |
| Modelo no próprio computador (Ollama) | grátis, mas pede um computador bom | menu **Modelo > Outro** |

O Peek não usa o login do Claude por conta própria: a Anthropic não permite isso em programas de terceiros.

Diga **"Peek, lança 50 galões pro Mercado Bom Preço, entrega amanhã"**. Também dá para escrever: botão direito >
**Escrever um pedido**.

![O cartão de autorização ao lado de um pedido preenchido](docs/imagens/cartao.png)

## Como funciona

- **Ouvir:** a fala vira texto no próprio computador. Ele só responde a quem o chama pelo nome.
- **Ler:** os campos vêm da acessibilidade do Windows, como texto. Não há vídeo nem foto da tela.
- **Decidir:** o Claude Sonnet 5.6 escolhe o que fazer com dez ferramentas.
- **Fazer:** o código confere data, número, CPF e CNPJ, inclusive o alfanumérico, escreve e relê o campo.
- **Autorizar:** botão que não seja de navegação abre um cartão com o que está na tela. O Claude não tem como
  aprovar. Excluir, enviar, pagar e parecidos só aceitam clique, não voz.

## O que sai do computador

O texto dos pedidos e o conteúdo das janelas que ele lê vão para o modelo escolhido, por padrão a API da Anthropic. O áudio não sai nem é gravado.
Campos de senha nunca são lidos. Numa empresa, combine antes com a TI e avise quem trabalha perto do microfone.

## Pedir um relatório

**"Peek, faz um relatório de vendas por cliente"**. Você escolhe a planilha, o código agrupa e calcula todas as linhas,
e o arquivo novo do Excel fica em **Documentos > Peek**. A planilha original não é alterada.

## Lançar uma planilha

Com um perfil do programa, a IA nem é usada: o código lança linha por linha, a cerca de 3 segundos cada no teste em Windows.

```
peek diagnostico                              # confere a instalação e lista as janelas
peek novo pedidos --janela "Pedido de Venda"  # cria o perfil com a tela aberta
peek planilha pedidos pedidos.xlsx
```

Um diário lembra o que já foi salvo. Se a luz cair no meio, ele pergunta em vez de repetir o pedido.

Dois problemas comuns de ERP antigo:

- **Campos sem nome:** `peek mapear pedidos` numera os campos numa foto e você dá nome a eles uma vez.
- **Só calcula ao sair do campo:** troque `modo = "direto"` por `modo = "teclado"` no perfil.

## Rodar pelo código

Precisa de Python 3.11 ou mais novo e de Node.js.

```
npm install -g agent-desktop
pip install -e ".[assistente]"
peek
```

## Limites de hoje

- Relatórios saem como tabela, sem gráfico, e ele não edita um arquivo do Excel que já existe.
- Não preenche grade de itens: a tabela dentro do pedido em que cada linha é um produto. Campos soltos funcionam.
- Programa que desenha a própria tela, ou aberto por acesso remoto, pode não mostrar os campos.
- Se o ERP roda como administrador, o Peek precisa rodar também.

Código sob licença [MIT](LICENSE). Componentes em [LICENCAS.md](LICENCAS.md).
