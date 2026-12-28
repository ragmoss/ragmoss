#!/usr/bin/env bash
# Upload a file to ragmoss, taking the Authorization header from a
# header file instead of the command line.
#
# Usage: scripts/upload.sh <file> <space> [title]
#
# The header file defaults to ~/.config/ragmoss/token_header
# (override with RAGMOSS_TOKEN_HEADER_FILE). It must contain exactly
# one line: Authorization: Bearer <your_token_here>. Replace the
# placeholder with the token printed by `ragmoss login`, and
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

header_file="${RAGMOSS_TOKEN_HEADER_FILE:-$HOME/.config/ragmoss/token_header}"
base_url="${RAGMOSS_URL:-http://127.0.0.1:8765}"
base_url="${base_url%/}"

if [ ! -f "$header_file" ] || [ ! -r "$header_file" ]; then
    echo "upload.sh: header file not found or unreadable: $header_file" >&2
    exit 1
fi

# Command substitution strips trailing newlines, so a multi-line file
# still shows up as an embedded newline below.
header_line="$(cat -- "$header_file")"

if [ -z "${header_line//[[:space:]]/}" ]; then
    echo "upload.sh: header file is empty: $header_file" >&2
    exit 1
fi
case "$header_line" in
    *$'\n'*|*$'\r'*|*\"*|*\\*)
        echo "upload.sh: header file must contain exactly one line: $header_file" >&2
        exit 1
        ;;
esac
if [ "$header_line" = "Authorization: Bearer <your_token_here>" ] || [ "$header_line" = "__REPLACE_WITH_TOKEN__" ]; then
    echo "upload.sh: header file still contains the placeholder; replace it with the token printed by 'ragmoss login'" >&2
    exit 1
fi
case "$header_line" in
    "Authorization: Bearer "?*)
        value="${header_line#Authorization: Bearer }"
        ;;
    *)
        echo "upload.sh: header file must start with 'Authorization: Bearer ': $header_file" >&2
        exit 1
        ;;
esac
if [ -z "${value//[[:space:]]/}" ]; then
    echo "upload.sh: header file has an empty token value: $header_file" >&2
    exit 1
fi
case "$value" in
    *\"*|*\\*)
        echo "upload.sh: header file token value must not contain quotes or backslashes: $header_file" >&2
        exit 1
        ;;
esac

curl_args=(-X POST -F "file=@$file" -F "space=$space")
if [ -n "$title" ]; then
    curl_args+=(-F "title=$title")
fi

# Pass the header from the header file with -H @ so the token never
# appears as a curl argument.
status=0
curl -H @"$header_file" "${curl_args[@]}" "$base_url/upload" || status=$?
unset header_line value
exit "$status"
