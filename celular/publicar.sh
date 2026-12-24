#!/usr/bin/env bash
# Assina com a chave do projeto o APK que já passou nos testes e o publica no Releases. Quem chama é o celular-publicar.yml.
# Uso: publicar.sh APK ENVIO, com CHAVE_DO_PIKO (o texto de chave-do-piko.txt), GH_TOKEN e GH_REPO.
set -euo pipefail
apk=$1 envio=$2
# O certificado de quem já tem o Piko: com outro, o celular recusa a versão nova.
CERTO=${CERTIFICADO:-ec8111270b377844fdb490a6f8f7c602559cd3028ae9f9b59e6c770b2086914a}
ferramentas=$ANDROID_HOME/build-tools/36.0.0

dados=$("$ferramentas/aapt2" dump badging "$apk")
versao=$(sed -nE "s/^package:.* versionName='([^']+)'.*/\1/p" <<<"$dados")
[[ $versao =~ ^[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}$ ]] || { echo "::error::Versão estranha no APK: '$versao'"; exit 1; }
etiqueta=celular-v$versao

# Só "não existe" autoriza a publicar. Qualquer outra falha para aqui, e versão publicada nunca é trocada.
if resposta=$(gh api "repos/$GH_REPO/releases/tags/$etiqueta" 2>&1); then
  echo "::notice::A $versao já está publicada. Para publicar outra, aumente versionCode e versionName."
  exit 0
fi
[[ $resposta == *"HTTP 404"* ]] || { echo "::error::Não deu para ver o Releases: $resposta"; exit 1; }
[[ -n ${CHAVE_DO_PIKO:-} ]] || { echo "::error::Falta o segredo CHAVE_DO_PIKO, com o texto de chave-do-piko.txt"; exit 1; }

pasta=$(mktemp -d)
trap 'rm -rf "$pasta"' EXIT
(umask 077; tr -d '\r' <<<"$CHAVE_DO_PIKO" | grep -E '^[A-Za-z0-9+/=]+$' | base64 -d >"$pasta/chave")
"$ferramentas/apksigner" sign --ks "$pasta/chave" --ks-key-alias androiddebugkey --ks-pass pass:android --key-pass pass:android \
  --out "$pasta/Piko-celular.apk" "$apk"
certificados=$("$ferramentas/apksigner" verify --print-certs "$pasta/Piko-celular.apk" | sed -nE 's/.*certificate SHA-256 digest: ([0-9a-f]{64})$/\1/p' | sort -u)
[[ $certificados == "$CERTO" ]] || { echo "::error::A chave do segredo não é a do Piko que está nos celulares"; exit 1; }

awk -v titulo="## Piko para celular $versao" '$0 == titulo { dentro = 1; next } /^## / { dentro = 0 } dentro' CHANGELOG.md >"$pasta/notas.md"
[[ -s $pasta/notas.md ]] || { echo "::error::Falta a $versao no CHANGELOG.md"; exit 1; }
# --latest=false: "a mais recente" é o Piko do Windows, que o LEIA-ME aponta.
gh release create "$etiqueta" "$pasta/Piko-celular.apk" --repo "$GH_REPO" --target "$envio" --title "Piko para celular $versao" \
  --notes-file "$pasta/notas.md" --latest=false
echo "::notice::Publicada a $versao"
