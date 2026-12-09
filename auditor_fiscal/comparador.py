"""Comparador de dois XMLs fiscais: o que mudou entre o que funcionava e o que rejeitou.

Fluxo:
1. Carrega os dois documentos pelo núcleo (`entrada.carregar_documento`): parse seguro e
   desembrulho de SOAP/JSON/base64+gzip. Os dois precisam ser do mesmo tipo.
2. Escolhe o elemento comparável comum (ex.: `NFe`, mesmo que um venha dentro de `nfeProc`).
3. Achata cada árvore em `caminho -> valor`, com índice para elementos repetidos (`det[2]`)
   e atributos como `@atributo`. Namespace e ordem das tags não contam.
4. Normaliza e compara: números como número, data/hora como instante, espaços ignorados.
   Diferença só de formatação é contada à parte.
5. Classifica cada diferença (provavelmente relevante / provavelmente irrelevante / neutra),
   sempre com o motivo. Grupo ou item inteiro adicionado/removido vira uma linha resumida.
6. Se houver retorno de rejeição, marca as diferenças que PODEM estar relacionadas a ele
   (heurística declarada como tal) e as coloca no topo.

Nada é gravado: tudo acontece em memória.
"""

import csv
import io
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

from .campos import rotulo_para_caminho
from .cstat import campos_relacionados, consultar_cstat
from .entrada import NOMES_LAYOUT, DocumentoCarregado, ErroEntrada, carregar_documento, carregar_retorno
from .retornos import Ocorrencia, Retorno
from .sugestoes import normalizar_texto

RELEVANTE = "relevante"
NEUTRA = "neutra"
IRRELEVANTE = "irrelevante"

ROTULOS_CLASSIFICACAO = {
    RELEVANTE: "Provavelmente relevante",
    NEUTRA: "Neutra",
    IRRELEVANTE: "Provavelmente irrelevante",
}
_ORDEM_CLASSIFICACAO = {RELEVANTE: 0, NEUTRA: 1, IRRELEVANTE: 2}

AUSENTE = "(ausente)"
VAZIO = "(vazio)"
TAMANHO_MAXIMO_VALOR = 300  # valores maiores são encurtados na exibição

# Elemento comparável, por layout: o primeiro que existir nos DOIS arquivos é usado.
# Ex.: NF-e autorizada (nfeProc) x NF-e rejeitada (NFe) -> compara os dois <NFe>.
ELEMENTO_BASE = {
    "NFe": ("NFe",),
    "NFCe": ("NFe",),
    "NFSe Nacional": ("NFSe", "DPS"),
    "NFSe ABRASF": ("CompNfse", "InfDeclaracaoPrestacaoServico", "InfRps", "InfNfse"),
}


# ---------------------------------------------------------------------------
# Modelos
# ---------------------------------------------------------------------------

@dataclass
class Diferenca:
    caminho: str
    campo: str  # nome amigável, ou o próprio caminho quando não há mapa
    antes: str
    depois: str
    tipo: str  # alterado, removido, adicionado, vazio_ausente, grupo_removido, grupo_adicionado
    classificacao: str  # relevante, neutra, irrelevante
    motivo: str
    relacionada_rejeicao: bool = False
    motivo_relacao: str = ""
    detalhes: list[tuple[str, str]] = field(default_factory=list)  # campos de um grupo/item resumido
    ordem: int = 0

    @property
    def rotulo_classificacao(self) -> str:
        return ROTULOS_CLASSIFICACAO[self.classificacao]


@dataclass
class ResultadoComparacao:
    layout: str
    elemento_base: str
    diferencas: list[Diferenca]
    formatacao_ignorada: int = 0
    avisos: list[str] = field(default_factory=list)
    retorno_tipo: str | None = None

    @property
    def nome_layout(self) -> str:
        return NOMES_LAYOUT.get(self.layout, self.layout)

    def contagens(self) -> dict[str, int]:
        contagem = Counter(d.classificacao for d in self.diferencas)
        return {
            "total": len(self.diferencas),
            RELEVANTE: contagem[RELEVANTE],
            NEUTRA: contagem[NEUTRA],
            IRRELEVANTE: contagem[IRRELEVANTE],
            "relacionadas_rejeicao": sum(d.relacionada_rejeicao for d in self.diferencas),
            "formatacao_ignorada": self.formatacao_ignorada,
        }

    def resumo(self) -> str:
        c = self.contagens()
        if not c["total"]:
            texto = "Nenhuma diferença encontrada."
        else:
            texto = (f"{c['total']} diferença(s): {c[RELEVANTE]} provavelmente relevante(s), "
                     f"{c[NEUTRA]} neutra(s), {c[IRRELEVANTE]} provavelmente irrelevante(s).")
            if c["relacionadas_rejeicao"]:
                texto += f" {c['relacionadas_rejeicao']} pode(m) estar relacionada(s) à rejeição."
        if c["formatacao_ignorada"]:
            texto += f" Diferenças só de formatação ignoradas: {c['formatacao_ignorada']}."
        return texto


