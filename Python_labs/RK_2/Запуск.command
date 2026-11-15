#!/bin/bash
cd -- "$(dirname -- "$0")" || exit 1
python="$HOME/streamlit-env/bin/python"
if [[ ! -x "$python" ]]; then
    printf 'Не найден Python в %s\n' "$python" >&2
    exit 1
fi
exec "$python" -m streamlit run app.py
