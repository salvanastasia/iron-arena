#!/usr/bin/env bash
# Compila Iron Arena in Release, lo installa e lo avvia su un iPhone collegato.
#
#   ./scripts/run_on_iphone.sh "iPhone di Salvatore" [TEAM_ID]
#
# Requisiti: Xcode con il tuo Apple ID (Impostazioni > Account), iPhone collegato
# o sulla stessa rete e abbinato, Modalita' sviluppatore attiva sul telefono.
# Variabili opzionali: BUNDLE_ID (default com.<team>.ironarena), CONFIG (default Release).
set -euo pipefail

DEVICE_NAME="${1:-}"
TEAM_ID="${2:-${TEAM_ID:-}}"
CONFIG="${CONFIG:-Release}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROJECT="$ROOT/ios/IronArena.xcodeproj"
BUILD="$ROOT/build"

if [[ ! -d "$PROJECT" ]]; then
  echo "Progetto Xcode non trovato: lo genero con XcodeGen"
  command -v xcodegen >/dev/null || brew install xcodegen
  (cd "$ROOT/ios" && xcodegen generate)
fi

# --- dispositivo
echo "==> Cerco il dispositivo..."
DEVICES_JSON="$(mktemp)"
xcrun devicectl list devices --json-output "$DEVICES_JSON" >/dev/null
DEVICE_ID="$(/usr/bin/python3 - "$DEVICES_JSON" "$DEVICE_NAME" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
want = sys.argv[2].lower()
devs = data.get("result", {}).get("devices", [])
cands = []
for d in devs:
    props = d.get("deviceProperties", {})
    hw = d.get("hardwareProperties", {})
    if hw.get("platform") != "iOS":
        continue
    name = props.get("name", "")
    if not want or want in name.lower():
        cands.append((name, d.get("identifier"), hw.get("udid")))
for name, ident, udid in cands:
    print(f"{ident}\t{udid}\t{name}")
PY
)"
if [[ -z "$DEVICE_ID" ]]; then
  echo "Nessun iPhone trovato con nome '$DEVICE_NAME'. Dispositivi visti:"
  xcrun devicectl list devices
  exit 1
fi
CORE_ID="$(echo "$DEVICE_ID" | head -1 | cut -f1)"
UDID="$(echo "$DEVICE_ID" | head -1 | cut -f2)"
echo "    trovato: $(echo "$DEVICE_ID" | head -1 | cut -f3) ($UDID)"

# --- team di firma
if [[ -z "$TEAM_ID" ]]; then
  TEAM_ID="$(security find-certificate -a -c "Apple Development" -p 2>/dev/null \
    | openssl x509 -noout -subject 2>/dev/null | sed -n 's/.*OU *= *\([A-Z0-9]\{10\}\).*/\1/p' | head -1 || true)"
fi
if [[ -z "$TEAM_ID" ]]; then
  echo "Non trovo il Team ID. Aprilo da Xcode > Impostazioni > Account e rilancia:"
  echo "  ./scripts/run_on_iphone.sh \"$DEVICE_NAME\" TEAMID"
  exit 1
fi
BUNDLE_ID="${BUNDLE_ID:-com.$(echo "$TEAM_ID" | tr 'A-Z' 'a-z').ironarena}"
echo "==> Team $TEAM_ID, bundle $BUNDLE_ID, configurazione $CONFIG"

# --- build
xcodebuild -project "$PROJECT" -scheme IronArena -configuration "$CONFIG" \
  -destination "id=$UDID" -derivedDataPath "$BUILD" -allowProvisioningUpdates \
  DEVELOPMENT_TEAM="$TEAM_ID" PRODUCT_BUNDLE_IDENTIFIER="$BUNDLE_ID" CODE_SIGN_STYLE=Automatic \
  build | tail -n 25

APP="$BUILD/Build/Products/$CONFIG-iphoneos/IronArena.app"
[[ -d "$APP" ]] || { echo "App non trovata in $APP"; exit 1; }

# --- installazione e avvio
echo "==> Installo sull'iPhone..."
xcrun devicectl device install app --device "$CORE_ID" "$APP"
echo "==> Avvio..."
xcrun devicectl device process launch --device "$CORE_ID" "$BUNDLE_ID" || {
  echo "Se l'avvio e' bloccato: sull'iPhone vai in Impostazioni > Generali > VPN e gestione dispositivi"
  echo "e autorizza il tuo profilo sviluppatore, poi apri Iron Arena dalla Home."
}
echo "Fatto."
