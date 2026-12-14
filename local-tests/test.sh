#!/usr/bin/env bash
set -euo pipefail

: "${AI_USAGE_WEBHOOK_URL:?Set AI_USAGE_WEBHOOK_URL for the local test instance}"

python3 scripts/manual_collector.py \
    --url "${AI_USAGE_WEBHOOK_URL}" \
    --provider codex \
    --short-used 80 \
    --long-used 45

python3 scripts/manual_collector.py \
    --url "${AI_USAGE_WEBHOOK_URL}" \
    --provider codex \
    --short-used 19 \
    --long-used 87 \
    --account-id 456456 \
    --account-label "Conta master" \
    --plan "master++" \
    --short-label dia \
    --long-label semana

python3 scripts/manual_collector.py \
    --url "${AI_USAGE_WEBHOOK_URL}" \
    --provider unknown \
    --short-used 34 \
    --long-used 87 \
    --account-id 123123 \
    --account-label "My IA" \
    --plan "free" \
    --short-label 1 \
    --long-label 2


python3 scripts/manual_collector.py \
    --url "${AI_USAGE_WEBHOOK_URL}" \
    --provider codex \
    --short-used 89 \
    --long-used 11 \
    --account-id 333221 \
    --account-label "333221" \
    --plan "top" \
    --short-label dia \
    --long-label semana