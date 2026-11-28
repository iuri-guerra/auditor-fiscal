"""Tabela de códigos de status (cStat) da SEFAZ para NF-e/NFC-e, com sugestão de correção.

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
    _c("999", "Rejeição", "Erro não catalogado",
       "Erro interno da SEFAZ. Tente novamente mais tarde e, se persistir, consulte o status do serviço."),
]

TABELA_CSTAT: dict[str, InfoCStat] = {item.codigo: item for item in _TABELA}

CSTAT_AUTORIZADO = {"100", "150"}


def consultar_cstat(codigo: str | int | None) -> InfoCStat | None:
    if codigo is None:
        return None
    return TABELA_CSTAT.get(str(codigo).strip().lstrip("0") or "0")