# ---------------------------------------------------------------------------
# Achatamento
# ---------------------------------------------------------------------------

@dataclass
class _No:
    caminho: str
    generico: str  # caminho sem índices
    valor: str | None  # None para grupos (elementos com filhos)
    assinatura: bool = False


def _sem_namespace(nome: str) -> str:
    return nome.split("}", 1)[1] if "}" in nome else nome


def _repetidos(raiz: ET.Element, acumulado: set[str]) -> None:
    """Caminhos genéricos de tags que aparecem mais de uma vez sob o mesmo pai."""
    def visitar(elemento: ET.Element, generico: str) -> None:
        filhos = [f for f in elemento if isinstance(f.tag, str)]
        contagem = Counter(f.tag for f in filhos)
        for filho in filhos:
            caminho = f"{generico}/{filho.tag}"
            if contagem[filho.tag] > 1:
                acumulado.add(caminho)
            if filho.tag != "Signature":
                visitar(filho, caminho)
    visitar(raiz, raiz.tag)


def _achatar(raiz: ET.Element, repetidos: set[str]) -> dict[str, _No]:
    nos: dict[str, _No] = {}

    def visitar(elemento: ET.Element, caminho: str, generico: str) -> None:
        if elemento.tag == "Signature":
            # a assinatura muda a cada emissão: vira um único valor comparável, sem expor o conteúdo
            nos[caminho] = _No(caminho, generico, "".join(elemento.itertext()).strip(), assinatura=True)
            return
        filhos = [f for f in elemento if isinstance(f.tag, str)]
        nos[caminho] = _No(caminho, generico, None if filhos else (elemento.text or "").strip())
        for atributo in sorted(elemento.attrib):
            nome = _sem_namespace(atributo)
            nos[f"{caminho}/@{nome}"] = _No(f"{caminho}/@{nome}", f"{generico}/@{nome}",
                                            elemento.attrib[atributo].strip())
        indices: Counter = Counter()
        for filho in filhos:
            indices[filho.tag] += 1
            generico_filho = f"{generico}/{filho.tag}"
            segmento = f"{filho.tag}[{indices[filho.tag]}]" if generico_filho in repetidos else filho.tag
            visitar(filho, f"{caminho}/{segmento}", generico_filho)

    visitar(raiz, raiz.tag, raiz.tag)
    return nos


def _pai(caminho: str) -> str | None:
    return caminho.rsplit("/", 1)[0] if "/" in caminho else None


def _segmentos(caminho_generico: str) -> list[str]:
    return caminho_generico.split("/")


# ---------------------------------------------------------------------------
# Normalização
# ---------------------------------------------------------------------------

_NUMERO = re.compile(r"^[+-]?\d+(\.\d+)?$")
_DATA_HORA = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")


def _instante(texto: str) -> datetime | None:
    if not _DATA_HORA.match(texto):
        return None
    try:
        return datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        return None


def _comparar_valores(a: str, b: str) -> str:
    """'igual', 'formatacao' (mesmo significado, escrita diferente) ou 'diferente'."""
    if a == b:
        return "igual"
    na, nb = " ".join(a.split()), " ".join(b.split())
    if na == nb:
        return "formatacao"
    if _NUMERO.match(na) and _NUMERO.match(nb):
        try:
            return "formatacao" if Decimal(na) == Decimal(nb) else "diferente"
        except InvalidOperation:
            return "diferente"
    ia, ib = _instante(na), _instante(nb)
    if ia is not None and ib is not None and (ia.tzinfo is None) == (ib.tzinfo is None) and ia == ib:
        return "formatacao"
    return "diferente"


def _exibir(valor: str | None) -> str:
    if valor is None:
        return AUSENTE
    if valor == "":
        return VAZIO
    return valor if len(valor) <= TAMANHO_MAXIMO_VALOR else valor[:TAMANHO_MAXIMO_VALOR] + "…"


