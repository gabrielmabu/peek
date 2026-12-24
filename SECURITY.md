# Segurança

O Piko vê a tela, toca e escreve nos aplicativos da pessoa. Falhas que façam ele agir sem autorização são prioridade.

**Para avisar em particular:** em [Security](https://github.com/gabrielmabu/piko/security), use **Report a
vulnerability**. Não abra uma issue pública antes de haver correção.

Interessa saber, principalmente:

- texto numa tela, notificação ou página que leve o Piko a agir sem o pedido da pessoa;
- enviar, pagar, publicar ou apagar sem o cartão, ou cartão que mostre algo diferente do que será feito;
- um jeito de ele ou outro aplicativo apertar o botão do cartão no lugar da pessoa;
- mensagem que saia sem perguntar num aplicativo que a pessoa não liberou, ou com dinheiro, código ou endereço de site;
- mensagem agendada que saia com outro texto, para outra pessoa ou duas vezes, ou pagamento agendado;
- resposta pela notificação que saia sem as regras de um envio;
- o Atendente respondendo a quem não foi escolhido, fora do que a pessoa deixou, ou obedecendo a uma ordem do cliente;
- um **sempre** que passe do que foi liberado: outro aplicativo, outra rotina, dinheiro ou apagar;
- leitura de senha, de gerenciador de senhas ou de aplicativo de código;
- microfone aberto quando a pessoa não chamou;
- na ponte entre o Claude e o celular, alguém sem a chave que alcance um aparelho, ou algo que passe por ela e fique
  guardado;
- uma atualização que entre com outra assinatura, ou com versão mais velha;
- a localização, ou outro dado, indo para um lugar que a pessoa não escolheu;
- a liberação, pelo Wi-Fi ou pelo cabo, usada para algo além de o Piko se ligar, continuar ligado, desligar a depuração e se
  atualizar.

## O que a liberação do Android permite

Ela é opcional, feita pela própria pessoa, e acaba quando o aplicativo é desinstalado. O Piko roda uma lista fixa de comandos
do Android sobre si mesmo, que está em `celular/nucleo/src/main/kotlin/piko/nucleo/Preparo.kt`. A chave do pareamento fica no
celular, e a depuração por Wi-Fi é desligada no fim.

Só a versão mais recente recebe correções.
