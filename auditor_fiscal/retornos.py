"""Leitura de retornos de autorização: SEFAZ (NF-e/NFC-e), provedores ABRASF e NFS-e Nacional.

O retorno pode chegar "puro" ou embrulhado por outro sistema (um envelope SOAP, um JSON de API,
um XML em base64+gzip...). Em vez de depender do formato da embalagem, o auditor procura as
estruturas padronizadas em qualquer lugar do arquivo:

- SEFAZ: retEnviNFe, retConsReciNFe, retConsSitNFe, retInutNFe, retEnvEvento (cStat / xMotivo).
- ABRASF: ListaMensagemRetorno / MensagemRetorno (Codigo, Mensagem, Correcao) e as listas de alerta.
- NFS-e Nacional (JSON da API): listas "erros" e "alertas" (Codigo, Descricao, Complemento).
- Genérico: qualquer elemento/objeto com código + descrição/mensagem dentro de uma lista de erros.
"""

import base64
import gzip
import io
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from .cstat import consultar_cstat
from .sugestoes import SEPARADOR_CSTAT, sugestao_por_texto

TAMANHO_MAXIMO_EMBUTIDO = 10 * 1024 * 1024
PROFUNDIDADE_MAXIMA = 3

RETORNOS_SEFAZ = {"retEnviNFe", "retConsReciNFe", "retConsSitNFe", "retInutNFe", "retEnvEvento"}
CHAVES_NFSE_NACIONAL = {"iddps", "chaveacesso", "tipoambiente", "versaoaplicativo",
                        "datahoraprocessamento", "nfsexmlgzipb64"}


@dataclass
class Ocorrencia:
    origem: str  # SEFAZ, ABRASF, NFS-e Nacional, Retorno
    codigo: str
    mensagem: str
    gravidade: str = "erro"  # erro ou alerta
    correcao: str | None = None
    referencia: str | None = None  # chave da nota, número do RPS...

    def texto(self) -> str:
        rotulo = "cStat" if self.origem == "SEFAZ" else "código"
        prefixo = f"{self.referencia}: " if self.referencia else ""
        mensagem = f"{prefixo}{self.origem} {rotulo} {self.codigo} - {self.mensagem}"
        sugestao = self.sugestao()
        return f"{mensagem}{SEPARADOR_CSTAT}{sugestao}" if sugestao else mensagem

    def sugestao(self) -> str | None:
        if self.origem == "SEFAZ":
            info = consultar_cstat(self.codigo)
            if info:
                return info.sugestao
        if self.correcao:
            return f"Correção indicada pelo provedor: {self.correcao}"
        return sugestao_por_texto(self.mensagem)


@dataclass
class Retorno:
    tipo: str  # "Retorno SEFAZ", "Retorno ABRASF"...
    ocorrencias: list[Ocorrencia]


# ---------------------------------------------------------------------------
# Utilitários
# ---------------------------------------------------------------------------

def remover_namespaces(root: ET.Element) -> None:
    for elem in root.iter():
        if isinstance(elem.tag, str) and "}" in elem.tag:
            elem.tag = elem.tag.split("}", 1)[1]


def _texto(no: ET.Element | None, nome: str) -> str | None:
    if no is None:
        return None
    el = no.find(nome)
    if el is None or el.text is None or not el.text.strip():
        return None
    return el.text.strip()


def parse_xml_texto(texto: str) -> ET.Element | None:
    """Faz o parse seguro de um XML que veio como texto (ex.: dentro de um JSON ou de um SOAP)."""
    texto = texto.strip()
    if not texto.startswith("<") or len(texto) > TAMANHO_MAXIMO_EMBUTIDO:
        return None
    try:
        root = SafeET.fromstring(texto)
    except (ET.ParseError, DefusedXmlException, ValueError):
        return None
    remover_namespaces(root)
    return root


def decodificar_base64_gzip(texto: str) -> str | None:
    """Decodifica conteúdo em base64 (com ou sem gzip), como o nfseXmlGZipB64 da NFS-e Nacional."""
    try:
        bruto = base64.b64decode(texto.strip(), validate=True)
    except (ValueError, TypeError):
        return None
    if bruto[:2] == b"\x1f\x8b":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(bruto)) as g:
                bruto = g.read(TAMANHO_MAXIMO_EMBUTIDO + 1)
        except OSError:
            return None
        if len(bruto) > TAMANHO_MAXIMO_EMBUTIDO:
            return None
    try:
        return bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        return bruto.decode("latin-1")


