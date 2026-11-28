from auditor_fiscal.cli import main
from auditor_fiscal.cstat import TABELA_CSTAT, consultar_cstat


def test_consulta_codigo_conhecido():
    info = consultar_cstat("539")
    assert info.tipo == "Rejeição"
    assert "chave" in info.descricao.lower()


def test_consulta_aceita_int_e_zeros_a_esquerda():
    assert consultar_cstat(204) == consultar_cstat("0204") == TABELA_CSTAT["204"]


def test_consulta_codigo_desconhecido():
    assert consultar_cstat("12345") is None
    assert consultar_cstat(None) is None


def test_todos_os_codigos_tem_sugestao():
    for info in TABELA_CSTAT.values():
        assert info.descricao and info.sugestao


def test_cli_explica_cstat(capsys):
    assert main(["--cstat", "204"]) == 0
    saida = capsys.readouterr().out
    assert "Duplicidade" in saida and "Sugestão" in saida


def test_cli_cstat_desconhecido(capsys):
    assert main(["--cstat", "12345"]) == 1


def test_cli_lista_todos(capsys):
    assert main(["--cstat", "todos"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == len(TABELA_CSTAT)
