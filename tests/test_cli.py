import csv
from pathlib import Path

from auditor_fiscal.cli import main

AMOSTRAS = Path(__file__).resolve().parent.parent / "amostras"


def test_cli_gera_relatorio(tmp_path, capsys):
    saida = tmp_path / "relatorio.csv"
    codigo = main([str(AMOSTRAS), "-o", str(saida)])

    assert codigo == 0
    with open(saida, encoding="utf-8-sig", newline="") as f:
        linhas = list(csv.DictReader(f, delimiter=";"))
    status = {linha["Arquivo"]: linha["Status"] for linha in linhas}
    assert status["nfe_valida.xml"] == "OK"
    assert status["nfe_rejeitada_duplicidade.xml"] == "ERRO"
    assert "Resumo:" in capsys.readouterr().out


def test_modo_estrito_retorna_1(tmp_path):
    assert main([str(AMOSTRAS), "-o", str(tmp_path / "r.csv"), "--estrito"]) == 1


def test_pasta_inexistente(tmp_path):
    assert main([str(tmp_path / "nao_existe")]) == 2


def test_recursivo(tmp_path, capsys):
    sub = tmp_path / "lote" / "novembro"
    sub.mkdir(parents=True)
    (sub / "nota.xml").write_text((AMOSTRAS / "nfe_valida.xml").read_text(encoding="utf-8"), encoding="utf-8")
    saida = tmp_path / "r.csv"

    main([str(tmp_path / "lote"), "-o", str(saida)])
    assert "Nenhum arquivo" in capsys.readouterr().out  # sem -r, a subpasta é ignorada

    main([str(tmp_path / "lote"), "-o", str(saida), "-r"])
    assert len(saida.read_text(encoding="utf-8-sig").splitlines()) == 2
