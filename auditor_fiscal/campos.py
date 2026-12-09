"""Dicionário de campos: onde cada dado fica em cada layout e como chamá-lo em português.

É a base compartilhada entre funcionalidades:
- comparador de XMLs: mostra "Valor total da nota" em vez de `infNFe/total/ICMSTot/vNF`;
- extrator de dados (planejado): encontra o campo pelos caminhos e sinônimos;
- anonimizador (planejado): usa `sensivel` para saber o que trocar.

Os caminhos são SUFIXOS de caminho genérico (sem índices como [2]), relativos ao documento.
Caminhos marcados "(inferido — confirmar)" ainda não foram conferidos em XML real do layout.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Campo:
    rotulo: str
    caminhos: dict[str, tuple[str, ...]]  # layout -> sufixos de caminho possíveis
    sinonimos: tuple[str, ...] = ()
    sensivel: str | None = None  # identificacao, contato, endereco, valores ou None


_NFE = ("NFe", "NFCe")


def _nfe(*sufixos: str) -> dict[str, tuple[str, ...]]:
    return {layout: sufixos for layout in _NFE}


CAMPOS: dict[str, Campo] = {
    # --- Identificação do documento --------------------------------------------
    "numero": Campo("Número do documento", {
        **_nfe("ide/nNF"),
        "NFSe Nacional": ("infDPS/nDPS", "infNFSe/nNFSe"),
        "NFSe ABRASF": ("InfNfse/Numero", "IdentificacaoRps/Numero"),
    }, ("número", "numero da nota")),
    "serie": Campo("Série", {
        **_nfe("ide/serie"),
        "NFSe Nacional": ("infDPS/serie",),
        "NFSe ABRASF": ("IdentificacaoRps/Serie",),
    }),
    "data_emissao": Campo("Data de emissão", {
        **_nfe("ide/dhEmi"),
        "NFSe Nacional": ("infDPS/dhEmi",),
        "NFSe ABRASF": ("InfNfse/DataEmissao", "InfRps/DataEmissao", "Rps/DataEmissao"),
    }, ("emissão", "data")),
    "competencia": Campo("Competência", {
        "NFSe Nacional": ("infDPS/dCompet",),
        "NFSe ABRASF": ("Competencia",),  # (inferido — confirmar)
    }),
    "chave": Campo("Chave de acesso / Id", {
        **_nfe("infNFe/@Id", "chNFe"),
        "NFSe Nacional": ("infDPS/@Id", "infNFSe/@Id"),
        "NFSe ABRASF": ("InfDeclaracaoPrestacaoServico/@Id", "InfRps/@Id", "InfNfse/@Id"),
    }, ("chave", "id")),
    "codigo_numerico": Campo("Código numérico da chave (cNF)", _nfe("ide/cNF")),
    "digito_chave": Campo("Dígito verificador da chave (cDV)", _nfe("ide/cDV")),
    "modelo": Campo("Modelo do documento", _nfe("ide/mod")),
    "ambiente": Campo("Ambiente (produção/homologação)", {
        **_nfe("ide/tpAmb"),
        "NFSe Nacional": ("infDPS/tpAmb",),
    }),
    "natureza_operacao": Campo("Natureza da operação", _nfe("ide/natOp")),
    "finalidade": Campo("Finalidade da NF-e", _nfe("ide/finNFe")),
    "municipio_fato_gerador": Campo("Município do fato gerador", _nfe("ide/cMunFG")),

    # --- Emitente / prestador -----------------------------------------------------
    "emitente_documento": Campo("CNPJ/CPF do emitente/prestador", {
        **_nfe("emit/CNPJ", "emit/CPF"),
        "NFSe Nacional": ("prest/CNPJ", "prest/CPF", "infNFSe/emit/CNPJ", "infNFSe/emit/CPF"),
        "NFSe ABRASF": ("Prestador/CpfCnpj/Cnpj", "Prestador/CpfCnpj/Cpf", "Prestador/Cnpj",
                        "IdentificacaoPrestador/Cnpj", "IdentificacaoPrestador/CpfCnpj/Cnpj"),
    }, ("prestador", "emitente", "cnpj do prestador"), "identificacao"),
    "emitente_nome": Campo("Nome do emitente/prestador", {
        **_nfe("emit/xNome"),
        "NFSe Nacional": ("prest/xNome", "infNFSe/emit/xNome"),
        "NFSe ABRASF": ("PrestadorServico/RazaoSocial",),
    }, ("razão social do emitente",), "identificacao"),
    "emitente_ie": Campo("Inscrição estadual do emitente", _nfe("emit/IE"), (), "identificacao"),
    "emitente_im": Campo("Inscrição municipal do prestador", {
        "NFSe Nacional": ("prest/IM",),  # (inferido — confirmar)
        "NFSe ABRASF": ("Prestador/InscricaoMunicipal", "IdentificacaoPrestador/InscricaoMunicipal"),
    }, ("inscrição municipal",), "identificacao"),
    "regime_emitente": Campo("Regime tributário do emitente (CRT)", _nfe("emit/CRT")),
    "regime_simples_prestador": Campo("Situação no Simples Nacional do prestador", {
        "NFSe Nacional": ("prest/regTrib/opSimpNac",),
        "NFSe ABRASF": ("OptanteSimplesNacional",),
    }),

    # --- Destinatário / tomador -----------------------------------------------------
    "tomador_documento": Campo("CNPJ/CPF do destinatário/tomador", {
        **_nfe("dest/CNPJ", "dest/CPF"),
        "NFSe Nacional": ("toma/CNPJ", "toma/CPF"),
        "NFSe ABRASF": ("TomadorServico/IdentificacaoTomador/CpfCnpj/Cnpj",
                        "TomadorServico/IdentificacaoTomador/CpfCnpj/Cpf",
                        "Tomador/IdentificacaoTomador/CpfCnpj/Cnpj",
                        "Tomador/IdentificacaoTomador/CpfCnpj/Cpf"),
    }, ("tomador", "destinatário", "cliente"), "identificacao"),
    "tomador_nome": Campo("Nome do destinatário/tomador", {
        **_nfe("dest/xNome"),
        "NFSe Nacional": ("toma/xNome",),
        "NFSe ABRASF": ("TomadorServico/RazaoSocial", "Tomador/RazaoSocial"),
    }, ("tomador", "destinatário", "cliente", "razão social"), "identificacao"),
    "tomador_ie": Campo("Inscrição estadual do destinatário", _nfe("dest/IE"), (), "identificacao"),
    "tomador_email": Campo("E-mail do destinatário/tomador", {
        **_nfe("dest/email"),
        "NFSe Nacional": ("toma/email",),
    }, ("e-mail",), "contato"),

    # --- Itens (NF-e) ---------------------------------------------------------------
    "item_ncm": Campo("NCM do item", _nfe("det/prod/NCM")),
    "item_cfop": Campo("CFOP do item", _nfe("det/prod/CFOP")),
    "item_cest": Campo("CEST do item", _nfe("det/prod/CEST")),
    "item_descricao": Campo("Descrição do item", _nfe("det/prod/xProd")),
    "item_quantidade": Campo("Quantidade do item", _nfe("det/prod/qCom")),
    "item_valor_unitario": Campo("Valor unitário do item", _nfe("det/prod/vUnCom"), (), "valores"),
    "item_valor": Campo("Valor do item (vProd)", _nfe("det/prod/vProd"), (), "valores"),

    # --- Totais (NF-e) --------------------------------------------------------------
    "total_produtos": Campo("Total dos produtos", _nfe("total/ICMSTot/vProd"), (), "valores"),
    "total_nota": Campo("Valor total da nota", _nfe("total/ICMSTot/vNF"), ("valor total",), "valores"),
    "total_ibscbs_base": Campo("Base de cálculo do IBS/CBS (total)", _nfe("total/IBSCBSTot/vBCIBSCBS"),
                               (), "valores"),
    "total_ibs": Campo("Total do IBS", _nfe("total/IBSCBSTot/gIBS/vIBS"), (), "valores"),
    "total_cbs": Campo("Total da CBS", _nfe("total/IBSCBSTot/gCBS/vCBS"), (), "valores"),

    # --- Serviço (NFS-e) ------------------------------------------------------------
    "servico_codigo_nacional": Campo("Código de tributação nacional", {
        "NFSe Nacional": ("serv/cServ/cTribNac",),
    }, ("código de tributação", "código do serviço")),
    "servico_codigo_municipal": Campo("Código de tributação municipal", {
        "NFSe Nacional": ("serv/cServ/cTribMun",),  # (inferido — confirmar)
        "NFSe ABRASF": ("Servico/CodigoTributacaoMunicipio",),  # (inferido — confirmar)
    }),
    "servico_item_lista": Campo("Item da lista de serviços (LC 116)", {
        "NFSe ABRASF": ("Servico/ItemListaServico",),
    }, ("item da lista",)),
    "servico_descricao": Campo("Descrição do serviço", {
        "NFSe Nacional": ("serv/cServ/xDescServ",),
        "NFSe ABRASF": ("Servico/Discriminacao",),
    }, ("discriminação",)),
    "servico_municipio": Campo("Município de prestação", {
        "NFSe Nacional": ("serv/locPrest/cLocPrestacao",),
        "NFSe ABRASF": ("Servico/CodigoMunicipio",),
    }, ("município",)),
    "servico_municipio_incidencia": Campo("Município de incidência do ISS", {
        "NFSe Nacional": ("infNFSe/cLocIncid",),
        "NFSe ABRASF": ("Servico/MunicipioIncidencia",),  # (inferido — confirmar)
    }),
    "servico_valor": Campo("Valor do serviço", {
        "NFSe Nacional": ("valores/vServPrest/vServ",),
        "NFSe ABRASF": ("Servico/Valores/ValorServicos",),
    }, ("valor do serviço",), "valores"),
    "servico_valor_liquido": Campo("Valor líquido da NFS-e", {
        "NFSe Nacional": ("infNFSe/valores/vLiq",),
        "NFSe ABRASF": ("ValoresNfse/ValorLiquidoNfse",),  # (inferido — confirmar)
    }, (), "valores"),
    "servico_aliquota": Campo("Alíquota do ISS", {
        "NFSe Nacional": ("trib/tribMun/pAliq",),  # (inferido — confirmar)
        "NFSe ABRASF": ("Servico/Valores/Aliquota",),
    }, ("alíquota",)),
    "servico_iss_retido": Campo("ISS retido", {
        "NFSe Nacional": ("trib/tribMun/tpRetISSQN",),
        "NFSe ABRASF": ("Servico/IssRetido",),
    }, ("retenção",)),
    "servico_tributacao_iss": Campo("Tributação do ISSQN", {
        "NFSe Nacional": ("trib/tribMun/tribISSQN",),
        "NFSe ABRASF": ("Servico/ExigibilidadeISS",),  # (inferido — confirmar)
    }),
}


def _segmentos(caminho: str) -> list[str]:
    return [s for s in caminho.split("/") if s]


def rotulo_para_caminho(layout: str, caminho_generico: str) -> str | None:
    """Rótulo amigável do campo cujo sufixo casa com o caminho (o sufixo mais longo vence)."""
    segmentos = _segmentos(caminho_generico)
    melhor: tuple[int, str] | None = None
    for campo in CAMPOS.values():
        for sufixo in campo.caminhos.get(layout, ()):
            partes = _segmentos(sufixo)
            if len(partes) <= len(segmentos) and segmentos[-len(partes):] == partes:
                if melhor is None or len(partes) > melhor[0]:
                    melhor = (len(partes), campo.rotulo)
    return melhor[1] if melhor else None
