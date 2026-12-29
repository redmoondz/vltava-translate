#!/bin/zsh
set -eu
cd "${0:A:h:h}"
unset AZURE_TRANSLATOR_KEY AZURE_TRANSLATOR_REGION
exec .venv/bin/python bridge.py
