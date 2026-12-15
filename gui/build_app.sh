#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
APP_NAME="NxNative"
DIST_DIR="$SCRIPT_DIR/dist"
APP_BUNDLE="$DIST_DIR/$APP_NAME.app"
BUILD_NUMBER="${BUILD_NUMBER:-$(date -u +%Y%m%d%H%M)}"
APP_VERSION="${APP_VERSION:-1.0.${BUILD_NUMBER}}"
MAKE_DMG="${MAKE_DMG:-0}"
BUNDLE_REPO="${BUNDLE_REPO:-1}"

SWIFT_ARGS=()
for arg in "$@"; do
    if [[ "$arg" == "--dmg" ]]; then
        MAKE_DMG=1
    else
        SWIFT_ARGS+=("$arg")
    fi
done

echo "Building NxNativeGUI (release, version ${APP_VERSION}, build ${BUILD_NUMBER})..."
swift build --package-path "$SCRIPT_DIR" -c release ${SWIFT_ARGS[@]+"${SWIFT_ARGS[@]}"}

BIN_DIR="$(swift build --package-path "$SCRIPT_DIR" -c release ${SWIFT_ARGS[@]+"${SWIFT_ARGS[@]}"} --show-bin-path)"
EXECUTABLE="$BIN_DIR/NxNativeGUI"
if [[ ! -x "$EXECUTABLE" ]]; then
    echo "Error: expected executable at $EXECUTABLE" >&2
    exit 1
fi

rm -rf "$APP_BUNDLE"
mkdir -p "$APP_BUNDLE/Contents/MacOS" "$APP_BUNDLE/Contents/Resources"
cp "$EXECUTABLE" "$APP_BUNDLE/Contents/MacOS/$APP_NAME"
chmod +x "$APP_BUNDLE/Contents/MacOS/$APP_NAME"

# Build AppIcon.icns directly via make_icon.swift
swift "$SCRIPT_DIR/make_icon.swift" "$APP_BUNDLE/Contents/Resources/AppIcon.icns"

# Bundle the build-required repository files as a single compressed archive so users
# do not need a separate GitHub clone and ad-hoc codesign never modifies native tools.
if [[ "$BUNDLE_REPO" == "1" ]]; then
    python3 "$SCRIPT_DIR/bundle_repo.py" \
        "$REPO_ROOT" \
        "$APP_BUNDLE/Contents/Resources/nxnative-repo.tar.gz" \
        "$APP_BUNDLE/Contents/Resources/nxnative-repo.stamp"
fi

# The privacy usage strings a packed game app carries (dm/mac/pack_app.py info_plist; NSMicrophoneUsageDescription when the game takes audio input).
# A game started from here runs as this app's child, so macOS holds this app responsible for its Bluetooth (DM_SW2), microphone (DM_MIC) and
# local network (DM_NETWORK=lan) requests and reads the strings from this Info.plist, not the game's: without the Bluetooth or microphone
# string, macOS ends the game at its first request for it (docs/frontends.md, Privacy permissions on Mac; dm/tools/tests/test_gui_app.py).
cat > "$APP_BUNDLE/Contents/Info.plist" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>nxnative</string>
    <key>CFBundleDisplayName</key>
    <string>nxnative</string>
    <key>CFBundleIdentifier</key>
    <string>org.nxnative.gui</string>
    <key>CFBundleVersion</key>
    <string>${BUILD_NUMBER}</string>
    <key>CFBundleShortVersionString</key>
    <string>${APP_VERSION}</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleExecutable</key>
    <string>NxNative</string>
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
    <key>LSMinimumSystemVersion</key>
    <string>15.0</string>
    <key>LSApplicationCategoryType</key>
    <string>public.app-category.games</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>NSBluetoothAlwaysUsageDescription</key>
    <string>Games started from nxnative connect Switch 2 Joy-Con and Pro Controllers over Bluetooth.</string>
    <key>NSMicrophoneUsageDescription</key>
    <string>Games started from nxnative use the microphone for in-game audio input.</string>
    <key>NSLocalNetworkUsageDescription</key>
    <string>Games started from nxnative find other players on this Wi-Fi for local play.</string>
    <key>NSBonjourServices</key>
    <array>
        <string>_http._tcp</string>
    </array>
</dict>
</plist>
EOF

# Fork (quarrel07/nxnative): record the checkout and the commit this app is built from, so its updater asks the checkout
# (gui/fork_update.sh, NxNativeCore/ForkUpdater.swift) instead of downloading seedds' release over it.
if [[ -x "$SCRIPT_DIR/fork_update.sh" ]] && FORK_COMMIT="$(git -C "$REPO_ROOT" rev-parse HEAD 2>/dev/null)"; then
    /usr/libexec/PlistBuddy -c "Add :NxForkCheckout string $REPO_ROOT" -c "Add :NxForkCommit string $FORK_COMMIT" "$APP_BUNDLE/Contents/Info.plist"
