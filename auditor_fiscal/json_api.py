"""Auditoria de payloads JSON enviados para APIs de emissão."""

import json
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .documentos import validar_cnpj, validar_cpf
from .modelos import Resultado
from .retornos import aplicar_retorno, interpretar_retorno_json

CHAVES_OBRIGATORIAS = ("ambiente", "emitente", "itens")
AMBIENTES_VALIDOS = {1, 2, "1", "2", "producao", "homologacao"}
CAMPOS_ITEM = ("descricao", "quantidade", "valor_unitario")


def _numero(valor, campo: str, erros: list[str]) -> Decimal | None:
    # bool é subclasse de int em Python, então precisa ser barrado explicitamente
    if isinstance(valor, bool) or not isinstance(valor, (int, float, str)):
        erros.append(f"'{campo}' deve ser numérico, veio {type(valor).__name__}")
        return None
    try:
        numero = Decimal(str(valor))
        if not numero.is_finite():
            raise InvalidOperation
        return numero
    except InvalidOperation:
        erros.append(f"'{campo}' não é um número válido: {valor!r}")
        return None


def _validar_emitente(emitente, erros: list[str]) -> None:
    if not isinstance(emitente, dict):
        erros.append("'emitente' deve ser um objeto {...}")
        return
    if emitente.get("cnpj"):
        erro = validar_cnpj(str(emitente["cnpj"]))
    elif emitente.get("cpf"):
        erro = validar_cpf(str(emitente["cpf"]))
    else:
        erro = "CNPJ/CPF ausente"
    if erro:
        erros.append(f"emitente: {erro}")


def _validar_itens(itens, erros: list[str]) -> Decimal | None:
    if not isinstance(itens, list):
        erros.append("'itens' deve ser uma lista [...]")
        return None

    total = Decimal("0")
    total_confiavel = True
    for i, item in enumerate(itens):
        prefixo = f"itens[{i}]"
        if not isinstance(item, dict):
            erros.append(f"{prefixo} deve ser um objeto {{...}}")
            total_confiavel = False
            continue
        faltando = [c for c in CAMPOS_ITEM if item.get(c) in (None, "")]
        for campo in faltando:
            erros.append(f"{prefixo}.{campo} ausente ou vazio")
        if faltando:
            total_confiavel = False
            continue

        qtd = _numero(item["quantidade"], f"{prefixo}.quantidade", erros)
        unit = _numero(item["valor_unitario"], f"{prefixo}.valor_unitario", erros)
        if qtd is not None and qtd <= 0:
            erros.append(f"{prefixo}.quantidade deve ser maior que zero (veio {item['quantidade']})")
        if unit is not None and unit < 0:
            erros.append(f"{prefixo}.valor_unitario não pode ser negativo (veio {item['valor_unitario']})")
        if qtd is None or unit is None:
            total_confiavel = False
        else:
            total += qtd * unit
    return total if total_confiavel else None


def validar_json(caminho: Path) -> Resultado:
    resultado = Resultado(arquivo=caminho.name, formato="JSON", documento="Payload API")
    erros = resultado.erros

    try:
        # utf-8-sig aceita arquivos com BOM (comum em arquivos gerados no Windows)
        dados = json.loads(caminho.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError:
        erros.append("Arquivo não está em UTF-8")
        return resultado
    except json.JSONDecodeError as e:
        erros.append(f"JSON inválido na linha {e.lineno}, coluna {e.colno}: {e.msg}")
        return resultado

    # Retorno de API (NFS-e Nacional ou um JSON que embrulha o retorno da SEFAZ/prefeitura)?
    if _avaliar_retorno(dados, resultado):
        return resultado

    if not isinstance(dados, dict):
        erros.append(f"A raiz do JSON deve ser um objeto {{...}}, mas veio {type(dados).__name__}")
        return resultado

    for chave in CHAVES_OBRIGATORIAS:
        if dados.get(chave) in (None, "", [], {}):
            erros.append(f"Campo obrigatório ausente ou vazio: '{chave}'")

    if dados.get("ambiente") not in (None, "") and dados["ambiente"] not in AMBIENTES_VALIDOS:
        erros.append(f"'ambiente' inválido: {dados['ambiente']!r} (use 1=produção ou 2=homologação)")

    if dados.get("emitente"):
        _validar_emitente(dados["emitente"], erros)

    total_itens = _validar_itens(dados["itens"], erros) if dados.get("itens") else None

    if "valor_total" in dados:
        informado = _numero(dados["valor_total"], "valor_total", erros)
        if informado is not None and total_itens is not None:
            calculado = total_itens.quantize(Decimal("0.01"))
            if informado.quantize(Decimal("0.01")) != calculado:
                erros.append(f"'valor_total' ({informado}) diferente da soma dos itens ({calculado})")

    return resultado


def _avaliar_retorno(dados, resultado: Resultado) -> bool:
    """Trata o JSON como retorno se tiver lista de erros/alertas ou XML embutido. Devolve True se tratou."""
    # import local para evitar import circular (xml_fiscal -> retornos -> ...)
    from .xml_fiscal import analisar_arvore

    retorno, xmls = interpretar_retorno_json(dados)
    if retorno is None and not xmls:
        return False

    if retorno is not None:
        resultado.documento = retorno.tipo
        aplicar_retorno(retorno, resultado.erros, resultado.avisos)

    for raiz in xmls:
        interno = Resultado(arquivo=resultado.arquivo, formato="XML")
        analisar_arvore(raiz, interno)
        if interno.documento == "Desconhecido":
            continue
        if retorno is None and resultado.documento == "Payload API":
            resultado.documento = f"{interno.documento} (em JSON)"
        prefixo = f"XML embutido ({interno.documento}): "
        resultado.erros.extend(prefixo + e for e in interno.erros)
        resultado.avisos.extend(prefixo + a for a in interno.avisos)
    if resultado.documento == "Payload API":
        resultado.documento = "Retorno (genérico)"
    return True
