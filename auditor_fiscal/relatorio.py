import csv
from pathlib import Path

from .json_api import validar_json
from .modelos import Resultado
from .xml_fiscal import validar_xml

VALIDADORES = {".xml": validar_xml, ".json": validar_json}


def auditar_pasta(pasta: Path, recursivo: bool = False) -> list[Resultado]:
    arquivos = pasta.rglob("*") if recursivo else pasta.iterdir()
    resultados = []
    for arquivo in sorted(arquivos):
        validador = VALIDADORES.get(arquivo.suffix.lower())
        if arquivo.is_file() and validador:
            resultados.append(validador(arquivo))
    return resultados


def salvar_csv(resultados: list[Resultado], saida: Path) -> None:
    # ';' e utf-8-sig fazem o arquivo abrir certinho no Excel em português
    with open(saida, mode="w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["Arquivo", "Formato", "Documento", "Status", "Qtd. erros", "Diagnóstico"])
        for r in resultados:
            writer.writerow([r.arquivo, r.formato, r.documento, r.status, len(r.erros), r.diagnostico])