fi

# Fork: sign with a certificate made on this Mac, so every rebuild is the same app to macOS. An ad-hoc signature's designated
# requirement is the build's own hash, so after each update macOS forgot the Documents access granted to the last build and asked
# again. The certificate lives in its own keychain file with its own random password (not in the login keychain, not in the search
# list), and codesign may use its key without asking, so signing never shows a prompt. NXNATIVE_SIGN_IDENTITY=- signs ad-hoc as before;
# if anything here fails, the build signs ad-hoc too.
local_sign_identity() {
    local dir="$HOME/Library/Application Support/nxnative/signing"
    local kc="$dir/signing.keychain-db" pwfile="$dir/keychain-password" name="nxnative local signing"
    if [[ ! -f "$kc" || ! -s "$pwfile" ]]; then
        rm -rf "$dir" && mkdir -p "$dir" && chmod 700 "$dir" || return 1
        local tmp; tmp="$(mktemp -d "${TMPDIR:-/tmp}/nxnative-sign.XXXXXX")" || return 1
        local pw; pw="$(/usr/bin/openssl rand -hex 24)" || return 1
        printf '%s\n' "$pw" > "$pwfile" && chmod 600 "$pwfile"
        printf '[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n[dn]\nCN=%s\n[ext]\nbasicConstraints=critical,CA:false\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=critical,codeSigning\n' "$name" > "$tmp/cert.cnf"
        /usr/bin/openssl req -x509 -newkey rsa:2048 -nodes -keyout "$tmp/key.pem" -out "$tmp/cert.pem" -days 36500 -config "$tmp/cert.cnf" >/dev/null 2>&1 \
            && /usr/bin/openssl pkcs12 -export -inkey "$tmp/key.pem" -in "$tmp/cert.pem" -out "$tmp/id.p12" -passout "pass:$pw" -name "$name" >/dev/null 2>&1 \
            && security create-keychain -p "$pw" "$kc" >/dev/null 2>&1 \
            && security set-keychain-settings "$kc" \
            && security unlock-keychain -p "$pw" "$kc" \
            && security import "$tmp/id.p12" -k "$kc" -P "$pw" -T /usr/bin/codesign >/dev/null 2>&1 \
            && security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$pw" "$kc" >/dev/null 2>&1
        local rc=$?
        rm -rf "$tmp"
        if (( rc != 0 )); then rm -rf "$dir"; return 1; fi
    fi
    security unlock-keychain -p "$(cat "$pwfile")" "$kc" >/dev/null 2>&1 || return 1
    security find-identity -p codesigning "$kc" 2>/dev/null | awk -v n="\"$name\"" 'index($0, n) {print $2; exit}'
}
SIGN_KC="$HOME/Library/Application Support/nxnative/signing/signing.keychain-db"
SIGN_ID=""
if [[ "${NXNATIVE_SIGN_IDENTITY:-}" != "-" ]]; then SIGN_ID="$(local_sign_identity || true)"; fi
if [[ -n "$SIGN_ID" ]] && codesign --force --deep --keychain "$SIGN_KC" --sign "$SIGN_ID" "$APP_BUNDLE" >/dev/null 2>&1; then
    echo "Signed with the local certificate ($SIGN_ID)"
else
    # Ad-hoc sign so macOS Gatekeeper / launch services accept the bundle locally.
    codesign --force --deep --sign - "$APP_BUNDLE" >/dev/null 2>&1 || true
fi
touch "$APP_BUNDLE"

echo "Packaged app: $APP_BUNDLE"

if [[ "$MAKE_DMG" == "1" ]]; then
    DMG_NAME="${APP_NAME}-${APP_VERSION}.dmg"
    DMG_PATH="$DIST_DIR/$DMG_NAME"
    STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/nxnative-dmg.XXXXXX")"
    trap 'rm -rf "$STAGE_DIR"' EXIT

    cp -R "$APP_BUNDLE" "$STAGE_DIR/$APP_NAME.app"
    ln -s /Applications "$STAGE_DIR/Applications"

    rm -f "$DMG_PATH"
    hdiutil create \
        -volname "nxnative ${APP_VERSION}" \
        -srcfolder "$STAGE_DIR" \
        -ov \
        -format UDZO \
        "$DMG_PATH" >/dev/null

    echo "Packaged DMG: $DMG_PATH"
fi

echo "Run with: open \"$APP_BUNDLE\""
