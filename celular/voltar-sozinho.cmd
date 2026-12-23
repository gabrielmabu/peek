@echo off
chcp 65001 >nul
setlocal
title Piko: voltar sozinho depois do banco

rem O que este arquivo faz: pelo cabo, deixa o Piko mudar os ajustes do Android e saber qual aplicativo está na frente.
rem É com isso que ele se liga de novo quando você sai do banco. Nada é instalado neste computador.

set "PIKO=io.github.gabrielmabu.piko"
set "PASTA=%TEMP%\piko-celular"
set "ADB=%PASTA%\platform-tools\adb.exe"
set "RESPOSTA=%PASTA%\resposta.txt"
set "GOOGLE=https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
if not exist "%PASTA%" mkdir "%PASTA%"

echo.
echo   Piko: voltar sozinho depois do banco
echo   ------------------------------------
echo.
if exist "%ADB%" goto tem_programa
echo   Baixando do Google o programa que conversa com o celular...
curl.exe --fail --location --silent --show-error --output "%PASTA%\programa.zip" "%GOOGLE%" || goto sem_internet
tar.exe -xf "%PASTA%\programa.zip" -C "%PASTA%" || goto sem_internet

:tem_programa
echo.
echo   1. No celular, ligue a depuração USB. No Piko, toque em "Como liberar" para ver onde fica.
echo   2. Ligue o celular neste computador com o cabo.
echo   3. O celular vai perguntar se permite a depuração USB: toque em Permitir.
echo.
echo   Esperando o celular... Para desistir, feche esta janela.
"%ADB%" start-server >nul 2>nul
"%ADB%" -d wait-for-device || goto sem_celular
echo.
echo   Achei o celular. Liberando...

"%ADB%" -d shell pm path %PIKO% >nul 2>nul || goto sem_piko
"%ADB%" -d shell pm grant %PIKO% android.permission.WRITE_SECURE_SETTINGS >"%RESPOSTA%" 2>&1 || goto recusou
"%ADB%" -d shell appops set %PIKO% GET_USAGE_STATS allow >"%RESPOSTA%" 2>&1 || goto recusou
"%ADB%" -d shell am start -n %PIKO%/piko.celular.InicioActivity >nul 2>nul

echo.
echo   Pronto! Quando você abrir o banco, o Piko se desliga. Quando você sair, ele volta sozinho.
echo.
echo   Falta uma coisa: desligue a depuração USB no celular. Há banco que também não abre com ela ligada.
"%ADB%" kill-server >nul 2>nul
goto fim

:sem_internet
echo.
echo   Não consegui baixar o programa. Confira a internet e abra este arquivo de novo.
goto fim

:sem_celular
echo.
echo   Não consegui falar com o celular. Deixe só ele no cabo e abra este arquivo de novo.
goto fim

:sem_piko
echo.
echo   Não achei o Piko neste celular. Instale o Piko primeiro e abra este arquivo de novo.
goto fim

:recusou
echo.
echo   O celular não deixou. Nas Opções do desenvolvedor, se ele for da Xiaomi, ligue também
echo   "Depuração USB (Configurações de segurança)". Depois abra este arquivo de novo.
echo.
echo   O que ele respondeu:
type "%RESPOSTA%"
goto fim

:fim
echo.
pause
