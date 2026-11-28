import pytest

from auditor_fiscal.documentos import (
    calcular_dv_chave,
    decompor_chave,
    validar_chave_acesso,
    validar_cnpj,
    validar_cpf,
)


@pytest.mark.parametrize("cnpj", ["11222333000181", "11.222.333/0001-81", "12ABC34501DE35", "12.abc.345/01de-35"])
def test_cnpj_valido(cnpj):
    assert validar_cnpj(cnpj) is None


@pytest.mark.parametrize("cnpj, trecho", [
    ("11222333000100", "dígito verificador"),
    ("12ABC34501DE00", "dígito verificador"),
    ("1122233300018", "formato"),
    ("12ABC34501DEAB", "formato"),  # DVs precisam ser numéricos
    ("00000000000000", "iguais"),
    (None, "formato"),
])
def test_cnpj_invalido(cnpj, trecho):
    assert trecho in validar_cnpj(cnpj)


def test_cpf():
    assert validar_cpf("529.982.247-25") is None
    assert "dígito verificador" in validar_cpf("52998224700")
    assert "iguais" in validar_cpf("111.111.111-11")
    assert "formato" in validar_cpf("1234")


def _chave_valida():
    base = "31" "2611" "11222333000181" "55" "001" "000001234" "1" "12345678"
    return base + calcular_dv_chave(base)


def test_chave_acesso_valida():
    assert validar_chave_acesso(_chave_valida()) is None


def test_chave_acesso_dv_errado():
    chave = _chave_valida()
    errada = chave[:43] + str((int(chave[43]) + 1) % 10)
    assert "dígito verificador" in validar_chave_acesso(errada)


def test_chave_acesso_tamanho_errado():
    assert "esperado 44" in validar_chave_acesso("123")


def test_chave_com_cnpj_alfanumerico():
    base = "31" "2611" "12ABC34501DE35" "65" "001" "000000088" "1" "12345678"
    assert validar_chave_acesso(base + calcular_dv_chave(base)) is None


def test_decompor_chave():
    partes = decompor_chave(_chave_valida())
    assert partes["cUF"] == "31"
    assert partes["CNPJ"] == "11222333000181"
    assert partes["nNF"] == "000001234"
