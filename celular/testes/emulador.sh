#!/bin/bash
# Cria e liga um celular de teste, em português, e só devolve quando ele estiver pronto. Uso: emulador.sh 34
set -euo pipefail
imagem="system-images;android-$1;google_apis;x86_64"
sdk="$ANDROID_HOME/cmdline-tools/latest/bin"
export PATH="$ANDROID_HOME/platform-tools:$PATH"
yes 2>/dev/null | "$sdk/sdkmanager" --licenses >/dev/null || true
"$sdk/sdkmanager" --install emulator platform-tools "$imagem" >/dev/null
echo no | "$sdk/avdmanager" create avd --force -n piko -k "$imagem" -d pixel_6 >/dev/null
"$ANDROID_HOME/emulator/emulator" -avd piko -no-window -no-audio -no-boot-anim -no-snapshot -no-metrics \
  -gpu swiftshader_indirect -camera-back emulated -camera-front emulated -memory 4096 -cores 4 >emulador.log 2>&1 &

ligou() {
  timeout 300 adb wait-for-device shell 'while [ "$(getprop sys.boot_completed)" != 1 ]; do sleep 1; done'
}
ligou
adb root >/dev/null; sleep 3; adb wait-for-device
adb shell 'setprop persist.sys.locale pt-BR; setprop persist.sys.timezone America/Sao_Paulo; setprop sys.boot_completed 0; stop; start'
ligou
adb unroot >/dev/null; sleep 3; adb wait-for-device
adb shell 'while ! pm path android >/dev/null 2>&1; do sleep 1; done; input keyevent 82; svc power stayon true'
sleep 10
adb shell 'getprop ro.build.version.release; getprop persist.sys.locale; wm size; wm density'