# ---------------------------------------------------------------------------
# Classificação
# ---------------------------------------------------------------------------
# Lista CONSERVADORA: poucos campos marcados como relevantes, para não gerar ruído.
# Sufixos de caminho genérico (sem índices). Ajuste conforme a experiência de suporte.

_IDENTIFICADORES_DE_EMISSAO = (
    # NF-e / NFC-e
    "ide/nNF", "ide/serie", "ide/cNF", "ide/cDV", "ide/dhEmi", "ide/dhSaiEnt", "ide/verProc", "infNFe/@Id",
    # NFS-e Nacional
    "infDPS/@Id", "infDPS/nDPS", "infDPS/serie", "infDPS/dhEmi", "infDPS/verAplic",
    "infNFSe/@Id", "infNFSe/nNFSe", "infNFSe/nDFSe", "infNFSe/dhProc", "infNFSe/verAplic",
    # NFS-e ABRASF
    "InfNfse/@Id", "InfNfse/Numero", "InfNfse/CodigoVerificacao", "InfNfse/DataEmissao",
    "IdentificacaoRps/Numero", "IdentificacaoRps/Serie", "InfRps/@Id", "InfRps/DataEmissao",
    "InfDeclaracaoPrestacaoServico/@Id", "Rps/DataEmissao",
)

_NFE = ("NFe", "NFCe")
_NACIONAL = ("NFSe Nacional",)
_ABRASF = ("NFSe ABRASF",)

# GRUPOS: qualquer campo dentro destes grupos é provavelmente relevante.
# (layouts, tags do grupo, motivo). A primeira regra que casar vence.
GRUPOS_RELEVANTES: list[tuple[tuple[str, ...], set[str], str]] = [
    (_NFE + _NACIONAL, {"IBSCBS", "IBSCBSTot", "gIBSCBS"}, "IBS/CBS (Reforma Tributária)"),
    (_NFE, {"total"}, "Total da nota"),
    (_NFE, {"imposto", "impostoDevol"}, "Imposto do item"),
    (_NFE, {"pag"}, "Pagamento: forma, valor e troco são validados pela SEFAZ (principalmente na NFC-e)"),
    (_NFE, {"cobr"}, "Cobrança: fatura e duplicatas"),
    (_NFE, {"NFref"}, "Documento referenciado (devolução, complemento ou ajuste)"),
    (_NFE, {"comb", "med", "arma", "veicProd", "rastro", "DI", "detExport", "exporta"},
     "Grupo específico do produto (combustível, medicamento, rastreabilidade, importação ou exportação)"),
    (_NACIONAL, {"valores"}, "Valores ou tributos do serviço"),
    (_NACIONAL, {"regTrib"}, "Regime tributário do prestador"),
    (_NACIONAL, {"subst"}, "Substituição de NFS-e"),  # (inferido — confirmar)
    (_NACIONAL, {"comExt", "obra"}, "Comércio exterior ou obra de construção civil"),  # (inferido — confirmar)
    (_ABRASF, {"Valores", "ValoresNfse"}, "Valores ou tributos do serviço"),
    (_ABRASF, {"ConstrucaoCivil"}, "Construção civil (código da obra ou ART)"),
    (_ABRASF, {"RpsSubstituido"}, "Substituição de RPS/NFS-e"),
]

