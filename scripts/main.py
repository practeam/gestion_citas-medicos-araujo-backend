
import os

def mostrar_arbol(ruta, nivel=0, excluir=None):
    if excluir is None:
        excluir = {
            "__pycache__",
            ".git",
            ".venv",
            "venv",
            "node_modules",
            ".idea",
            ".vscode"
        }

    try:
        elementos = sorted(os.listdir(ruta))

        elementos = [
            elemento for elemento in elementos
            if elemento not in excluir
        ]

        for indice, elemento in enumerate(elementos):
            ruta_completa = os.path.join(ruta, elemento)

            es_ultimo = indice == len(elementos) - 1

            conector = "└── " if es_ultimo else "├── "
            print("    " * nivel + conector + elemento)

            if os.path.isdir(ruta_completa):
                mostrar_arbol(ruta_completa, nivel + 1, excluir)

    except PermissionError:
        print("    " * nivel + "└── [Sin permisos]")


if __name__ == "__main__":
    ruta_proyecto = os.getcwd()

    print(f"\nESTRUCTURA DEL PROYECTO: {ruta_proyecto}\n")
    print(os.path.basename(ruta_proyecto) + "/")

    mostrar_arbol(ruta_proyecto)

