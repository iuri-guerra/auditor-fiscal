"""Auditoria de XMLs fiscais: NF-e, NFC-e, NFS-e Padrão Nacional e NFS-e ABRASF."""

import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation
from pathlib import Path

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from .cstat import CSTAT_AUTORIZADO, consultar_cstat
from .documentos import decompor_chave, limpar, validar_chave_acesso, validar_cnpj, validar_cpf
from .modelos import Resultado
from .reforma import validar_ibscbs_nfe, validar_ibscbs_nfse
from .retornos import aplicar_retorno, interpretar_retorno_generico, interpretar_retorno_xml, xmls_embutidos

# ---------------------------------------------------------------------------
# Utilitários
# ---------------------------------------------------------------------------

def _remover_namespaces(root: ET.Element) -> None:
    for elem in root.iter():
        if isinstance(elem.tag, str) and "}" in elem.tag:
            elem.tag = elem.tag.split("}", 1)[1]


def _texto(no: ET.Element | None, caminho: str) -> str | None:
    if no is None:
        return None
    el = no.find(caminho)
    if el is None or el.text is None or not el.text.strip():
        return None
    return el.text.strip()


def _obrigatorio(no: ET.Element | None, caminho: str, erros: list[str]) -> str | None:
    valor = _texto(no, caminho)
    if valor is None:
        tag = caminho.replace(".//", "").split("/")[-1]
        erros.append(f"Tag obrigatória ausente ou vazia: <{tag}>")
    return valor


def _valor_decimal(texto: str | None, tag: str, erros: list[str], aceita_zero: bool = True) -> Decimal | None:
    if texto is None:
        return None
    try:
        valor = Decimal(texto)
        if not valor.is_finite():
            raise InvalidOperation
    except InvalidOperation:
        erros.append(f"<{tag}> não é um número válido: '{texto}' (use ponto como separador decimal, ex.: 150.00)")
        return None
    if valor < 0 or (valor == 0 and not aceita_zero):
        erros.append(f"<{tag}> com valor inválido: {texto}")
    return valor


def _validar_documento(no: ET.Element | None, papel: str, erros: list[str], obrigatorio: bool = True,
                       tag_cnpj: str = "CNPJ", tag_cpf: str = "CPF") -> str | None:
    """Valida o CNPJ ou CPF de um participante (emitente, destinatário, prestador...)."""
    cnpj = _texto(no, f".//{tag_cnpj}")
    cpf = _texto(no, f".//{tag_cpf}")
    if cnpj:
        erro = validar_cnpj(cnpj)
        if erro:
            erros.append(f"{papel}: {erro}")
        return limpar(cnpj)
    if cpf:
        erro = validar_cpf(cpf)
        if erro:
            erros.append(f"{papel}: {erro}")
        return limpar(cpf)
    if obrigatorio:
        erros.append(f"{papel}: CNPJ/CPF ausente")
    return None


def identificar_layout(root: ET.Element) -> str:
    tags = {elem.tag for elem in root.iter()}
    if "infNFe" in tags:
        return "NFCe" if _texto(root, ".//ide/mod") == "65" else "NFe"
    if "infNFSe" in tags or "infDPS" in tags:
        return "NFSe Nacional"
    if tags & {"InfNfse", "InfRps", "InfDeclaracaoPrestacaoServico"}:
        return "NFSe ABRASF"
    return "Desconhecido"


# ---------------------------------------------------------------------------
# NF-e / NFC-e
# ---------------------------------------------------------------------------

