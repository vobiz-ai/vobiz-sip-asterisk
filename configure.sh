#!/usr/bin/env bash
# Fills in the templates with your settings from .env and writes them to output/.
# It doesn't change your Asterisk.
set -euo pipefail
cd "$(dirname "$0")"

fail() { echo "Error: $1" >&2; exit 1; }
[ -f .env ] || fail "Copy .env.example to .env and fill it in first."

# Read a value as plain text, so characters such as $ and & in a password stay as they are.
setting() {
  local line
  line=$(grep -m1 "^$1=" .env | tr -d '\r') || fail "$1 is missing from .env."
  printf '%s' "${line#*=}"
}

check() {
  [[ "$2" =~ $3 ]] || fail "$1 in .env should be $4."
}

VOBIZ_TRUNK_ID=$(setting VOBIZ_TRUNK_ID)
VOBIZ_SIP_USERNAME=$(setting VOBIZ_SIP_USERNAME)
VOBIZ_SIP_PASSWORD=$(setting VOBIZ_SIP_PASSWORD)
VOBIZ_NUMBER=$(setting VOBIZ_NUMBER)
EXTENSION=$(setting EXTENSION)
PUBLIC_IP=$(setting PUBLIC_IP)
LOCAL_NETWORK=$(setting LOCAL_NETWORK)

ip='([0-9]{1,3}\.){3}[0-9]{1,3}'
[ "$VOBIZ_TRUNK_ID" != YOUR_TRUNK_ID ] || fail "Set VOBIZ_TRUNK_ID in .env."
check VOBIZ_TRUNK_ID "$VOBIZ_TRUNK_ID" '^[A-Za-z0-9-]+$' "only the part before .sip.vobiz.ai"
[ "$VOBIZ_SIP_USERNAME" != YOUR_SIP_USERNAME ] || fail "Set VOBIZ_SIP_USERNAME in .env."
check VOBIZ_SIP_USERNAME "$VOBIZ_SIP_USERNAME" '^[^[:space:];]+$' "your SIP username"
[ "$VOBIZ_SIP_PASSWORD" != YOUR_SIP_PASSWORD ] || fail "Set VOBIZ_SIP_PASSWORD in .env."
check VOBIZ_SIP_PASSWORD "$VOBIZ_SIP_PASSWORD" '^[^[:space:];]+$' "your SIP password, without quotes or spaces"
check VOBIZ_NUMBER "$VOBIZ_NUMBER" '^\+[1-9][0-9]{6,14}$' "a full number with + and country code"
check EXTENSION "$EXTENSION" '^[A-Za-z0-9_-]+$' "an extension such as 1001"
check PUBLIC_IP "$PUBLIC_IP" "^$ip\$" "an IP address such as 203.0.113.10"
check LOCAL_NETWORK "$LOCAL_NETWORK" "^$ip/[0-9]{1,2}\$" "a network such as 192.168.0.0/16"

umask 077 # The files hold your SIP password, so only you can read them.
mkdir -p output
for template in templates/*.conf; do
  text=$(<"$template")
  for name in VOBIZ_TRUNK_ID VOBIZ_SIP_USERNAME VOBIZ_SIP_PASSWORD VOBIZ_NUMBER EXTENSION PUBLIC_IP LOCAL_NETWORK; do
    text=${text//"{{$name}}"/"${!name}"}
  done
  printf '%s\n' "$text" > "output/$(basename "$template")"
done
echo "Done. Your files are in output/:"
ls output