# CAMPOS: sufixos de caminho (sem índices) que são provavelmente relevantes.
# (layouts, sufixos, motivo). Para incluir ou tirar um campo, edite só esta tabela.
CAMPOS_RELEVANTES: list[tuple[tuple[str, ...], tuple[str, ...], str]] = [
    # --- NF-e / NFC-e: itens ---
    (_NFE, ("det/prod/NCM", "det/prod/CFOP", "det/prod/CEST", "det/prod/EXTIPI", "det/prod/cBenef",
            "det/prod/indEscala", "det/prod/CNPJFab", "det/prod/nFCI"),
     "Classificação fiscal do item"),
    (_NFE, ("det/prod/vProd", "det/prod/vDesc", "det/prod/vFrete", "det/prod/vSeg", "det/prod/vOutro",
            "det/prod/indTot"),
     "Valor do item que entra no total da nota"),
    (_NFE, ("det/prod/cEAN", "det/prod/cEANTrib"), "GTIN (código de barras): validado pela SEFAZ"),
    (_NFE, ("det/prod/uTrib", "det/prod/qTrib", "det/prod/vUnTrib"),
     "Unidade ou quantidade tributável: base dos impostos cobrados por unidade"),
    # --- NF-e / NFC-e: operação e partes ---
    (_NFE, ("ide/mod", "ide/tpAmb", "ide/cUF", "ide/cMunFG", "ide/finNFe", "ide/tpNF", "ide/idDest",
            "ide/indFinal", "ide/indPres", "ide/tpEmis", "ide/indIntermed"),
     "Dado fiscal da operação"),
    (_NFE, ("emit/CRT",), "Regime tributário do emitente"),
    (_NFE, ("emit/CNPJ", "emit/CPF", "emit/IE", "emit/IEST", "emit/IM", "emit/CNAE", "emit/enderEmit/UF",
            "emit/enderEmit/cMun"),
     "Documento, inscrição ou localização fiscal do emitente"),
    (_NFE, ("dest/CNPJ", "dest/CPF", "dest/idEstrangeiro", "dest/IE", "dest/indIEDest", "dest/ISUF", "dest/IM",
            "dest/enderDest/UF", "dest/enderDest/cMun", "dest/enderDest/cPais"),
     "Documento, inscrição ou localização fiscal do destinatário"),
    (_NFE, ("infIntermed/CNPJ",), "Intermediador da operação (marketplace)"),
    (_NFE, ("transp/modFrete",), "Modalidade do frete: tem regras por modelo e tipo de operação"),
    (_NFE, ("infRespTec/CNPJ", "infRespTec/idCSRT", "infRespTec/hashCSRT"),
     "Responsável técnico: exigido em parte das UFs"),
    # --- NFS-e Nacional (conferidos em XML real, exceto os marcados) ---
    (_NACIONAL, ("serv/cServ/cTribNac", "serv/cServ/cTribMun", "serv/cServ/cNBS"),
     "Código do serviço"),  # cTribMun e cNBS: (inferido — confirmar)
    (_NACIONAL, ("serv/locPrest/cLocPrestacao", "serv/locPrest/cPaisPrestacao", "infNFSe/cLocIncid",
                 "infDPS/cLocEmi", "toma/end/endNac/cMun"),
     "Município de prestação, incidência, emissão ou do tomador"),  # cPaisPrestacao: (inferido — confirmar)
    (_NACIONAL, ("infDPS/tpAmb", "infDPS/tpEmit", "infDPS/dCompet"),
     "Dado fiscal da emissão (ambiente, quem emite ou competência)"),
    (_NACIONAL, ("prest/CNPJ", "prest/CPF", "prest/IM", "toma/CNPJ", "toma/CPF", "toma/NIF", "interm/CNPJ",
                 "interm/CPF"),
     "Documento do prestador, tomador ou intermediário"),  # IM, NIF e interm: (inferido — confirmar)
    # --- NFS-e ABRASF (ItemListaServico, CodigoMunicipio e IssRetido conferidos; demais inferidos) ---
    (_ABRASF, ("Servico/ItemListaServico", "Servico/CodigoTributacaoMunicipio", "Servico/CodigoCnae"),
     "Código do serviço"),
    (_ABRASF, ("Servico/CodigoMunicipio", "Servico/MunicipioIncidencia", "Servico/CodigoPais",
               "Tomador/Endereco/CodigoMunicipio", "TomadorServico/Endereco/CodigoMunicipio"),
     "Município de prestação, incidência ou do tomador"),
    (_ABRASF, ("Servico/IssRetido", "Servico/ResponsavelRetencao", "Servico/ExigibilidadeISS",
               "Servico/NumeroProcesso"),
     "Tributação do ISS"),
    (_ABRASF, ("OptanteSimplesNacional", "RegimeEspecialTributacao", "IncentivoFiscal", "IncentivadorCultural",
               "NaturezaOperacao"),
     "Regime ou tributação do prestador"),
    (_ABRASF, ("InfDeclaracaoPrestacaoServico/Competencia", "Rps/Status"),
     "Competência ou situação do RPS"),
]

# ABRASF: documento das partes depende do grupo onde está (Prestador x Tomador x Intermediário)
_PARTES_ABRASF = {
    "Documento do prestador": {"Prestador", "PrestadorServico", "IdentificacaoPrestador"},
    "Documento do tomador": {"Tomador", "TomadorServico", "IdentificacaoTomador"},
    "Documento do intermediário": {"Intermediario", "IntermediarioServico", "IdentificacaoIntermediario"},
}

