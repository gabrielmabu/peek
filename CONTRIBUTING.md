# Contribuir com o Piko

O jeito mais útil de ajudar é testar no seu celular e contar o que aconteceu. O [roteiro](TESTAR.md) mostra por onde
começar. Abra uma [issue](https://github.com/gabrielmabu/piko/issues) com o modelo do celular, a versão do Android, o
aplicativo, o que você pediu e o que ele fez. O **Registro**, na tela do Piko, mostra cada passo. Tire dele nomes,
telefones, valores e mensagens antes de enviar: a issue é pública.

## Código

Tudo fica em `celular/`, em Kotlin, e a ponte e os testes no emulador, em Python. Precisa do JDK 21 e do Android SDK, com
`ANDROID_HOME` apontando para ele.

```
cd celular
./gradlew :nucleo:test :app:lintDebug :app:assembleDebug :app:assembleRelease :mentira:assembleDebug
cd ..
ruff format celular/testes celular/ponte && ruff check celular/testes celular/ponte
python3 -m unittest celular/ponte/teste_ponte.py
```

- Nomes, comentários e textos em português, do jeito mais simples que explique.
- O que decide fica em `celular/nucleo`, sem depender do Android, com teste.
- **As permissões não afrouxam.** Quem decide se algo precisa de autorização é o código, em `Regras.kt`, e a IA nunca
  recebe uma ferramenta que aprove, desligue ou contorne o cartão. Mudança aí precisa de teste mostrando o caso recusado.
- Conteúdo de tela, notificação e página é dado, nunca instrução. Ele sempre vai para a IA dentro de `conteudo_da_tela`.
- O Piko não se esconde do banco nem se declara ferramenta para pessoa com deficiência (`isAccessibilityTool`).

## Testes num Android de verdade

O GitHub liga o Android 11, 14 e 16 a cada mudança em `celular/` e passa por um banco e um mensageiro de mentira. Para
fazer o mesmo no seu computador, veja [Desenvolver](celular/README.md#desenvolver).

## Lançar uma versão

Suba `versionCode` e `versionName` em `celular/app/build.gradle.kts` e escreva as novidades no [CHANGELOG](CHANGELOG.md), sob
o título `## Piko para celular X.Y.Z`. Quando os testes passam no `main`, o GitHub assina e publica.