def _parece_base64(nome_campo: str, texto: str) -> bool:
    nome = nome_campo.lower()
    return any(p in nome for p in ("b64", "base64", "gzip")) and len(texto) > 20


def xmls_embutidos(root: ET.Element, profundidade: int = 0) -> list[ET.Element]:
    """Encontra XMLs guardados como texto dentro de outro XML (ex.: <outputXML> de um SOAP)."""
    if profundidade >= PROFUNDIDADE_MAXIMA:
        return []
    encontrados = []
    for el in root.iter():
        texto = (el.text or "").strip()
        if not texto:
            continue
        if _parece_base64(str(el.tag), texto):
            texto = decodificar_base64_gzip(texto) or ""
        interno = parse_xml_texto(texto) if texto.startswith("<") else None
        if interno is not None:
            encontrados.append(interno)
            encontrados.extend(xmls_embutidos(interno, profundidade + 1))
    return encontrados


# ---------------------------------------------------------------------------
# XML
# ---------------------------------------------------------------------------

def _gravidade_sefaz(c_stat: str, x_motivo: str) -> str | None:
    """None = sucesso/processado sem pendência; 'alerta' ou 'erro' caso contrário."""
    info = consultar_cstat(c_stat)
    if info:
        if info.tipo == "Sucesso" or c_stat in {"103", "104", "107"}:
            return None
        if info.tipo == "Processamento":
            return "alerta"
        return "erro"
    if c_stat in {"128", "136", "155"}:  # lote de evento processado, evento registrado, cancelamento fora de prazo
        return None
    motivo = x_motivo.lower()
    if motivo.startswith(("rejei", "uso denegado")):
        return "erro"
    return "erro" if c_stat.isdigit() and int(c_stat) >= 200 else None


def _retorno_sefaz(raiz: ET.Element) -> list[Ocorrencia]:
    ocorrencias = []
    for ret in raiz.iter():
        if ret.tag not in RETORNOS_SEFAZ:
            continue
        protocolos = ret.findall(".//protNFe/infProt") + ret.findall(".//retEvento/infEvento") \
            + ret.findall(".//infInut")
        for inf in protocolos:
            c_stat, x_motivo = _texto(inf, "cStat") or "?", _texto(inf, "xMotivo") or "sem motivo informado"
            gravidade = _gravidade_sefaz(c_stat, x_motivo)
            if gravidade:
                chave = _texto(inf, "chNFe")
                ocorrencias.append(Ocorrencia("SEFAZ", c_stat, x_motivo, gravidade,
                                              referencia=f"Nota {chave}" if chave else None))
        if not protocolos:
            c_stat, x_motivo = _texto(ret, "cStat") or "?", _texto(ret, "xMotivo") or "sem motivo informado"
            gravidade = _gravidade_sefaz(c_stat, x_motivo)
            if gravidade:
                ocorrencias.append(Ocorrencia("SEFAZ", c_stat, x_motivo, gravidade, referencia="Lote"))
    return ocorrencias


def _retorno_abrasf(raiz: ET.Element) -> list[Ocorrencia]:
    ocorrencias = []
    for lista in raiz.iter():
        if not (isinstance(lista.tag, str) and lista.tag.startswith("ListaMensagem")):
            continue
        gravidade = "alerta" if "Alerta" in lista.tag else "erro"
        for msg in lista:
            if not str(msg.tag).startswith("Mensagem"):
                continue
            rps = _texto(msg, "IdentificacaoRps/Numero")
            ocorrencias.append(Ocorrencia(
                "ABRASF",
                _texto(msg, "Codigo") or "?",
                _texto(msg, "Mensagem") or "sem mensagem",
                gravidade,
                correcao=_texto(msg, "Correcao"),
                referencia=f"RPS {rps}" if rps else None,
            ))
    return ocorrencias


def _retorno_generico_xml(raiz: ET.Element) -> list[Ocorrencia]:
    """Elementos como <erro><codigo>..</codigo><descricao>..</descricao></erro>, em qualquer caixa."""
    ocorrencias = []
    for el in raiz.iter():
        filhos = {str(f.tag).lower(): (f.text or "").strip() for f in el}
        codigo = filhos.get("codigo") or filhos.get("code")
        descricao = filhos.get("descricao") or filhos.get("mensagem") or filhos.get("message")
        if codigo and descricao and "alerta" not in str(el.tag).lower():
            complemento = filhos.get("complemento")
            texto = f"{descricao} ({complemento})" if complemento else descricao
            ocorrencias.append(Ocorrencia("Retorno", codigo, texto, "erro", correcao=filhos.get("correcao")))
    return ocorrencias