_GRUPOS_FISCAIS = {"imposto", "ICMS", "IPI", "PIS", "COFINS", "ISSQN", "ICMSUFDest", "II", "IBSCBS", "gIBSCBS",
                   "IBSCBSTot", "total", "ICMSTot", "ISSQNtot", "retTrib", "NFref", "valores", "trib",
                   "tribMun", "tribFed", "totTrib", "regTrib", "Valores", "ValoresNfse", "pag", "detPag",
                   "cobr", "comb", "med", "rastro", "DI", "exporta"}


def _termina_com(segmentos: list[str], *sufixos: str) -> bool:
    for sufixo in sufixos:
        partes = sufixo.split("/")
        if len(partes) <= len(segmentos) and segmentos[-len(partes):] == partes:
            return True
    return False


def _classificar(generico: str, layout: str, grupo: bool = False) -> tuple[str, str]:
    s = _segmentos(generico)

    # 1) Provavelmente irrelevante: muda a cada emissão
    if "Signature" in s:
        return IRRELEVANTE, "Assinatura digital: muda a cada emissão"
    if "protNFe" in s or "infProt" in s:
        return IRRELEVANTE, "Protocolo de autorização: muda a cada emissão"
    if "infNFeSupl" in s:
        return IRRELEVANTE, "QR Code/URL de consulta: muda junto com a chave"
    if _termina_com(s, *_IDENTIFICADORES_DE_EMISSAO):
        return IRRELEVANTE, "Identificador ou data/hora que muda a cada emissão"

    # 2) Provavelmente relevante: grupos, campos e documentos das partes (ABRASF)
    for layouts, tags, motivo in GRUPOS_RELEVANTES:
        if layout in layouts and tags & set(s):
            return RELEVANTE, motivo
    for layouts, sufixos, motivo in CAMPOS_RELEVANTES:
        if layout in layouts and _termina_com(s, *sufixos):
            return RELEVANTE, motivo
    if layout == "NFSe ABRASF" and s[-1] in {"Cnpj", "Cpf", "InscricaoMunicipal"}:
        for motivo, grupos in _PARTES_ABRASF.items():
            if grupos & set(s):
                return RELEVANTE, motivo

    if grupo:
        if s[-1] == "det":
            return RELEVANTE, "Item inteiro adicionado ou removido"
        if s[-1] in _GRUPOS_FISCAIS:
            return RELEVANTE, "Grupo fiscal adicionado ou removido"
        return NEUTRA, "Grupo sem impacto tributário direto"
    return NEUTRA, "Sem impacto tributário direto (texto, descrição, endereço ou contato)"


# ---------------------------------------------------------------------------
# Cruzamento com o retorno de rejeição (HEURÍSTICA)
# ---------------------------------------------------------------------------

# palavra-chave (sem acento, minúscula) -> tags relacionadas
_PALAVRAS_TAGS = {
    "ncm": {"NCM"}, "cfop": {"CFOP"}, "cest": {"CEST"}, "cst": {"CST"}, "cclasstrib": {"cClassTrib"},
    "cnpj": {"CNPJ", "Cnpj"}, "cpf": {"CPF", "Cpf"},
    "inscricao estadual": {"IE", "indIEDest"}, "inscricao municipal": {"IM", "InscricaoMunicipal"},
    "aliquota": {"pAliq", "Aliquota", "pIBSUF", "pIBSMun", "pCBS"},
    "item da lista": {"ItemListaServico"},
    "codigo de tributacao": {"cTribNac", "cTribMun", "CodigoTributacaoMunicipio"},
    "codigo do servico": {"cTribNac", "cTribMun", "ItemListaServico", "CodigoTributacaoMunicipio"},
    "municipio": {"cMun", "cMunFG", "CodigoMunicipio", "MunicipioIncidencia", "cLocIncid", "cLocPrestacao",
                  "cLocEmi"},
    "competencia": {"dCompet", "Competencia"},
    "data de emissao": {"dhEmi", "DataEmissao"},
    "chave de acesso": {"@Id", "chNFe", "cDV"},
    "ambiente": {"tpAmb"},
    "simples nacional": {"CRT", "opSimpNac", "OptanteSimplesNacional"},
    "regime": {"CRT", "regTrib", "RegimeEspecialTributacao", "OptanteSimplesNacional"},
    "retencao": {"tpRetISSQN", "IssRetido"}, "retido": {"tpRetISSQN", "IssRetido"},
    "discriminacao": {"Discriminacao", "xDescServ"},
    "ibs": {"IBSCBS", "vIBS", "pIBSUF", "pIBSMun", "vIBSUF", "vIBSMun"},
    "cbs": {"IBSCBS", "vCBS", "pCBS"},
}
_PARTES = {
    "tomador": {"toma", "dest", "Tomador", "TomadorServico", "IdentificacaoTomador"},
    "destinatario": {"toma", "dest", "Tomador", "TomadorServico", "IdentificacaoTomador"},
    "prestador": {"prest", "emit", "Prestador", "PrestadorServico", "IdentificacaoPrestador"},
    "emitente": {"prest", "emit", "Prestador", "PrestadorServico", "IdentificacaoPrestador"},
}
# tags de documento/cadastro: aqui a parte citada (tomador, prestador...) precisa bater
_TAGS_DE_PARTE = {"CNPJ", "Cnpj", "CPF", "Cpf", "IE", "IM", "InscricaoMunicipal", "indIEDest"}


