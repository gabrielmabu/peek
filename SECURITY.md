# Segurança

O Piko usa o mouse, o teclado e os programas da pessoa e, no Android, os aplicativos dela. Falhas que façam ele agir sem
autorização são prioridade.

**Para avisar em particular:** em [Security](https://github.com/gabrielmabu/piko/security), use **Report a
vulnerability**. Não abra uma issue pública antes de haver correção.

Interessa saber, principalmente:

- texto numa tela, e-mail ou página que leve o Piko a agir sem o pedido da pessoa;
- salvar, enviar, comprar ou apagar sem o cartão, ou cartão que mostre algo diferente do que será feito;
- um "sempre" que passe do que foi liberado: outro arquivo, outra aba, outra data, ou que valha depois de tirado;
- leitura de senha ou de gerenciador de senha e, no computador, de site de banco;
- arquivo lido, movido, anexado ou executado sem autorização, ou uma arrumação que perca um arquivo;
- microfone aberto quando a pessoa não chamou, com o Gemini ouvindo;
- alguém na mesma rede que consiga ler ou mandar pedidos sem o QR code do celular;
- dado que saia do computador ou do celular para um lugar que a pessoa não escolheu;
- no Piko para Android, um jeito de ele ou outro aplicativo apertar o botão do cartão no lugar da pessoa;
- no Piko para Android, mensagem que saia sem perguntar num aplicativo que a pessoa não liberou, ou com dinheiro, código
  ou endereço de site;
- na ponte entre o Claude e o Android, alguém sem a chave que alcance um celular, ou algo que passe por ela e fique
  guardado;
- no Piko para Android, uma atualização que entre com outra assinatura, ou com versão mais velha;
- no Piko para Android, mensagem agendada que saia com outro texto, para outra pessoa ou duas vezes, ou pagamento agendado;
- no Piko para Android, notificação que dê ordem ao Piko, ou resposta por ela que saia sem as regras de um envio;
- no Piko para Android, a localização indo para fora do celular;
- a liberação, pelo Wi-Fi ou pelo cabo, usada para algo além de o Piko se ligar, continuar ligado, desligar a depuração e se
  atualizar.

## O que a liberação do Android permite

Ela é opcional, feita pela própria pessoa, e acaba quando o aplicativo é desinstalado. O Piko roda uma lista fixa de comandos
do Android sobre si mesmo, que está em `celular/nucleo/src/main/kotlin/piko/nucleo/Preparo.kt`. A chave do pareamento fica no
celular, e a depuração por Wi-Fi é desligada no fim.

Só a versão mais recente recebe correções.
