import argparse
import shlex
import tomllib
from importlib.metadata import entry_points
from pathlib import Path

from core import ModuleContext, Rejected


def build(path):
    with open(path, "rb") as source:
        config = tomllib.load(source)
    ctx = ModuleContext(config)
    modules = {entry.name: entry for entry in entry_points(group="task5.bank")}
    for name in config["modules"]["enabled"]:
        if name not in modules:
            raise Rejected(f"Плагин {name} не установлен. Выполните python -m pip install -e .")
        module = modules[name].load()()
        module.initialize(ctx)
    return ctx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(Path(__file__).with_name("config.toml")))
    args = parser.parse_args()
    try:
        ctx = build(args.config)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Ошибка запуска: {exc}\n")
    print("Банк · help — список команд · exit — выход")
    while True:
        try:
            line = input("bank> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        try:
            parts = shlex.split(line)
            if not parts:
                continue
            command, *arguments = parts
            if command == "exit":
                return
            if command == "help":
                print("\n".join(f"{key}: {fn.__doc__}" for key, fn in ctx.commands.items()))
                continue
            if command not in ctx.commands:
                raise Rejected("Неизвестная команда. Введите help.")
            from inspect import signature
            handler = ctx.commands[command]
            try:
                signature(handler).bind(*arguments)
            except TypeError as exc:
                raise Rejected(handler.__doc__) from exc
            result = handler(*arguments)
            if result is not None:
                print(result)
        except (ValueError, OSError) as exc:
            print(f"Ошибка: {exc}")


if __name__ == "__main__":
    main()
