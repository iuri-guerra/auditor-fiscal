import argparse
import sys
from pathlib import Path

from . import __version__
from .cstat import TABELA_CSTAT, consultar_cstat
from .relatorio import auditar_pasta, salvar_csv


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="auditor_fiscal",
        description="Audita XMLs fiscais (NF-e, NFC-e, NFS-e) e payloads JSON de APIs de emissão.",
    )
    parser.add_argument("entrada", nargs="?", default="amostras",
                        help="pasta com os arquivos .xml/.json (padrão: amostras)")
    parser.add_argument("-o", "--saida", default="relatorio_auditoria.csv",
                        help="caminho do relatório CSV (padrão: relatorio_auditoria.csv)")
    parser.add_argument("-r", "--recursivo", action="store_true",
                        help="inclui as subpastas")
    parser.add_argument("--estrito", action="store_true",
                        help="encerra com código 1 se algum arquivo tiver erro (útil em CI)")
    parser.add_argument("--cstat", metavar="CODIGO",
                        help="explica um código de status da SEFAZ (ex.: --cstat 539) ou lista todos (--cstat todos)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def explicar_cstat(codigo: str) -> int:
    if codigo.lower() == "todos":
        for info in TABELA_CSTAT.values():
            print(f"{info.codigo}  [{info.tipo}] {info.descricao}")
        return 0

    info = consultar_cstat(codigo)
    if info is None:
        print(f"cStat {codigo} ainda não está na tabela. Use --cstat todos para ver os códigos conhecidos.")
        return 1
    print(f"cStat {info.codigo} [{info.tipo}]")
    print(f"Motivo:   {info.descricao}")
    print(f"Sugestão: {info.sugestao}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = criar_parser().parse_args(argv)
    if args.cstat:
        return explicar_cstat(args.cstat)

    pasta = Path(args.entrada)

    if not pasta.is_dir():
        print(f"Pasta '{pasta}' não encontrada. Informe uma pasta com arquivos .xml ou .json.", file=sys.stderr)
        return 2

    resultados = auditar_pasta(pasta, recursivo=args.recursivo)
    if not resultados:
        print(f"Nenhum arquivo .xml ou .json encontrado em '{pasta}'.")
        return 0

    for r in resultados:
        print(f"[{r.status:^6}] {r.arquivo} ({r.documento})")
        for erro in r.erros:
            print(f"           - {erro}")
        for aviso in r.avisos:
            print(f"           ! {aviso}")

    salvar_csv(resultados, Path(args.saida))

    com_erro = sum(1 for r in resultados if r.status == "ERRO")
    com_alerta = sum(1 for r in resultados if r.status == "ALERTA")
    ok = len(resultados) - com_erro - com_alerta
    print(f"\nResumo: {len(resultados)} arquivo(s) | {ok} OK | {com_alerta} com alerta | {com_erro} com erro")
    print(f"Relatório salvo em: {args.saida}")

    return 1 if args.estrito and com_erro else 0
