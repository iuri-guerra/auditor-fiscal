"""Tabela de códigos de status (cStat) da SEFAZ para NF-e/NFC-e, com sugestão de correção.

Inclui as rejeições do IBS/CBS da Reforma Tributária (NT 2025.002-RTC v1.53, out/2026).

As descrições são resumos dos motivos do Manual de Orientação do Contribuinte (MOC).
O texto oficial exato pode variar entre versões do manual e entre UFs, por isso o
auditor sempre mostra também o <xMotivo> que veio no próprio XML.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class InfoCStat:
    codigo: str
    tipo: str  # Sucesso, Processamento, Rejeição, Denegação
    descricao: str
    sugestao: str


def _c(codigo: str, tipo: str, descricao: str, sugestao: str) -> InfoCStat:
    return InfoCStat(codigo, tipo, descricao, sugestao)


_TABELA = [
    # --- Sucesso -----------------------------------------------------------
    _c("100", "Sucesso", "Autorizado o uso da NF-e", "Nenhuma ação necessária."),
    _c("101", "Sucesso", "Cancelamento de NF-e homologado", "Nenhuma ação necessária."),
    _c("102", "Sucesso", "Inutilização de número homologado", "Nenhuma ação necessária."),
    _c("135", "Sucesso", "Evento registrado e vinculado à NF-e", "Nenhuma ação necessária."),
    _c("150", "Sucesso", "Autorizado o uso da NF-e, autorização fora de prazo",
       "Nota válida. Verifique por que a transmissão atrasou (contingência, fila travada)."),

    # --- Processamento / status do serviço ----------------------------------
    _c("103", "Processamento", "Lote recebido com sucesso",
       "Consulte o recibo do lote para obter o resultado do processamento."),
    _c("104", "Processamento", "Lote processado",
       "Veja o cStat de cada nota dentro do retorno (protNFe)."),
    _c("105", "Processamento", "Lote em processamento",
       "Aguarde alguns segundos e consulte o recibo novamente. Não reenvie a nota."),
    _c("107", "Processamento", "Serviço em operação", "SEFAZ disponível."),
    _c("108", "Processamento", "Serviço paralisado momentaneamente",
       "Aguarde e tente de novo. Se persistir, avalie emissão em contingência."),
    _c("109", "Processamento", "Serviço paralisado sem previsão",
       "Avalie emissão em contingência (SVC/EPEC/offline, conforme o modelo)."),

    # --- Denegação ----------------------------------------------------------
    _c("110", "Denegação", "Uso denegado",
       "A numeração foi consumida e a nota não pode ser usada. Veja a situação cadastral dos envolvidos."),
    _c("301", "Denegação", "Uso denegado: irregularidade fiscal do emitente",
       "Emitente deve regularizar a inscrição estadual na SEFAZ. A numeração foi consumida."),
    _c("302", "Denegação", "Uso denegado: irregularidade fiscal do destinatário",
       "Confirme a IE do destinatário no Sintegra/CCC. A numeração foi consumida."),

    # --- Rejeições ----------------------------------------------------------
    _c("204", "Rejeição", "Duplicidade de NF-e",
       "Já existe nota com essa chave. Consulte a chave na SEFAZ: se estiver autorizada, "
       "recupere o protocolo em vez de reenviar."),
    _c("205", "Rejeição", "NF-e está denegada na base da SEFAZ",
       "A nota foi denegada antes. Use outro número após resolver a pendência cadastral."),
    _c("206", "Rejeição", "NF-e já está inutilizada na base da SEFAZ",
       "Esse número foi inutilizado. Emita com o próximo número disponível."),
    _c("207", "Rejeição", "CNPJ do emitente inválido",
       "Confira o CNPJ do emitente (dígito verificador, formato e se não há máscara)."),
    _c("208", "Rejeição", "CNPJ do destinatário inválido",
       "Confira o CNPJ do destinatário no cadastro do cliente."),
    _c("209", "Rejeição", "IE do emitente inválida",
       "Confira a inscrição estadual do emitente e a UF informada."),
    _c("210", "Rejeição", "IE do destinatário inválida",
       "Confira a IE do destinatário. Se não for contribuinte, informe indIEDest=9 sem IE."),
    _c("213", "Rejeição", "CNPJ-base do emitente difere do CNPJ-base do certificado digital",
       "O certificado usado não pertence à empresa emitente (nem à matriz). Troque o certificado."),
    _c("215", "Rejeição", "Falha no schema XML",
       "Valide o XML contra o XSD da versão do layout. Procure tags fora de ordem, vazias ou com tamanho errado."),
    _c("217", "Rejeição", "NF-e não consta na base de dados da SEFAZ",
       "Confira a chave consultada e o ambiente (produção x homologação)."),
    _c("218", "Rejeição", "NF-e já está cancelada na base de dados da SEFAZ",
       "Nenhum novo evento pode ser registrado. Verifique o histórico da nota."),
    _c("220", "Rejeição", "Prazo de cancelamento superior ao previsto na legislação",
       "Fora do prazo de cancelamento. Avalie nota de devolução/estorno conforme orientação contábil."),
    _c("225", "Rejeição", "Falha no schema XML da NF-e",
       "Valide o XML contra o XSD. Causas comuns: caractere especial, decimal com vírgula, tag obrigatória vazia."),
    _c("228", "Rejeição", "Data de emissão muito atrasada",
       "A dhEmi está fora do prazo aceito pela SEFAZ. Corrija a data/hora ou o relógio do servidor."),
    _c("233", "Rejeição", "IE do destinatário não cadastrada",
       "Confira a IE no Sintegra/CCC da UF do destinatário."),
    _c("236", "Rejeição", "Chave de acesso com dígito verificador inválido",
       "Recalcule o DV (módulo 11) e confira se a chave foi montada a partir das tags corretas."),
    _c("252", "Rejeição", "Ambiente informado diverge do ambiente de recebimento",
       "tpAmb da nota (1=produção, 2=homologação) não bate com a URL do webservice usado."),
    _c("280", "Rejeição", "Certificado transmissor inválido",
       "Verifique validade, cadeia e senha do certificado digital."),
    _c("297", "Rejeição", "Assinatura difere do calculado",
       "O XML foi alterado depois de assinado (espaços, quebras de linha, encoding). Assine novamente."),
    _c("539", "Rejeição", "Duplicidade de NF-e com diferença na chave de acesso",
       "Já existe nota com mesmo número/série e chave diferente (geralmente cNF ou data mudaram no reenvio). "
       "Consulte a nota original na SEFAZ antes de emitir de novo."),
    _c("564", "Rejeição", "Total do produto/serviço difere do somatório dos itens",
       "vProd do total precisa ser a soma dos vProd dos itens com indTot=1. Confira arredondamentos."),
    _c("610", "Rejeição", "Total da NF difere do somatório dos valores que compõem o total",
       "Recalcule vNF pela fórmula do MOC (produtos, descontos, ST, frete, seguro, outras despesas, IPI...) "
       "e confira os arredondamentos de cada parcela."),
    _c("656", "Rejeição", "Consumo indevido",
       "Aplicação enviando requisições em excesso (loop). Pare os reenvios e aguarde o desbloqueio."),
    _c("694", "Rejeição", "Não informado o grupo de ICMS para a UF de destino",
       "Operação interestadual com consumidor final não contribuinte exige o grupo ICMSUFDest no item."),
    _c("778", "Rejeição", "Informado NCM inexistente",
       "Confira o NCM do produto na tabela vigente (8 dígitos)."),
    _c("806", "Rejeição", "Operação com ICMS-ST sem informação do CEST",
       "Informe o CEST no produto sujeito a substituição tributária."),

    # --- Reforma Tributária: IBS/CBS (NT 2025.002-RTC v1.53) -----------------
    _c("1020", "Rejeição", "CST do IBS/CBS inexistente",
       "Use um CST da tabela oficial de CST-IBS/CBS (Informe Técnico 2025.002), com 3 dígitos."),
    _c("1021", "Rejeição", "Grupo gIBSCBS informado para CST que não permite",
       "Para esse CST (ex.: isenção, imunidade) não envie o grupo de valores gIBSCBS. Confira os indicadores do CST na tabela."),
    _c("1022", "Rejeição", "Grupo gIBSCBS não informado para CST que exige",
       "Esse CST exige base de cálculo, alíquotas e valores: preencha o grupo gIBSCBS do item."),
    _c("1023", "Rejeição", "cClassTrib inexistente",
       "Use um código da tabela de Classificação Tributária do IBS e da CBS vigente (6 dígitos)."),
    _c("1024", "Rejeição", "cClassTrib incompatível com o CST",
       "Os 3 primeiros dígitos do cClassTrib precisam corresponder ao CST informado. Revise o par CST/cClassTrib."),
    _c("1025", "Rejeição", "cClassTrib não permitido para o modelo de documento",
       "Esse cClassTrib não é aceito em NF-e/NFC-e. Confira na tabela as colunas de documentos permitidos."),
    _c("1041", "Rejeição", "Valor do IBS estadual (vIBSUF) difere do calculado",
       "vIBSUF = vBC x pIBSUF (ou alíquota efetiva, se houver redução) - diferimento - devolução, tolerância de R$ 0,01."),
    _c("1052", "Rejeição", "Valor do IBS municipal (vIBSMun) difere do calculado",
       "vIBSMun = vBC x pIBSMun (ou alíquota efetiva) - diferimento - devolução, tolerância de R$ 0,01."),
    _c("1069", "Rejeição", "Valor da CBS (vCBS) difere do calculado",
       "vCBS = vBC x pCBS (ou alíquota efetiva) - diferimento - devolução, tolerância de R$ 0,01."),
    _c("1076", "Rejeição", "Total da base do IBS/CBS (vBCIBSCBS) difere da soma dos itens",
       "Some o vBC de todos os itens com gIBSCBS e informe em IBSCBSTot/vBCIBSCBS."),
    _c("1080", "Rejeição", "Total do IBS estadual difere da soma dos itens",
       "IBSCBSTot/gIBS/gIBSUF/vIBSUF deve ser a soma dos vIBSUF dos itens."),
    _c("1084", "Rejeição", "Total do IBS municipal difere da soma dos itens",
       "IBSCBSTot/gIBS/gIBSMun/vIBSMun deve ser a soma dos vIBSMun dos itens."),
    _c("1085", "Rejeição", "Total do IBS (vIBS) difere da soma dos itens",
       "IBSCBSTot/gIBS/vIBS deve ser a soma dos vIBS dos itens."),
    _c("1091", "Rejeição", "Total da CBS difere da soma dos itens",
       "IBSCBSTot/gCBS/vCBS deve ser a soma dos vCBS dos itens."),
    _c("1115", "Rejeição", "Grupo IBSCBS não informado",
       "Regime normal (CRT 3) deve informar IBS/CBS nos itens desde 03/08/2026. Em nov/2026 essa rejeição "
       "segue adiada em produção, mas a obrigação legal vale. Exceções: devolução e combustíveis monofásicos."),
    _c("1118", "Rejeição", "Grupo IBSCBSTot informado sem itens com IBS/CBS",
       "Só envie o total IBSCBSTot quando pelo menos um item tiver o grupo IBSCBS."),
    _c("1119", "Rejeição", "Grupo IBSCBSTot não informado com itens com IBS/CBS",
       "Se algum item tem IBSCBS, o total IBSCBSTot é obrigatório."),
    _c("1150", "Rejeição", "Valor do IBS do item (vIBS) difere do calculado",
       "vIBS = vIBSUF + vIBSMun (descontando o crédito presumido quando indDeduzCredPres=1)."),

    _c("999", "Rejeição", "Erro não catalogado",
       "Erro interno da SEFAZ. Tente novamente mais tarde e, se persistir, consulte o status do serviço."),
]

TABELA_CSTAT: dict[str, InfoCStat] = {item.codigo: item for item in _TABELA}

CSTAT_AUTORIZADO = {"100", "150"}


def consultar_cstat(codigo: str | int | None) -> InfoCStat | None:
    if codigo is None:
        return None
    return TABELA_CSTAT.get(str(codigo).strip().lstrip("0") or "0")


# ---------------------------------------------------------------------------
# Campos do XML relacionados a cada rejeição (usado pelo comparador de XMLs)
# ---------------------------------------------------------------------------
# HEURÍSTICA: indica onde costuma estar a causa, a partir da descrição da regra. Não é uma lista
# oficial do MOC. Cada item é o nome de uma tag (ou "@atributo"); o comparador marca uma diferença
# como "pode estar relacionada" quando o caminho dela passa por uma dessas tags.

CAMPOS_POR_CSTAT: dict[str, tuple[str, ...]] = {
    "204": ("nNF", "serie", "cNF", "dhEmi", "@Id", "chNFe", "cDV"),
    "539": ("nNF", "serie", "cNF", "dhEmi", "@Id", "chNFe", "cDV"),
    "207": ("emit",),
    "208": ("dest",),
    "209": ("IE",),
    "210": ("IE", "indIEDest"),
    "213": ("emit",),
    "228": ("dhEmi",),
    "233": ("IE", "indIEDest"),
    "236": ("@Id", "cDV", "chNFe"),
    "252": ("tpAmb",),
    "564": ("vProd", "indTot"),
    "610": ("total", "vNF"),
    "694": ("ICMSUFDest",),
    "778": ("NCM",),
    "806": ("CEST",),
    "1020": ("CST",),
    "1021": ("CST", "gIBSCBS"),
    "1022": ("CST", "gIBSCBS"),
    "1023": ("cClassTrib",),
    "1024": ("CST", "cClassTrib"),
    "1025": ("cClassTrib",),
    "1041": ("vBC", "pIBSUF", "vIBSUF", "gRed", "gDif"),
    "1052": ("vBC", "pIBSMun", "vIBSMun", "gRed", "gDif"),
    "1069": ("vBC", "pCBS", "vCBS", "gRed", "gDif"),
    "1076": ("vBCIBSCBS", "vBC"),
    "1080": ("vIBSUF",),
    "1084": ("vIBSMun",),
    "1085": ("vIBS",),
    "1091": ("vCBS",),
    "1115": ("IBSCBS",),
    "1118": ("IBSCBSTot", "IBSCBS"),
    "1119": ("IBSCBSTot", "IBSCBS"),
    "1150": ("vIBS", "vIBSUF", "vIBSMun"),
}


def campos_relacionados(codigo: str | int | None) -> tuple[str, ...]:
    if codigo is None:
        return ()
    return CAMPOS_POR_CSTAT.get(str(codigo).strip().lstrip("0") or "0", ())
