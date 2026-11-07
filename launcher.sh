#!/usr/bin/env bash
# Arbor başlatıcısı (install.sh, aşağıdaki MAIN satırına kurulu main.py yolunu yazar).
# Çalışan bir Arbor varsa (açık pencere ya da hızlı başlatma) isteği Python'u başlatmadan D-Bus ile ona
# iletir: açılış yüzlerce milisaniyeden birkaç milisaniyeye iner. Yoksa Arbor'u normal başlatır.
MAIN='@MAIN@'
PY="${ARBOR_PYTHON:-python3}"

urlenc() {
    local LC_ALL=C s=$1 i c out=
    for ((i = 0; i < ${#s}; i++)); do
        c=${s:i:1}
        case $c in
            [a-zA-Z0-9.~_/-]) out+=$c ;;
            *) out+=$(printf '%%%02X' "'$c") ;;
        esac
    done
    printf '%s' "$out"
}

forward() {
    command -v busctl >/dev/null 2>&1 || return 1
    local uris=() a p
    for a in "$@"; do
        [[ $a == -* ]] && return 1          # seçenekleri yalnızca Arbor'un kendisi çözer
        p=$(realpath -sm -- "$a") || return 1
        uris+=("file://$(urlenc "$p")")
    done
    [[ ${#uris[@]} -eq 0 ]] && uris=("file://$(urlenc "$HOME")")
    busctl --user --timeout=2 call io.github.arbor /org/freedesktop/FileManager1 \
        org.freedesktop.FileManager1 ShowFolders ass "${#uris[@]}" "${uris[@]}" "${XDG_ACTIVATION_TOKEN:-}" \
        >/dev/null 2>&1
}

forward "$@" && exit 0
exec "$PY" "$MAIN" "$@"
