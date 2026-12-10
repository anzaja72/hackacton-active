"""Genera un usuario de funcionario con la clave cifrada (PBKDF2-SHA256).

Uso:  .venv-qvac/bin/python scripts/crear_usuario.py <usuario> ["Nombre completo"] [--json]
Pide la clave sin mostrarla y nunca la imprime. Por defecto imprime las dos
líneas para el archivo .env; con --json imprime la entrada para config/usuarios.json.
"""
import getpass
import json
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.api.auth import hash_clave  # noqa: E402


def main(argv: list[str]) -> int:
    como_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    if not args:
        print(__doc__)
        return 2
    usuario = args[0]
    nombre = args[1] if len(args) > 1 else usuario
    clave = getpass.getpass("Clave: ")
    if len(clave) < 8 or clave != getpass.getpass("Repita la clave: "):
        print("La clave debe tener al menos 8 caracteres y coincidir en ambas entradas.", file=sys.stderr)
        return 1
    sal = secrets.token_hex(16)
    h = hash_clave(clave, sal)
    if como_json:
        print(json.dumps({"usuario": usuario, "nombre": nombre, "sal": sal, "hash": h, "rol": "funcionario"}, ensure_ascii=False, indent=2))
    else:
        print(f"FUNCIONARIO_USUARIO={usuario}")
        print(f"FUNCIONARIO_CLAVE_HASH={sal}${h}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