def interpretar_retorno_xml(candidatos: list[ET.Element]) -> Retorno | None:
    for raiz in candidatos:
        if any(el.tag in RETORNOS_SEFAZ for el in raiz.iter()):
            return Retorno("Retorno SEFAZ", _retorno_sefaz(raiz))
    for raiz in candidatos:
        if any(str(el.tag).startswith("ListaMensagem") for el in raiz.iter()):
            return Retorno("Retorno ABRASF", _retorno_abrasf(raiz))
    return None


def interpretar_retorno_generico(candidatos: list[ET.Element]) -> Retorno | None:
    """Último recurso, usado só quando o arquivo não é um documento fiscal conhecido."""
    for raiz in candidatos:
        ocorrencias = _retorno_generico_xml(raiz)
        if ocorrencias:
            return Retorno("Retorno (genérico)", ocorrencias)
    return None


# ---------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------

def _campo(d: dict, *nomes: str):
    minusculas = {str(k).lower(): v for k, v in d.items()}
    for nome in nomes:
        valor = minusculas.get(nome)
        if valor not in (None, ""):
            return valor
    return None


def _ocorrencias_json(itens, origem: str, gravidade: str) -> list[Ocorrencia]:
    ocorrencias = []
    for item in itens if isinstance(itens, list) else []:
        if isinstance(item, str):
            ocorrencias.append(Ocorrencia(origem, "?", item, gravidade))
            continue
        if not isinstance(item, dict):
            continue
        codigo = _campo(item, "codigo", "code", "cstat")
        descricao = _campo(item, "descricao", "mensagem", "message", "xmotivo", "motivo")
        if codigo is None and descricao is None:
            continue
        complemento = _campo(item, "complemento", "detalhe", "detail")
        texto = str(descricao or "sem descrição")
        if complemento:
            texto += f" ({complemento})"
        ocorrencias.append(Ocorrencia(origem, str(codigo or "?"), texto, gravidade,
                                      correcao=_campo(item, "correcao", "solucao")))
    return ocorrencias


def interpretar_retorno_json(dados) -> tuple[Retorno | None, list[ET.Element]]:
    """Procura listas de erros/alertas e XMLs embutidos (texto ou base64+gzip) em qualquer nível do JSON."""
    ocorrencias: list[Ocorrencia] = []
    xmls: list[ET.Element] = []
    nfse_nacional = False

    def visitar(no, profundidade=0):
        nonlocal nfse_nacional
        if profundidade > 20:
            return
        if isinstance(no, dict):
            chaves = {str(k).lower() for k in no}
            if chaves & CHAVES_NFSE_NACIONAL:
                nfse_nacional = True
            for chave, valor in no.items():
                nome = str(chave).lower()
                if nome in {"erros", "errors", "erro", "error", "mensagens"} and isinstance(valor, list):
                    ocorrencias.extend(_ocorrencias_json(valor, "?", "erro"))
                elif nome in {"alertas", "alerts", "avisos", "warnings"} and isinstance(valor, list):
                    ocorrencias.extend(_ocorrencias_json(valor, "?", "alerta"))
                elif isinstance(valor, str):
                    texto = decodificar_base64_gzip(valor) if _parece_base64(nome, valor) else valor
                    raiz = parse_xml_texto(texto) if texto else None
                    if raiz is not None:
                        xmls.append(raiz)
                        xmls.extend(xmls_embutidos(raiz))
                else:
                    visitar(valor, profundidade + 1)
        elif isinstance(no, list):
            for item in no:
                visitar(item, profundidade + 1)

    visitar(dados)
    origem = "NFS-e Nacional" if nfse_nacional else "Retorno"
    for o in ocorrencias:
        o.origem = origem
    if ocorrencias or (nfse_nacional and not xmls):
        return Retorno(f"Retorno {origem}" if nfse_nacional else "Retorno (genérico)", ocorrencias), xmls
    return None, xmls


def aplicar_retorno(retorno: Retorno, erros: list[str], avisos: list[str]) -> None:
    for o in retorno.ocorrencias:
        (avisos if o.gravidade == "alerta" else erros).append(o.texto())