@dataclass
class _Alvo:
    ocorrencia: Ocorrencia
    tags: set[str]
    partes: set[str]
    item: int | None


def _alvo(ocorrencia: Ocorrencia) -> _Alvo:
    tags = set(campos_relacionados(ocorrencia.codigo)) if ocorrencia.origem == "SEFAZ" else set()
    tags |= set(re.findall(r"<\s*/?\s*([A-Za-z_][\w.-]*)", ocorrencia.mensagem))
    texto = normalizar_texto(ocorrencia.mensagem)
    for palavra, relacionadas in _PALAVRAS_TAGS.items():
        if re.search(rf"\b{re.escape(palavra)}\b", texto):
            tags |= relacionadas
    partes: set[str] = set()
    for palavra, relacionadas in _PARTES.items():
        if re.search(rf"\b{palavra}\b", texto):
            partes |= relacionadas
    item = re.search(r"nitem\s*[:=]\s*(\d+)", texto)
    return _Alvo(ocorrencia, tags, partes, int(item.group(1)) if item else None)


def _casa_com_alvo(caminhos: list[str], alvo: _Alvo) -> bool:
    for caminho in caminhos:
        segmentos_reais = caminho.split("/")
        segmentos = set(re.sub(r"\[\d+\]", "", caminho).split("/"))
        tags_comuns = segmentos & alvo.tags
        if not tags_comuns:
            continue
        if alvo.partes and tags_comuns <= _TAGS_DE_PARTE and not (segmentos & alvo.partes):
            continue
        if alvo.item is not None and "det" in segmentos:
            if f"det[{alvo.item}]" not in segmentos_reais and not (alvo.item == 1 and "det" in segmentos_reais):
                continue
        return True
    return False


def _descrever_ocorrencia(o: Ocorrencia) -> str:
    if o.origem == "SEFAZ":
        info = consultar_cstat(o.codigo)
        return f"cStat {o.codigo}" + (f" ({info.descricao})" if info else "")
    mensagem = o.mensagem if len(o.mensagem) <= 90 else o.mensagem[:90] + "…"
    return f"{o.origem} código {o.codigo}: {mensagem}"


def _cruzar(diferencas: list[Diferenca], retorno: Retorno) -> None:
    alvos = [_alvo(o) for o in retorno.ocorrencias if o.gravidade == "erro"]
    for d in diferencas:
        caminhos = [d.caminho] + [c for c, _ in d.detalhes]
        for alvo in alvos:
            if _casa_com_alvo(caminhos, alvo):
                d.relacionada_rejeicao = True
                d.motivo_relacao = f"Pode estar relacionada a: {_descrever_ocorrencia(alvo.ocorrencia)}"
                break


# ---------------------------------------------------------------------------
# Comparação
# ---------------------------------------------------------------------------

def _achar(raiz: ET.Element, tag: str) -> ET.Element | None:
    return raiz if raiz.tag == tag else raiz.find(f".//{tag}")


def _elementos_comparaveis(a: DocumentoCarregado, b: DocumentoCarregado) -> tuple[ET.Element, ET.Element]:
    for tag in ELEMENTO_BASE.get(a.layout, ()):
        ea, eb = _achar(a.raiz, tag), _achar(b.raiz, tag)
        if ea is not None and eb is not None:
            return ea, eb
    return a.raiz, b.raiz


