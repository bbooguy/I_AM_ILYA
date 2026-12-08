#!/bin/bash
set -euo pipefail

export PATH="$PATH:$HOME/.docker/bin:/Applications/Docker.app/Contents/Resources/bin:/usr/local/bin:/opt/homebrew/bin"

browser_waiter=

cleanup() {
    local status=$?
    if [[ -n "$browser_waiter" ]]; then
        kill "$browser_waiter" 2>/dev/null || true
        wait "$browser_waiter" 2>/dev/null || true
    fi
    if [[ $status -ne 0 && $status -ne 130 && -t 0 ]]; then
        read -r -p "Нажмите Enter, чтобы закрыть окно. " || true
    fi
}
trap cleanup EXIT
trap 'exit 130' INT

open_when_ready() {
    local task_port=$1 published url
    while true; do
        if published=$(docker compose port task "$task_port" 2>/dev/null); then
            url="http://localhost:${published##*:}/"
            if curl --noproxy '*' -fsS --max-time 2 "${url}health" >/dev/null 2>&1; then
                printf 'Интерфейс доступен по адресу %s\n' "$url"
                open "$url" || true
                return
            fi
        fi
        sleep 2
    done
}

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

cd -- "$(dirname -- "$0")"
[[ -f docker-compose.yml ]] || fail "Положите start.command в папку с docker-compose.yml."

if [[ ! -f .env ]]; then
    [[ -f .env.example ]] || fail "Файл .env.example отсутствует. Распакуйте архив целиком."
    cp -n .env.example .env
fi

engine=$(docker info --format '{{.OSType}}' 2>/dev/null) || engine=
if [[ -z "$engine" ]]; then
    printf '%s\n' "Запускаю Docker Desktop..."
    open -a Docker || fail "Установите Docker Desktop для macOS и повторите запуск."
    for ((attempt = 0; attempt < 60; attempt++)); do
        if engine=$(docker info --format '{{.OSType}}' 2>/dev/null) && [[ -n "$engine" ]]; then
            break
        fi
        sleep 2
    done
    [[ -n "$engine" ]] || fail "Docker Desktop не запустился. Проверьте его окно и повторите попытку."
fi

docker compose version >/dev/null 2>&1 || fail "Для проекта нужен Docker Compose v2."
[[ "$engine" == linux ]] || fail "Docker должен быть в режиме Linux-контейнеров."

task_port=$(docker compose config --environment | sed -n 's/^TASK_PORT=//p')
[[ -n "$task_port" ]] || fail "Укажите TASK_PORT в файле .env."
open_when_ready "$task_port" &
browser_waiter=$!

printf '%s\n' "Собираю и запускаю три сервиса. Для остановки нажмите Ctrl+C в этом окне."
docker compose up --build
