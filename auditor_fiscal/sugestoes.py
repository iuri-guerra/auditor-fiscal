"""Sugestões de correção para cada tipo de erro encontrado pelo auditor.

A ordem importa: a primeira regra cujo trecho aparecer na mensagem de erro é usada,
então regras mais específicas vêm antes das mais genéricas.
"""

import unicodedata

SEPARADOR_CSTAT = " >> Sugestão: "

_REGRAS: list[tuple[str, str]] = [
    # --- Reforma Tributária (IBS/CBS) ----------------------------------------
    ("sem grupo IBSCBS",
     "Atualize o emissor para a NT 2025.002-RTC e informe CST, cClassTrib, base, alíquotas e valores de IBS e CBS "
     "por item. Quando a rejeição 1115 entrar em produção, a nota passará a ser rejeitada."),
    ("DPS sem grupo IBSCBS",
     "Confirme se o prestador está no escopo da obrigatoriedade e atualize o emissor para o leiaute RTC "
     "da NFS-e Nacional (grupo IBSCBS da DPS)."),
    ("base x alíquota dá",
     "Recalcule: vBC x alíquota / 100 (use a alíquota efetiva de gRed quando houver redução), descontando "
     "diferimento e devolução. Arredonde para 2 casas em cada item."),
    ("vIBSUF + vIBSMun",
     "vIBS do item é a soma do IBS estadual com o municipal (menos o crédito presumido, se indDeduzCredPres=1)."),
    ("mas a soma dos itens é",
     "Os totais de IBSCBSTot devem ser a soma exata dos valores dos itens. Gere os totais a partir dos itens "
     "já arredondados, não recalculando sobre o total da nota."),
    ("IBSCBSTot> ausente",
     "Inclua o grupo total/IBSCBSTot sempre que algum item tiver IBS/CBS."),
    ("IBSCBSTot> informado sem",
     "Remova o grupo IBSCBSTot ou informe o IBS/CBS nos itens."),
    ("<CST> deve ter 3 dígitos",
     "Use o CST da tabela de CST-IBS/CBS (3 dígitos, ex.: 000 para tributação integral)."),
    ("<cClassTrib> deve ter 6 dígitos",
     "Use o código da tabela de Classificação Tributária (cClassTrib), com 6 dígitos e compatível com o CST."),
    ("IBS/CBS da DPS",
     "Confira o preenchimento do grupo IBSCBS da DPS conforme o Anexo VI (leiaute RTC) da NFS-e Nacional."),
    ("IBS/CBS item",
     "Confira o grupo IBSCBS do item conforme a NT 2025.002-RTC (grupo UB)."),

    # --- Estrutura do arquivo ----------------------------------------------
    ("XML malformado",
     "Abra o arquivo num validador de XML e procure tags não fechadas, caracteres especiais (&, <) "
     "sem escape ou arquivo cortado durante o download/transmissão."),
    ("bloqueado por segurança",
     "O arquivo tem DTD ou entidades externas, o que não faz parte dos layouts fiscais. Confira a origem do arquivo."),
    ("Layout não reconhecido",
     "Confirme se é um XML de NF-e, NFC-e ou NFS-e (Nacional/ABRASF). Pode ser um retorno de API, "
     "um evento (cancelamento, CC-e) ou um layout próprio de algum provedor municipal."),
    ("não está em UTF-8",
     "Salve o arquivo com encoding UTF-8 (no VS Code: clique no encoding no canto inferior direito)."),

    # --- Chave de acesso -----------------------------------------------------
    ("Chave do protocolo",
     "O protocolo pertence a outra nota. Baixe novamente o XML autorizado (nfeProc) na SEFAZ."),
    ("Chave de acesso com dígito verificador inválido",
     "Recalcule o DV em módulo 11. Se a chave foi digitada à mão, confira número por número. "
     "Na SEFAZ isso gera a rejeição 236."),
    ("Chave de acesso diverge",
     "A chave foi montada com dados diferentes dos da nota, o que costuma acontecer quando a nota é editada "
     "depois de gerar a chave. Gere a chave de novo a partir das tags finais e assine o XML novamente."),
    ("Ano/mês da chave",
     "A data de emissão (dhEmi) mudou depois de a chave ser gerada. Gere a chave de novo e reassine o XML."),
    ("da chave (",
     "O CNPJ/CPF dentro da chave não é o do emitente. Gere a chave de novo a partir do <emit> e reassine o XML."),
    ("Chave de acesso com",
     "A chave deve ter 44 caracteres: UF, AAMM, CNPJ, modelo, série, número, tpEmis, cNF e DV. "
     "Confira se não foi cortada ou se veio com o prefixo 'NFe'."),
    ("Atributo Id",
     "O atributo Id de <infNFe> deve ser 'NFe' seguido dos 44 caracteres da chave de acesso."),

    # --- CNPJ / CPF -----------------------------------------------------------
    ("dígito verificador inválido",
     "Provável erro de digitação no cadastro. Confirme o documento na consulta da Receita Federal "
     "e corrija o cadastro na origem, não só nesta nota."),
    ("com formato inválido",
     "Envie só números (ou letras e números, no CNPJ alfanumérico), sem espaços. Confira se zeros à esquerda "
     "não se perderam, o que é comum quando o dado passa pelo Excel."),
    ("iguais",
     "Documento genérico (ex.: 00000000000000), geralmente usado em teste. Informe o documento real."),
    ("CNPJ/CPF ausente",
     "Informe o CNPJ ou o CPF desse participante."),

    # --- Valores --------------------------------------------------------------
    ("não é um número válido",
     "Use ponto como separador decimal e nenhum separador de milhar (ex.: 1234.56). Erro comum quando o "
     "valor vem formatado do Excel ou de um campo de texto."),
    ("Soma dos itens",
     "O total de produtos deve ser a soma exata dos itens com indTot=1. Confira o arredondamento de cada "
     "item (2 casas). Na SEFAZ isso gera a rejeição 564."),
    ("com valor inválido",
     "Valores não podem ser negativos, e o valor do serviço precisa ser maior que zero."),

    # --- Estrutura da NF-e / NFS-e -------------------------------------------
    ("Nota sem itens", "A nota precisa ter pelo menos um item (<det>)."),
    ("sem grupo <dest>", "NF-e modelo 55 exige o grupo do destinatário (<dest>)."),
    ("Grupo", "Estrutura incompleta. Confira se o arquivo é a nota completa e não apenas um retorno ou resumo."),
    ("Tag obrigatória ausente",
     "Confira se o sistema emissor está preenchendo essa tag. Em integrações via API, veja se o campo "
     "correspondente foi enviado no payload."),

    # --- JSON de API ----------------------------------------------------------
    ("JSON inválido",
     "Valide o JSON (no Postman ou num validador online). Causas comuns: vírgula sobrando depois do último "
     "item, aspas simples no lugar de aspas duplas, comentários."),
    ("raiz do JSON",
     "A API espera um único objeto {...}. Para lote, envie uma requisição por nota ou use o endpoint de lote."),
    ("Campo obrigatório ausente", "Inclua o campo no payload conforme a documentação da API."),
    ("'ambiente' inválido", "Use 1 para produção ou 2 para homologação."),
    ("deve ser maior que zero",
     "A quantidade precisa ser positiva. Item zerado normalmente é uma linha que deveria ter sido removida."),
    ("não pode ser negativo", "Descontos vão em campo próprio, não como valor unitário negativo."),
    ("deve ser numérico", "Envie números como número JSON (10.5), não como texto ou true/false."),
    ("diferente da soma dos itens",
     "Recalcule valor_total como a soma de quantidade × valor_unitario, arredondando para 2 casas."),
    ("deve ser um objeto", "Confira a estrutura do payload na documentação da API."),
    ("deve ser uma lista", "'itens' deve ser uma lista: [ {...}, {...} ]."),
    ("ausente ou vazio", "Preencha o campo indicado em todos os itens."),
]