def _resumo_grupo(caminho: str, nos: dict[str, _No]) -> tuple[str, list[tuple[str, str]]]:
    prefixo = caminho + "/"
    detalhes = [(c, _exibir(n.valor)) for c, n in nos.items() if c.startswith(prefixo) and n.valor is not None]
    rotulo = "item" if re.sub(r"\[\d+\]$", "", caminho).endswith("/det") else "grupo"
    destaques = [f"{c.rsplit('/', 1)[1]}: {v}" for c, v in detalhes
                 if c.rsplit("/", 1)[1] in {"xProd", "vProd", "NCM", "CFOP", "xDescServ", "vServ"}][:3]
    texto = f"{rotulo} com {len(detalhes)} campo(s)"
    if destaques:
        texto += " (" + "; ".join(destaques) + ")"
    return texto, detalhes


def comparar_documentos(antes: DocumentoCarregado, depois: DocumentoCarregado,
                        retorno: Retorno | None = None) -> ResultadoComparacao:
    if antes.layout != depois.layout:
        raise ErroEntrada(f"Os documentos são de tipos diferentes: antes = {antes.nome_layout}, "
                          f"depois = {depois.nome_layout}. O comparador só compara documentos do mesmo tipo.")
    layout = antes.layout
    raiz_a, raiz_b = _elementos_comparaveis(antes, depois)
    if raiz_a.tag != raiz_b.tag:
        raise ErroEntrada(f"Não encontrei a mesma estrutura nos dois arquivos (<{raiz_a.tag}> x <{raiz_b.tag}>).")

    repetidos: set[str] = set()
    _repetidos(raiz_a, repetidos)
    _repetidos(raiz_b, repetidos)
    nos_a, nos_b = _achatar(raiz_a, repetidos), _achatar(raiz_b, repetidos)

    diferencas: list[Diferenca] = []
    formatacao = 0
    resumidos: list[str] = []

    def coberto(caminho: str) -> bool:
        return any(caminho.startswith(r + "/") for r in resumidos)

    def adicionar(caminho: str, generico: str, antes_v: str, depois_v: str, tipo: str,
                  classificacao: tuple[str, str], detalhes=None) -> None:
        rotulo = rotulo_para_caminho(layout, generico)
        diferencas.append(Diferenca(
            caminho=caminho, campo=rotulo or caminho, antes=antes_v, depois=depois_v, tipo=tipo,
            classificacao=classificacao[0], motivo=classificacao[1], detalhes=detalhes or [],
            ordem=len(diferencas),
        ))

    # ordem do documento "depois"; o que só existe no "antes" vem em seguida
    caminhos = list(nos_b) + [c for c in nos_a if c not in nos_b]
    for caminho in caminhos:
        if coberto(caminho):
            continue
        a, b = nos_a.get(caminho), nos_b.get(caminho)
        no = b or a

        if a is not None and b is not None:
            if a.valor is None and b.valor is None:
                continue  # grupo presente nos dois: os filhos são comparados um a um
            if a.assinatura or b.assinatura:
                if a.valor != b.valor:
                    adicionar(caminho, no.generico, "assinatura digital", "assinatura digital diferente",
                              "alterado", (IRRELEVANTE, "Assinatura digital: muda a cada emissão"))
                continue
            if (a.valor is None) != (b.valor is None):
                adicionar(caminho, no.generico,
                          "grupo" if a.valor is None else _exibir(a.valor),
                          "grupo" if b.valor is None else _exibir(b.valor),
                          "alterado", (NEUTRA, "Mudou a estrutura: um lado tem valor, o outro tem subcampos"))
                continue
            comparacao = _comparar_valores(a.valor, b.valor)
            if comparacao == "formatacao":
                formatacao += 1
            elif comparacao == "diferente":
                adicionar(caminho, no.generico, _exibir(a.valor), _exibir(b.valor), "alterado",
                          _classificar(no.generico, layout))
            continue

        # existe em só um dos lados; se o pai também não existe, já foi resumido acima
        pai = _pai(caminho)
        if pai is not None and (pai not in nos_a or pai not in nos_b):
            continue
        removido = b is None
        if no.valor is None or no.assinatura:
            resumo, detalhes = _resumo_grupo(caminho, nos_a if removido else nos_b)
            if no.assinatura:
                resumo, detalhes = "assinatura digital", []
            resumidos.append(caminho)
            classificacao = _classificar(no.generico, layout, grupo=True)
            adicionar(caminho, no.generico, resumo if removido else AUSENTE, AUSENTE if removido else resumo,
                      "grupo_removido" if removido else "grupo_adicionado", classificacao, detalhes)
        elif no.valor == "":
            adicionar(caminho, no.generico, VAZIO if removido else AUSENTE, AUSENTE if removido else VAZIO,
                      "vazio_ausente", (NEUTRA, "Campo vazio x ausente"))
        else:
            adicionar(caminho, no.generico, _exibir(no.valor) if removido else AUSENTE,
                      AUSENTE if removido else _exibir(no.valor),
                      "removido" if removido else "adicionado", _classificar(no.generico, layout))

    resultado = ResultadoComparacao(layout, raiz_a.tag, diferencas, formatacao)
    if retorno is not None:
        resultado.retorno_tipo = retorno.tipo
        if any(o.gravidade == "erro" for o in retorno.ocorrencias):
            _cruzar(diferencas, retorno)
        else:
            resultado.avisos.append("O retorno informado não traz rejeição; o cruzamento não foi feito.")

    diferencas.sort(key=lambda d: (not d.relacionada_rejeicao, _ORDEM_CLASSIFICACAO[d.classificacao], d.ordem))
    return resultado


