"""Validação de documentos fiscais: CNPJ (numérico e alfanumérico), CPF e chave de acesso.

Todas as funções de validação retornam ``None`` quando o valor é válido
ou uma mensagem de erro (str) explicando o problema.
"""

import re

# Pesos oficiais do cálculo dos dígitos verificadores do CNPJ
_PESOS_CNPJ_DV1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
_PESOS_CNPJ_DV2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]

# CNPJ alfanumérico (IN RFB nº 2.229/2024): 12 posições alfanuméricas + 2 DVs numéricos
_FORMATO_CNPJ = re.compile(r"^[A-Z0-9]{12}[0-9]{2}$")
_FORMATO_CPF = re.compile(r"^[0-9]{11}$")
# cUF(2) + AAMM(4) + CNPJ(12 alfanum. + 2 dígitos) + modelo, série, número, tpEmis, cNF e DV (26 dígitos)
_FORMATO_CHAVE = re.compile(r"^[0-9]{6}[A-Z0-9]{12}[0-9]{26}$")


def limpar(valor: str | None) -> str:
    """Remove máscara (pontos, barras, traços e espaços) e coloca em maiúsculas."""
    return re.sub(r"[.\-/\s]", "", valor or "").upper()


def _valor_caractere(c: str) -> int:
    # Regra da Receita: valor = código ASCII - 48.
    # Dígitos continuam valendo 0 a 9; letras passam a valer A=17, B=18, ... Z=42.
    return ord(c) - 48


def _dv_cnpj(base: str, pesos: list[int]) -> str:
    soma = sum(_valor_caractere(c) * p for c, p in zip(base, pesos))
    resto = soma % 11
    return "0" if resto < 2 else str(11 - resto)


def calcular_dvs_cnpj(base12: str) -> str:
    """Calcula os dois dígitos verificadores a partir das 12 primeiras posições."""
    dv1 = _dv_cnpj(base12, _PESOS_CNPJ_DV1)
    dv2 = _dv_cnpj(base12 + dv1, _PESOS_CNPJ_DV2)
    return dv1 + dv2


def validar_cnpj(valor: str | None) -> str | None:
    cnpj = limpar(valor)
    if not _FORMATO_CNPJ.match(cnpj):
        return (
            f"CNPJ '{valor}' com formato inválido: esperado 14 caracteres "
            "(12 letras/números + 2 dígitos verificadores)"
        )
    if len(set(cnpj)) == 1:
        return f"CNPJ '{valor}' inválido: todos os caracteres iguais"
    esperado = calcular_dvs_cnpj(cnpj[:12])
    if cnpj[12:] != esperado:
        return f"CNPJ '{valor}' com dígito verificador inválido (esperado {esperado})"
    return None


def calcular_dvs_cpf(base9: str) -> str:
    digitos = [int(d) for d in base9]
    for tamanho in (9, 10):
        soma = sum(d * p for d, p in zip(digitos, range(tamanho + 1, 1, -1)))
        resto = (soma * 10) % 11
        digitos.append(0 if resto == 10 else resto)
    return f"{digitos[9]}{digitos[10]}"


def validar_cpf(valor: str | None) -> str | None:
    cpf = limpar(valor)
    if not _FORMATO_CPF.match(cpf):
        return f"CPF '{valor}' com formato inválido: esperado 11 dígitos"
    if len(set(cpf)) == 1:
        return f"CPF '{valor}' inválido: todos os dígitos iguais"
    esperado = calcular_dvs_cpf(cpf[:9])
    if cpf[9:] != esperado:
        return f"CPF '{valor}' com dígito verificador inválido (esperado {esperado})"
    return None


def calcular_dv_chave(base43: str) -> str:
    """DV da chave de acesso: módulo 11 com pesos de 2 a 9, da direita para a esquerda."""
    soma = 0
    peso = 2
    for c in reversed(base43):
        soma += _valor_caractere(c) * peso
        peso = 2 if peso == 9 else peso + 1
    resto = soma % 11
    return "0" if resto < 2 else str(11 - resto)


def validar_chave_acesso(valor: str | None) -> str | None:
    chave = limpar(valor)
    if len(chave) != 44:
        return f"Chave de acesso com {len(chave)} caracteres (esperado 44)"
    if not _FORMATO_CHAVE.match(chave):
        return "Chave de acesso com caracteres inválidos para o layout"
    esperado = calcular_dv_chave(chave[:43])
    if chave[43] != esperado:
        return f"Chave de acesso com dígito verificador inválido (esperado {esperado}, veio {chave[43]})"
    return None


def decompor_chave(chave: str) -> dict[str, str]:
    """Separa a chave de acesso de NF-e/NFC-e em seus campos."""
    chave = limpar(chave)
    return {
        "cUF": chave[0:2],
        "AAMM": chave[2:6],
        "CNPJ": chave[6:20],
        "mod": chave[20:22],
        "serie": chave[22:25],
        "nNF": chave[25:34],
        "tpEmis": chave[34:35],
        "cNF": chave[35:43],
        "cDV": chave[43:44],
    }