def _validar_nfe(root: ET.Element, erros: list[str]) -> None:
    inf = root.find(".//infNFe")
    ide = inf.find("ide")
    emit = inf.find("emit")
    dest = inf.find("dest")

    if ide is None:
        erros.append("Grupo <ide> ausente")
    if emit is None:
        erros.append("Grupo <emit> ausente")

    campos = {c: _obrigatorio(ide, c, erros) for c in ("cUF", "mod", "serie", "nNF", "dhEmi", "tpEmis", "cNF", "cDV")}
    _obrigatorio(emit, "xNome", erros)
    doc_emitente = _validar_documento(emit, "Emitente", erros)

    # NFC-e normalmente não identifica o consumidor; na NF-e o destinatário é obrigatório
    if dest is not None:
        _validar_documento(dest, "Destinatário", erros, obrigatorio=False)
    elif campos["mod"] == "55":
        erros.append("NF-e sem grupo <dest> (destinatário)")

    # Totais: soma dos itens x total da nota
    itens = inf.findall("det")
    if not itens:
        erros.append("Nota sem itens (<det>)")
    soma_itens = Decimal("0")
    for i, det in enumerate(itens, start=1):
        v_prod = _valor_decimal(_texto(det, "prod/vProd"), f"det[{i}]/vProd", erros)
        if v_prod is not None and _texto(det, "prod/indTot") != "0":
            soma_itens += v_prod

    tot = inf.find("total/ICMSTot")
    v_prod_total = _valor_decimal(_obrigatorio(tot, "vProd", erros) if tot is not None else None, "vProd", erros)
    if tot is None:
        erros.append("Grupo <total>/<ICMSTot> ausente")
    _valor_decimal(_obrigatorio(tot, "vNF", erros) if tot is not None else None, "vNF", erros)
    if v_prod_total is not None and itens and soma_itens != v_prod_total:
        erros.append(f"Soma dos itens ({soma_itens}) diferente de <vProd> do total ({v_prod_total})")

    # Chave de acesso: DV + cruzamento com as tags da nota
    id_attr = inf.get("Id", "")
    if not id_attr.startswith("NFe"):
        erros.append("Atributo Id de <infNFe> ausente ou sem prefixo 'NFe'")
        return
    chave = id_attr[3:]
    erro_chave = validar_chave_acesso(chave)
    if erro_chave:
        erros.append(erro_chave)
    else:
        _cruzar_chave(chave, campos, doc_emitente, erros)

    # Protocolo de autorização (nfeProc)
    prot = root.find(".//protNFe/infProt")
    if prot is not None:
        ch_prot = _texto(prot, "chNFe")
        if ch_prot and limpar(ch_prot) != limpar(chave):
            erros.append("Chave do protocolo (<chNFe>) diferente da chave da nota")
        c_stat = _texto(prot, "cStat")
        if c_stat not in CSTAT_AUTORIZADO:
            info = consultar_cstat(c_stat)
            motivo = _texto(prot, "xMotivo") or (info.descricao if info else "sem motivo informado")
            mensagem = f"Nota não autorizada pela SEFAZ: cStat {c_stat} - {motivo}"
            if info:
                mensagem += f" >> Sugestão: {info.sugestao}"
            erros.append(mensagem)


def _cruzar_chave(chave: str, campos: dict[str, str | None], doc_emitente: str | None, erros: list[str]) -> None:
    partes = decompor_chave(chave)

    def comparar(nome: str, valor_xml: str | None, largura: int) -> None:
        if valor_xml is None:
            return
        if valor_xml.zfill(largura) != partes[nome]:
            erros.append(f"Chave de acesso diverge de <{nome}>: chave={partes[nome]}, XML={valor_xml}")

    comparar("cUF", campos["cUF"], 2)
    comparar("mod", campos["mod"], 2)
    comparar("serie", campos["serie"], 3)
    comparar("nNF", campos["nNF"], 9)
    comparar("tpEmis", campos["tpEmis"], 1)
    comparar("cNF", campos["cNF"], 8)
    comparar("cDV", campos["cDV"], 1)

    dh_emi = campos["dhEmi"]
    if dh_emi and len(dh_emi) >= 7:
        aamm = dh_emi[2:4] + dh_emi[5:7]
        if aamm != partes["AAMM"]:
            erros.append(f"Ano/mês da chave ({partes['AAMM']}) diverge de <dhEmi> ({dh_emi[:7]})")

    if doc_emitente and doc_emitente.zfill(14) != partes["CNPJ"]:
        erros.append(f"CNPJ/CPF da chave ({partes['CNPJ']}) diverge do emitente ({doc_emitente})")


# ---------------------------------------------------------------------------
# NFS-e Padrão Nacional (Sefin Nacional / ADN)
# ---------------------------------------------------------------------------

def _validar_nfse_nacional(root: ET.Element, erros: list[str]) -> None:
    inf_nfse = root.find(".//infNFSe")
    inf_dps = root.find(".//infDPS")

    if inf_nfse is not None:
        _obrigatorio(inf_nfse, "nNFSe", erros)
        _validar_documento(inf_nfse.find("emit"), "Emitente", erros)
        _valor_decimal(_obrigatorio(inf_nfse, "valores/vLiq", erros), "vLiq", erros)

    if inf_dps is not None:
        _obrigatorio(inf_dps, "dhEmi", erros)
        _validar_documento(inf_dps.find("prest"), "Prestador", erros)
        toma = inf_dps.find("toma")
        if toma is not None:
            _validar_documento(toma, "Tomador", erros, obrigatorio=False)
        _obrigatorio(inf_dps, "serv/cServ/xDescServ", erros)
        _valor_decimal(_obrigatorio(inf_dps, "valores/vServPrest/vServ", erros), "vServ", erros, aceita_zero=False)


