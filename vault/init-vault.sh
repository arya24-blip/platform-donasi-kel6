#!/bin/sh
set -e

export VAULT_ADDR="http://127.0.0.1:8200"
export VAULT_TOKEN="root"

# 1. Simpan secret (API Key Payment Gateway & kunci enkripsi) di path secret/donasi
vault kv put secret/donasi \
  payment_api_key="sk_test_donasi_kel6_2026" \
  encryption_key="enc_key_donasi_kel6_aman"

# 2. Daftarkan ACL Policy Least Privilege
vault policy write donasi-policy /vault/config/donasi-policy.hcl

# 3. Buat token terbatas khusus untuk aplikasi Flask (hanya punya akses read)
vault token create -policy="donasi-policy" -ttl="24h"