"""Carregamento de documentos e retornos a partir de bytes ou texto (upload ou conteúdo colado).

Reaproveita o núcleo: parse seguro (defusedxml), desembrulho de SOAP/JSON/base64+gzip
(`retornos.xmls_embutidos` e `retornos.interpretar_retorno_json`) e detecção de layout
(`xml_fiscal.identificar_layout`). As mensagens de erro descrevem o tipo e a posição do
problema, nunca o conteúdo do arquivo.
"""

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from .retornos import (
    Retorno,
    interpretar_retorno_generico,
    interpretar_retorno_json,
    interpretar_retorno_xml,
    remover_namespaces,
    xmls_embutidos,
)
from .xml_fiscal import identificar_layout

LIMITE_ARQUIVO = 10 * 1024 * 1024  # 10 MB por arquivo
LIMITE_TEXTO_COLADO = 5 * 1024 * 1024  # 5 MB de texto colado

NOMES_LAYOUT = {
    "NFe": "NF-e",
    "NFCe": "NFC-e",
    "NFSe Nacional": "NFS-e Nacional",
    "NFSe ABRASF": "NFS-e ABRASF",
}


class ErroEntrada(ValueError):
    """Entrada inválida. A mensagem é segura para mostrar ao usuário (não contém dados do arquivo)."""


@dataclass
class DocumentoCarregado:
    layout: str  # NFe, NFCe, NFSe Nacional, NFSe ABRASF
    raiz: ET.Element  # elemento do documento fiscal, já sem namespaces
    embutido: bool = False  # True se veio dentro de SOAP, JSON ou base64
    candidatos: list[ET.Element] = field(default_factory=list)

    @property
    def nome_layout(self) -> str:
        return NOMES_LAYOUT.get(self.layout, self.layout)


def _texto_da_entrada(conteudo: bytes | str, rotulo: str) -> str:
    if isinstance(conteudo, str):
        if len(conteudo.encode("utf-8")) > LIMITE_TEXTO_COLADO:
            raise ErroEntrada(f"{rotulo}: o texto colado passa de 5 MB. Envie como arquivo.")
        texto = conteudo
    else:
        if len(conteudo) > LIMITE_ARQUIVO:
            raise ErroEntrada(f"{rotulo}: o arquivo passa de 10 MB.")
        try:
            texto = conteudo.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = conteudo.decode("latin-1")
    texto = texto.strip().lstrip("﻿")
    if not texto:
        raise ErroEntrada(f"{rotulo}: o conteúdo está vazio.")
    return texto


def carregar_arvores(conteudo: bytes | str, rotulo: str) -> tuple[list[ET.Element], Retorno | None, bool]:
    """Devolve os XMLs encontrados (o próprio e os embutidos), o retorno lido de um JSON (se houver)
    e se a entrada era JSON."""
    texto = _texto_da_entrada(conteudo, rotulo)

    if texto.startswith(("{", "[")):
        try:
            dados = json.loads(texto)
        except json.JSONDecodeError as e:
            raise ErroEntrada(f"{rotulo}: JSON inválido na linha {e.lineno}, coluna {e.colno}.") from None
        retorno_json, xmls = interpretar_retorno_json(dados)
        return xmls, retorno_json, True

    if not texto.startswith("<"):
        raise ErroEntrada(f"{rotulo}: o conteúdo não é XML nem JSON.")
    try:
        raiz = SafeET.fromstring(texto)
    except ET.ParseError as e:
        linha, coluna = e.position
        raise ErroEntrada(f"{rotulo}: XML malformado (linha {linha}, coluna {coluna}).") from None
    except DefusedXmlException as e:
        raise ErroEntrada(f"{rotulo}: XML bloqueado por segurança ({type(e).__name__}).") from None
    remover_namespaces(raiz)
    return [raiz] + xmls_embutidos(raiz), None, False


def carregar_documento(conteudo: bytes | str, rotulo: str = "Arquivo") -> DocumentoCarregado:
    """Carrega um documento fiscal (NF-e, NFC-e, NFS-e), puro ou embrulhado em SOAP/JSON/base64."""
    candidatos, retorno_json, era_json = carregar_arvores(conteudo, rotulo)
    for i, candidato in enumerate(candidatos):
        layout = identificar_layout(candidato)
        if layout != "Desconhecido":
            return DocumentoCarregado(layout, candidato, embutido=i > 0 or era_json, candidatos=candidatos)

    if retorno_json is not None or interpretar_retorno_xml(candidatos) is not None:
        raise ErroEntrada(f"{rotulo}: isto é um retorno de autorização, não um documento fiscal. "
                          "Envie o XML da nota (NF-e, NFC-e ou NFS-e).")
    raise ErroEntrada(f"{rotulo}: não reconheci o layout. O comparador aceita NF-e, NFC-e, "
                      "NFS-e Nacional e NFS-e ABRASF.")


def carregar_retorno(conteudo: bytes | str, rotulo: str = "Retorno") -> Retorno | None:
    """Interpreta um retorno de autorização (SEFAZ, ABRASF, NFS-e Nacional ou genérico).

    Devolve None quando o conteúdo é válido mas não traz um retorno reconhecível.
    """
    candidatos, retorno_json, _ = carregar_arvores(conteudo, rotulo)
    if retorno_json is not None and retorno_json.ocorrencias:
        return retorno_json
    return (interpretar_retorno_xml(candidatos)
            or interpretar_retorno_generico(candidatos)
            or retorno_json)
