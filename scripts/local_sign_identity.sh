#!/usr/bin/env bash
# Fork: the certificate this Mac signs NxNative.app and the game apps with, so a rebuilt app stays the same app to macOS. An ad-hoc signature's
# designated requirement is the build's own hash, so after each rebuild macOS forgot what was granted to the last one (Documents access,
# App Management, a game's Bluetooth or microphone answer) and asked again. Made once: a self-signed code signing certificate in its own keychain
# file with its own random password (not the login keychain, not in the search list), with codesign allowed to use its key without asking, so
# signing never shows a prompt. Prints the identity's SHA-1, which codesign takes with --keychain "$NXNATIVE_SIGN_KEYCHAIN"; prints nothing and
# fails when it cannot, and the callers then sign ad-hoc. Run it, or source it for local_sign_identity.
NXNATIVE_SIGN_KEYCHAIN="$HOME/Library/Application Support/nxnative/signing/signing.keychain-db"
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

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    id="$(local_sign_identity)" && [[ -n "$id" ]] && echo "$id"
fi
