#!/usr/bin/env bash
# Build Onyx images with the Enterprise Edition backend removed (ADR-0014 decision 1).
# Usage: build_stripped.sh <onyx clone> <sha> <work dir>
# Mirrors the upstream MIT mirror's approach: delete backend/ee, keep an empty `ee` package so
# `is_ee_available()` returns False. web/src/app/ee is also excluded; whether web builds without it is
# checked separately.
set -euo pipefail
SRC="$1"; SHA="$2"; WORK="$3"
TREE="$WORK/tree-$SHA"
rm -rf "$TREE" && mkdir -p "$TREE"
# Only backend/ and web/ are needed. EE paths and .agents/ (which describes EE internals) are excluded at
# the archive step, so their files are never written to the work tree.
git -C "$SRC" -c core.autocrlf=false -c core.eol=lf archive "$SHA" -- backend web ':(exclude)backend/ee' ':(exclude)web/src/app/ee' | tar -x -C "$TREE"
test ! -e "$TREE/.agents"
test ! -e "$TREE/web/src/app/ee"
# No CRLF may reach shell scripts (a Windows checkout setting would otherwise convert them).
if grep -rlI $'\r$' "$TREE/backend/scripts" --include='*.sh'; then echo "CRLF in scripts" >&2; exit 1; fi
mkdir -p "$TREE/backend/ee"
: > "$TREE/backend/ee/__init__.py"
# Proof of removal: the ee directory holds exactly one empty file.
test "$(find "$TREE/backend/ee" -type f | wc -l)" -eq 1
test ! -s "$TREE/backend/ee/__init__.py"
TAG="${SHA:0:7}"
# The shipped stage (compose uses target: runtime); the Dockerfile's last stage is a dev variant.
docker build --target runtime -t "khala-onyx-backend:$TAG" -f "$TREE/backend/Dockerfile" "$TREE/backend"
docker build -t "khala-onyx-model-server:$TAG" -f "$TREE/backend/Dockerfile.model_server" "$TREE/backend"
echo "built khala-onyx-backend:$TAG khala-onyx-model-server:$TAG"
