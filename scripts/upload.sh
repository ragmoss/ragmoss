#!/usr/bin/env bash
# Upload a file to ragmoss, taking the bearer token from a token file
# instead of the command line.
#
# Usage: scripts/upload.sh <file> <space> [title]
#
# The token file defaults to ~/.config/ragmoss/token (override with
# RAGMOSS_TOKEN_FILE). It must contain exactly one line: the token printed
# by `ragmoss login`. Create it with the placeholder line
# __REPLACE_WITH_TOKEN__, replace that line with the printed token, and
# chmod 600 the file. The base URL defaults to http://127.0.0.1:8765
# (override with RAGMOSS_URL).
set -euo pipefail

usage() {
    echo "Usage: $0 <file> <space> [title]" >&2
    exit 2
}

if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
    usage
fi

file=$1
space=$2
title=${3:-}

if [ ! -f "$file" ]; then
    echo "upload.sh: file not found: $file" >&2
    exit 2
fi

token_file="${RAGMOSS_TOKEN_FILE:-$HOME/.config/ragmoss/token}"
base_url="${RAGMOSS_URL:-http://127.0.0.1:8765}"
base_url="${base_url%/}"

if [ ! -f "$token_file" ] || [ ! -r "$token_file" ]; then
    echo "upload.sh: token file not found or unreadable: $token_file" >&2
    exit 1
fi

# Command substitution strips trailing newlines, so a multi-line file
# still shows up as an embedded newline below.
token="$(cat -- "$token_file")"

if [ -z "${token//[[:space:]]/}" ]; then
    echo "upload.sh: token file is empty: $token_file" >&2
    exit 1
fi
case "$token" in
    *$'\n'*|*$'\r'*|*\"*|*\\*)
        echo "upload.sh: token file must contain exactly one line: $token_file" >&2
        exit 1
        ;;
esac
if [ "$token" = "__REPLACE_WITH_TOKEN__" ]; then
    echo "upload.sh: token file still contains the placeholder; replace it with the token printed by 'ragmoss login'" >&2
    exit 1
fi

curl_args=(-X POST -F "file=@$file" -F "space=$space")
if [ -n "$title" ]; then
    curl_args+=(-F "title=$title")
fi

# Pass the header through curl's config file on stdin (--config -) so the
# token never appears in the process list as a curl argument.
status=0
curl --config - "${curl_args[@]}" "$base_url/upload" <<EOF || status=$?
header = "Authorization: Bearer $token"
EOF
unset token
exit "$status"