# ---------------------------------------------------------------------------
# NFS-e ABRASF (provedores municipais, versões 1.0 e 2.0x)
# ---------------------------------------------------------------------------

def _primeiro(root: ET.Element, *nomes: str) -> ET.Element | None:
    for nome in nomes:
        el = root.find(f".//{nome}")
        if el is not None:
            return el
    return None


def _validar_nfse_abrasf(root: ET.Element, erros: list[str]) -> None:
    if root.find(".//InfNfse") is not None:
        _obrigatorio(root, ".//InfNfse/Numero", erros)
        _obrigatorio(root, ".//CodigoVerificacao", erros)

    prestador = _primeiro(root, "PrestadorServico", "Prestador")
    if prestador is None:
        erros.append("Grupo do prestador (<PrestadorServico>/<Prestador>) ausente")
    else:
        _validar_documento(prestador, "Prestador", erros, tag_cnpj="Cnpj", tag_cpf="Cpf")

    tomador = _primeiro(root, "TomadorServico", "Tomador")
    if tomador is not None:
        _validar_documento(tomador, "Tomador", erros, obrigatorio=False, tag_cnpj="Cnpj", tag_cpf="Cpf")

    _obrigatorio(root, ".//Servico/ItemListaServico", erros)
    _obrigatorio(root, ".//Servico/Discriminacao", erros)
    _valor_decimal(_obrigatorio(root, ".//Servico/Valores/ValorServicos", erros),
                   "ValorServicos", erros, aceita_zero=False)


# ---------------------------------------------------------------------------
# Ponto de entrada
# ---------------------------------------------------------------------------

_VALIDADORES = {
    "NFe": _validar_nfe,
    "NFCe": _validar_nfe,
    "NFSe Nacional": _validar_nfse_nacional,
    "NFSe ABRASF": _validar_nfse_abrasf,
}


def analisar_arvore(root: ET.Element, resultado: Resultado) -> None:
    """Audita um XML já carregado: retorno de autorização ou documento fiscal (inclusive embutido)."""
    _remover_namespaces(root)
    candidatos = [root] + xmls_embutidos(root)

    # 1) Retorno da SEFAZ ou de prefeitura ABRASF (puro ou dentro de outra embalagem)
    retorno = interpretar_retorno_xml(candidatos)
    if retorno is not None:
        resultado.documento = retorno.tipo
        aplicar_retorno(retorno, resultado.erros, resultado.avisos)
        return

    # 2) Documento fiscal: NF-e, NFC-e, NFS-e
    for candidato in candidatos:
        layout = identificar_layout(candidato)
        if layout == "Desconhecido":
            continue
        resultado.documento = layout if candidato is root else f"{layout} (embutido)"
        _VALIDADORES[layout](candidato, resultado.erros)
        _validar_reforma(layout, candidato, resultado)
        return

    # 3) Último recurso: lista genérica de erros (<erro><codigo>..</codigo><descricao>..</descricao></erro>)
    retorno = interpretar_retorno_generico(candidatos)
    if retorno is not None:
        resultado.documento = retorno.tipo
        aplicar_retorno(retorno, resultado.erros, resultado.avisos)
        return

    resultado.documento = "Desconhecido"
    resultado.erros.append(f"Layout não reconhecido (tag raiz: <{root.tag}>)")


def _validar_reforma(layout: str, root: ET.Element, resultado: Resultado) -> None:
    """Reforma Tributária (IBS/CBS)."""
    if layout in ("NFe", "NFCe"):
        validar_ibscbs_nfe(root.find(".//infNFe"), resultado.erros, resultado.avisos)
    elif layout == "NFSe Nacional":
        inf_dps = root.find(".//infDPS")
        if inf_dps is not None:
            validar_ibscbs_nfse(inf_dps, resultado.erros, resultado.avisos)


def validar_xml(caminho: Path) -> Resultado:
    resultado = Resultado(arquivo=caminho.name, formato="XML")
    try:
        # defusedxml bloqueia ataques como XXE e "billion laughs"
        root = SafeET.parse(str(caminho)).getroot()
    except ET.ParseError as e:
        resultado.erros.append(f"XML malformado: {e}")
        return resultado
    except DefusedXmlException as e:
        resultado.erros.append(f"XML bloqueado por segurança ({type(e).__name__})")
        return resultado

    analisar_arvore(root, resultado)
    return resultado
