#!/bin/bash
# Cria e liga um celular de teste, em português, e só devolve quando ele estiver pronto. Uso: emulador.sh 34
set -euo pipefail
imagem="system-images;android-$1;google_apis;x86_64"
sdk="$ANDROID_HOME/cmdline-tools/latest/bin"
export PATH="$ANDROID_HOME/platform-tools:$PATH"
export ANDROID_AVD_HOME="$HOME/.android/avd" # sem isto, quem cria e quem liga podem olhar pastas diferentes
mkdir -p "$ANDROID_AVD_HOME"
yes 2>/dev/null | "$sdk/sdkmanager" --licenses >/dev/null || true
"$sdk/sdkmanager" --install emulator platform-tools "$imagem" | grep -v '%' || true
echo no | "$sdk/avdmanager" create avd --force -n piko -k "$imagem" -d pixel_6
adb start-server
"$ANDROID_HOME/emulator/emulator" -avd piko -no-window -no-audio -no-boot-anim -no-snapshot \
  -gpu swiftshader_indirect -camera-back emulated -camera-front emulated -memory 4096 -cores 4 >emulador.log 2>&1 &
emulador=$!

pronto() { [ "$(timeout 10 adb shell getprop "$1" 2>/dev/null | tr -d '\r')" = 1 ]; }

# Espera o Android dizer que ligou, e desiste cedo se o emulador morreu.
ligar() {
  for _ in $(seq 1 120); do
    if pronto sys.boot_completed; then return; fi
    kill -0 $emulador 2>/dev/null || break
    sleep 3
  done
  echo "O celular de teste não ligou"
  adb devices
  tail -40 emulador.log
  exit 1
}

ligar
echo "Ligou em $SECONDS s"
adb root; sleep 3; timeout 60 adb wait-for-device
adb shell 'setprop persist.sys.locale pt-BR; setprop persist.sys.timezone America/Sao_Paulo; setprop sys.boot_completed 0; stop; start'
ligar
adb unroot; sleep 3; timeout 60 adb wait-for-device
ligar
adb shell 'input keyevent 82; svc power stayon true'
sleep 10
echo "Pronto em $SECONDS s"
adb shell 'getprop ro.build.version.release; getprop persist.sys.locale; wm size; wm density'
