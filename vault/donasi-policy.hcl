# Least Privilege Policy untuk Aplikasi Platform Donasi (Kelompok 6)
# Aplikasi hanya diizinkan MEMBACA secret pada path secret/data/donasi

path "secret/data/donasi" {
  capabilities = ["read"]
}

# Tolak eksplisit akses ke secret lain atau penghapusan
path "secret/metadata/donasi" {
  capabilities = ["deny"]
}