def comparar(antes: bytes | str, depois: bytes | str,
             retorno: bytes | str | None = None) -> ResultadoComparacao:
    """Ponto de entrada: recebe o conteúdo dos arquivos (bytes) ou texto colado."""
    doc_antes = carregar_documento(antes, "XML que funcionava (antes)")
    doc_depois = carregar_documento(depois, "XML com problema (depois)")

    retorno_lido: Retorno | None = None
    aviso_retorno: str | None = None
    if retorno is not None and (retorno.strip() if isinstance(retorno, str) else retorno.strip()):
        try:
            retorno_lido = carregar_retorno(retorno, "Retorno da rejeição")
        except ErroEntrada as e:
            aviso_retorno = f"{e} O cruzamento com o retorno não foi feito."
        else:
            if retorno_lido is None:
                aviso_retorno = "Não reconheci o retorno da rejeição. O cruzamento não foi feito."

    resultado = comparar_documentos(doc_antes, doc_depois, retorno_lido)
    if aviso_retorno:
        resultado.avisos.insert(0, aviso_retorno)
    return resultado


# ---------------------------------------------------------------------------
# Relatórios
# ---------------------------------------------------------------------------

COLUNAS_RELATORIO = ["campo", "caminho", "antes", "depois", "classificacao", "motivo", "relacionada_rejeicao"]


def _linha(d: Diferenca) -> dict[str, str]:
    return {
        "campo": d.campo,
        "caminho": d.caminho,
        "antes": d.antes,
        "depois": d.depois,
        "classificacao": d.rotulo_classificacao,
        "motivo": d.motivo,
        "relacionada_rejeicao": d.motivo_relacao if d.relacionada_rejeicao else "",
    }


def para_csv(resultado: ResultadoComparacao) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=COLUNAS_RELATORIO, delimiter=";")
    writer.writeheader()
    for d in resultado.diferencas:
        writer.writerow(_linha(d))
    return buffer.getvalue().encode("utf-8-sig")


def para_json(resultado: ResultadoComparacao) -> str:
    dados = {
        "tipo_documento": resultado.nome_layout,
        "elemento_comparado": resultado.elemento_base,
        "resumo": resultado.resumo(),
        "contagens": resultado.contagens(),
        "retorno": resultado.retorno_tipo,
        "avisos": resultado.avisos,
        "diferencas": [
            {**_linha(d), "tipo": d.tipo,
             "detalhes": [{"caminho": c, "valor": v} for c, v in d.detalhes]}
            for d in resultado.diferencas
        ],
    }
    return json.dumps(dados, ensure_ascii=False, indent=2)


def _celula_md(texto: str) -> str:
    return texto.replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def para_markdown(resultado: ResultadoComparacao) -> str:
    linhas = [
        f"## Comparação de XMLs ({resultado.nome_layout})",
        "",
        resultado.resumo(),
        "",
    ]
    linhas += [f"> {aviso}" for aviso in resultado.avisos]
    if resultado.avisos:
        linhas.append("")
    if resultado.diferencas:
        linhas += ["| Campo | Caminho | Antes | Depois | Classificação | Motivo | Relação com a rejeição |",
                   "| --- | --- | --- | --- | --- | --- | --- |"]
        for d in resultado.diferencas:
            linha = _linha(d)
            linhas.append("| " + " | ".join(_celula_md(linha[c]) for c in COLUNAS_RELATORIO) + " |")
        linhas += ["", "_A relação com a rejeição é uma estimativa (heurística), não uma certeza._"]
    return "\n".join(linhas) + "\n"


def para_dict(d: Diferenca) -> dict:
    """Representação completa de uma diferença (usada em testes e integrações)."""
    return asdict(d)