def separar_sugestao(erro: str) -> tuple[str, str | None]:
    """Devolve (problema, sugestão) para uma mensagem de erro do auditor."""
    if SEPARADOR_CSTAT in erro:
        problema, sugestao = erro.split(SEPARADOR_CSTAT, 1)
        return problema, sugestao
    for trecho, sugestao in _REGRAS:
        if trecho in erro:
            return erro, sugestao
    return erro, None


# ---------------------------------------------------------------------------
# Sugestões para mensagens livres de retornos (prefeituras ABRASF, NFS-e Nacional, APIs)
# ---------------------------------------------------------------------------
# Cada provedor escreve a mensagem do seu jeito, então a busca é por palavras-chave,
# sem acento e em minúsculas. Cada regra: (todas as palavras de um grupo precisam aparecer, sugestão).

_REGRAS_TEXTO: list[tuple[tuple[str, ...], str]] = [
    (("processamento",),
     "O lote ainda está em processamento. Consulte o protocolo depois de alguns segundos, sem reenviar."),
    (("aguarde",),
     "O lote ainda está em processamento. Consulte o protocolo depois de alguns segundos, sem reenviar."),
    (("rps", "ja informad"),
     "Esse RPS já foi convertido em nota. Consulte a nota existente antes de reenviar, ou use o próximo número."),
    (("rps", "ja foi"),
     "Esse RPS já foi convertido em nota. Consulte a nota existente antes de reenviar, ou use o próximo número."),
    (("rps", "ja exist"),
     "Esse RPS já foi convertido em nota. Consulte a nota existente antes de reenviar, ou use o próximo número."),
    (("rps", "ja convertid"),
     "Esse RPS já foi convertido em nota. Consulte a nota existente antes de reenviar, ou use o próximo número."),
    (("rps", "ja utilizad"),
     "Esse RPS já foi convertido em nota. Consulte a nota existente antes de reenviar, ou use o próximo número."),
    (("rps", "duplic"),
     "Esse RPS já foi convertido em nota. Consulte a nota existente antes de reenviar, ou use o próximo número."),
    (("dps", "ja informad"),
     "Essa DPS já gerou uma NFS-e. Consulte a nota pela chave/ID da DPS antes de reenviar."),
    (("dps", "ja foi"),
     "Essa DPS já gerou uma NFS-e. Consulte a nota pela chave/ID da DPS antes de reenviar."),
    (("dps", "ja exist"),
     "Essa DPS já gerou uma NFS-e. Consulte a nota pela chave/ID da DPS antes de reenviar."),
    (("dps", "ja utilizad"),
     "Essa DPS já gerou uma NFS-e. Consulte a nota pela chave/ID da DPS antes de reenviar."),
    (("dps", "duplic"),
     "Essa DPS já gerou uma NFS-e. Consulte a nota pela chave/ID da DPS antes de reenviar."),
    (("certificado",),
     "Verifique validade e cadeia do certificado, e se ele é do CNPJ do prestador ou de um procurador "
     "autorizado no município."),
    (("assinatura",),
     "O XML foi alterado depois de assinado, ou o algoritmo/canonicalização difere do exigido pelo provedor. "
     "Assine novamente o XML final, sem reformatar."),
    (("schema",),
     "Valide o XML contra o XSD da versão usada pelo provedor. Procure tags fora de ordem, vazias ou "
     "com tamanho/formato errado."),
    (("xsd",),
     "Valide o XML contra o XSD da versão usada pelo provedor. Procure tags fora de ordem, vazias ou "
     "com tamanho/formato errado."),
    (("estrutura",),
     "Valide o XML contra o XSD da versão usada pelo provedor. Procure tags fora de ordem, vazias ou "
     "com tamanho/formato errado."),
    (("inscricao municipal",),
     "Confira a inscrição municipal do prestador (muitas prefeituras exigem só números) e se ela pertence "
     "ao CNPJ informado no cadastro da prefeitura."),
    (("item da lista",),
     "Confira o código de serviço (item da LC 116 / código de tributação) aceito pelo município para a "
     "atividade cadastrada do prestador."),
    (("codigo de servico",),
     "Confira o código de serviço (item da LC 116 / código de tributação) aceito pelo município para a "
     "atividade cadastrada do prestador."),
    (("codigo de tributacao",),
     "Confira o código de tributação (nacional ou municipal) aceito pelo município para a atividade do prestador."),
    (("aliquota",),
     "Confira a alíquota de ISS do serviço no município e o regime do prestador (no Simples Nacional, a "
     "alíquota segue o anexo e a faixa de faturamento)."),
    (("municipio",),
     "Confira o código IBGE do município (7 dígitos) de prestação, incidência e do tomador."),
    (("ibge",),
     "Confira o código IBGE do município (7 dígitos) de prestação, incidência e do tomador."),
    (("competencia",),
     "Confira a data de competência e a de emissão: não podem ser futuras nem anteriores ao prazo aceito."),
    (("data",),
     "Confira datas de emissão e competência: formato, fuso horário e se não estão no futuro ou fora do prazo."),
    (("cnpj",),
     "Confira o CNPJ (dígito verificador, sem máscara, zeros à esquerda) e se ele está ativo no cadastro."),
    (("cpf",),
     "Confira o CPF (dígito verificador, sem máscara, zeros à esquerda)."),
    (("tomador",),
     "Confira os dados do tomador: documento, endereço completo e código do município."),
    (("base de calculo",),
     "Confira a base de cálculo: valor dos serviços menos deduções e descontos incondicionados, e o ISS = "
     "base x alíquota."),
    (("valor",),
     "Confira os valores: ponto como separador decimal, 2 casas, e se os totais fecham com a soma das parcelas."),
]


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return sem_acento.lower()


def normalizar_texto(texto: str) -> str:
    """Texto sem acentos e em minúsculas, para buscas por palavra-chave."""
    return _normalizar(texto)


def sugestao_por_texto(mensagem: str) -> str | None:
    """Sugere uma correção a partir do texto livre de uma mensagem de retorno."""
    texto = _normalizar(mensagem)
    for palavras, sugestao in _REGRAS_TEXTO:
        if all(p in texto for p in palavras):
            return sugestao
    return None
