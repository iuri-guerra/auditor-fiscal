import csv
import io
from pathlib import Path

from .json_api import validar_json
from .modelos import Resultado
from .sugestoes import separar_sugestao
from .xml_fiscal import validar_xml

VALIDADORES = {".xml": validar_xml, ".json": validar_json}
CABECALHO = ["Arquivo", "Formato", "Documento", "Status", "Qtd. erros", "Qtd. alertas", "Diagnóstico",
             "Sugestões de correção"]


def auditar_pasta(pasta: Path, recursivo: bool = False) -> list[Resultado]:
    arquivos = pasta.rglob("*") if recursivo else pasta.iterdir()
    resultados = []
    for arquivo in sorted(arquivos):
        validador = VALIDADORES.get(arquivo.suffix.lower())
        if arquivo.is_file() and validador:
            resultados.append(validador(arquivo))
    return resultados


def _escrever_csv(destino, resultados: list[Resultado]) -> None:
    # ';' faz o arquivo abrir certinho no Excel em português
    writer = csv.writer(destino, delimiter=";")
    writer.writerow(CABECALHO)
    for r in resultados:
        problemas, sugestoes = [], []
        mensagens = r.erros + r.avisos
        for i, mensagem in enumerate(mensagens):
            problema, sugestao = separar_sugestao(mensagem)
            problemas.append(problema if i < len(r.erros) else f"[Alerta] {problema}")
            if sugestao and sugestao not in sugestoes:
                sugestoes.append(sugestao)
        diagnostico = " | ".join(problemas) or "Sem inconsistências"
        writer.writerow([r.arquivo, r.formato, r.documento, r.status, len(r.erros), len(r.avisos),
                         diagnostico, " | ".join(sugestoes)])


def salvar_csv(resultados: list[Resultado], saida: Path) -> None:
    # utf-8-sig (com BOM) para o Excel reconhecer os acentos
    with open(saida, mode="w", newline="", encoding="utf-8-sig") as f:
        _escrever_csv(f, resultados)


def gerar_csv_bytes(resultados: list[Resultado]) -> bytes:
    """Gera o mesmo relatório do salvar_csv, mas em memória (usado no app web)."""
    buffer = io.StringIO(newline="")
    _escrever_csv(buffer, resultados)
    return buffer.getvalue().encode("utf-8-sig")
