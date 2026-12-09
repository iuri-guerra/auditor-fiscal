# Auditor Fiscal: validador de XML e JSON para NF-e, NFC-e e NFS-e

![Testes](https://github.com/iuri-guerra/auditor-fiscal/actions/workflows/testes.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-green)

Ferramenta (app web e linha de comando) que audita **lotes de XMLs fiscais**, **retornos de autorização** (SEFAZ, prefeituras e NFS-e Nacional) e **payloads JSON de APIs de emissão** e gera um relatório CSV com o diagnóstico de cada arquivo.

Nasceu da rotina de suporte técnico em mensageria fiscal. Quando um cliente integrador manda dezenas de notas com problema, abrir arquivo por arquivo pra achar uma chave divergente, um CNPJ com DV errado ou um total que não fecha leva muito tempo. O auditor faz essa triagem inicial em segundos e já aponta **onde** está o erro.

##  O que é validado

| Documento | Validações |
|---|---|
| **NF-e / NFC-e** (modelos 55 e 65) | Tags obrigatórias de `ide`, `emit` e totais · CNPJ/CPF do emitente e do destinatário com dígito verificador · **chave de acesso**: DV em módulo 11 e cruzamento com `cUF`, ano/mês de `dhEmi`, CNPJ, modelo, série, número, `tpEmis`, `cNF` e `cDV` · soma dos itens × `vProd` do total · valores com vírgula decimal · `cStat` do protocolo, com **sugestão de correção** para rejeições e denegações |
| **Reforma Tributária (IBS/CBS)** | NF-e/NFC-e: formato de CST e cClassTrib · cálculo de IBS estadual, IBS municipal e CBS por item (base x alíquota, com alíquota efetiva quando há redução, tolerância de R$ 0,01) · vIBS = vIBSUF + vIBSMun · totais do `IBSCBSTot` × soma dos itens · alerta quando o regime normal (CRT 3) emite sem o grupo IBSCBS (Simples Nacional só a partir de 01/01/2027). NFS-e Nacional: grupo IBSCBS da DPS (finNFSe, indFinal, cIndOp) e alerta quando ausente. Cada erro indica o cStat que a SEFAZ devolveria (1041, 1052, 1069, 1150, 1076 a 1091, 1118, 1119) |
| **NFS-e Padrão Nacional** | `nNFSe`, emitente, prestador e tomador, descrição do serviço, `vServ` e `vLiq` |
| **NFS-e ABRASF** (provedores municipais) | Número, código de verificação, CNPJ/CPF do prestador e do tomador, item da lista de serviço, discriminação, `ValorServicos` |
| **Retornos de autorização** | SEFAZ (`retEnviNFe`, `retConsReciNFe`, `retConsSitNFe`, `retEnvEvento`, `retInutNFe`): cStat de cada nota do lote, ignorando as autorizadas · ABRASF (`ListaMensagemRetorno`, `ListaMensagemRetornoLote` e alertas): código, mensagem, RPS e a **correção indicada pelo provedor** · NFS-e Nacional (JSON da API): erros e alertas com complemento · o retorno é encontrado **mesmo quando vem embrulhado** em SOAP, em JSON de outra API ou em base64 + gzip |
| **Comparador de XMLs** | Compara o XML que funcionava com o que rejeitou, campo a campo e item a item · ignora namespace, ordem das tags e diferenças só de formatação (`10.0` × `10.00`, mesmo instante em fusos diferentes) · classifica cada diferença como provavelmente relevante, neutra ou provavelmente irrelevante, sempre com o motivo · item ou grupo inteiro adicionado/removido vira uma linha resumida · cruzamento opcional com o retorno da rejeição, marcando o que **pode** estar relacionado · relatório em CSV, JSON ou Markdown |
| **JSON de API** | JSON bem formado (com linha e coluna do erro) · raiz como objeto · campos obrigatórios · `ambiente` (1/2) · CNPJ/CPF do emitente · itens (quantidade > 0, valores numéricos) · `valor_total` × soma dos itens |

**Destaques técnicos**

-  **Leitura de retornos**: cole o retorno que o cliente mandou e veja cada rejeição com a sugestão de correção. A sugestão vem da tabela de cStat (SEFAZ), da correção informada pelo provedor (ABRASF) ou, quando não há nenhuma das duas, de palavras-chave da mensagem.
-  **Reforma Tributária**: validações de IBS/CBS conforme a NT 2025.002-RTC v1.53 (out/2026), com **alertas** (o que é obrigatório, mas ainda não rejeita) separados dos **erros** (o que a SEFAZ rejeita).
-  **CNPJ alfanumérico**: já suporta o novo formato da Receita Federal (IN RFB nº 2.229/2024), inclusive dentro da chave de acesso.
-  **Leitura segura de XML** com [`defusedxml`](https://pypi.org/project/defusedxml/), que bloqueia ataques XXE e *billion laughs* em arquivos vindos de terceiros.
-  **Detecção automática do layout** (NF-e, NFC-e, NFS-e Nacional ou ABRASF), ignorando namespaces.
-  Relatório CSV com `;` e UTF-8 com BOM, que abre direto no Excel em português.
-  145 testes automatizados com `pytest` e CI no GitHub Actions (Python 3.10 a 3.13).

##  App web

Arraste os XMLs/JSONs (ou um `.zip` com o lote) e veja na hora cada erro com a **sugestão de correção**. O app também tem a consulta de `cStat` e o download do relatório CSV.

<!-- Depois de publicar no Streamlit Community Cloud, troque pelo seu link: -->
**Teste online:** https://auditor-fiscal-iuri.streamlit.app/ (use apenas arquivos fictícios)

Para usar com **notas reais**, rode no seu computador. Assim os arquivos nunca saem da sua máquina:

```bash
pip install -r requirements.txt
streamlit run app.py
```

##  Comparador de XMLs

O chamado clássico: "funcionava ontem, hoje rejeita". Na aba **Comparar XMLs** você envia (ou cola) o XML que funcionava, o XML com problema e, se tiver, o retorno da rejeição. A ferramenta mostra só o que mudou, em ordem de importância:

1. diferenças que **podem estar relacionadas** à rejeição (ex.: cStat 778 → o NCM do item 2 mudou);
2. **provavelmente relevantes**: campos fiscais, totais, impostos, códigos de serviço, regime, município;
3. **neutras**: textos, descrições, endereços;
4. **provavelmente irrelevantes**: número, chave, data/hora, protocolo e assinatura, que mudam a cada emissão.

A relação com a rejeição é uma **heurística** (código e mensagem do retorno), mostrada como "pode estar relacionada", nunca como certeza. Uma NF-e autorizada (`nfeProc`) pode ser comparada com a NF-e reenviada (`NFe`), e uma NFS-e autorizada com a DPS enviada: o comparador alinha os dois pelo documento em comum.

Para testar sem arquivos próprios, ative **"Usar o exemplo fictício"** na aba (os arquivos ficam em `amostras/comparador/`). Pelo código:

```python
from auditor_fiscal.comparador import comparar, para_markdown

resultado = comparar(open("antes.xml", "rb").read(), open("depois.xml", "rb").read(),
                     open("retorno.xml", "rb").read())  # o retorno é opcional
print(para_markdown(resultado))
```

O relatório contém dados dos XMLs comparados: para compartilhar num chamado ou post, anonimize antes.

##  Como usar (linha de comando)

```bash
git clone https://github.com/iuri-guerra/auditor-fiscal.git
cd auditor-fiscal
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

python -m auditor_fiscal amostras
```

### Opções

```
python -m auditor_fiscal [PASTA] [-o SAIDA.csv] [-r] [--estrito]
python -m auditor_fiscal --cstat CODIGO

  PASTA            pasta com os arquivos .xml/.json (padrão: amostras)
  -o, --saida      caminho do relatório CSV (padrão: relatorio_auditoria.csv)
  -r, --recursivo  inclui as subpastas
  --estrito        encerra com código 1 se algum arquivo tiver erro (útil em CI)
  --cstat CODIGO   explica um código de status da SEFAZ (ou "todos" para listar)
```

### Consulta rápida de cStat

Recebeu uma rejeição e quer saber o que fazer? Consulte direto pelo terminal:

```
python -m auditor_fiscal --cstat 539

cStat 539 [Rejeição]
Motivo:   Duplicidade de NF-e com diferença na chave de acesso
Sugestão: Já existe nota com mesmo número/série e chave diferente (geralmente cNF ou data mudaram no reenvio). Consulte a nota original na SEFAZ antes de emitir de novo.
```

A mesma sugestão aparece no relatório quando um XML auditado tem protocolo de rejeição. A tabela cobre os códigos mais comuns no suporte (`python -m auditor_fiscal --cstat todos` lista todos) e é um resumo do MOC: o texto oficial pode variar entre versões do manual e UFs.

### Exemplo de saída

```
[ ERRO ] api_json_malformado.json (Payload API)
           - JSON inválido na linha 5, coluna 70: Illegal trailing comma before end of array
[  OK  ] nfce_cnpj_alfanumerico_valida.xml (NFCe)
[ ERRO ] nfe_chave_divergente.xml (NFe)
           - Destinatário: CNPJ '44555666000100' com dígito verificador inválido (esperado 81)
           - Chave de acesso diverge de <nNF>: chave=000001239, XML=1240
[ ERRO ] nfe_reforma_ibscbs_com_erros.xml (NFe)
           - IBS/CBS item 1: <vCBS> = 9.00, mas base x alíquota dá 0.90 (SEFAZ rejeita com cStat 1069)
           - IBS/CBS item 2: <cClassTrib> deve ter 6 dígitos (veio '1')
           - IBS/CBS item 2: <vIBS> = 0.50, mas vIBSUF + vIBSMun = 0.05 (SEFAZ rejeita com cStat 1150)
           - Totais: <vIBS> = 0.15, mas a soma dos itens é 0.60 (SEFAZ rejeita com cStat 1085)
           - Totais: <vCBS> = 1.35, mas a soma dos itens é 9.45 (SEFAZ rejeita com cStat 1091)
[ALERTA] nfe_reforma_sem_ibscbs.xml (NFe)
           ! Reforma Tributária: item(ns) 1, 2 sem grupo IBSCBS. Para o regime normal (CRT 3) o preenchimento é obrigatório desde 03/08/2026; a SEFAZ ainda autoriza porque a rejeição 1115 está adiada
[ ERRO ] nfe_rejeitada_duplicidade.xml (NFe)
           - Nota não autorizada pela SEFAZ: cStat 204 - Rejeição: Duplicidade de NF-e >> Sugestão: Já existe nota com essa chave. Consulte a chave na SEFAZ: se estiver autorizada, recupere o protocolo em vez de reenviar.

Resumo: 15 arquivo(s) | 5 OK | 1 com alerta | 9 com erro
Relatório salvo em: relatorio_auditoria.csv
```

##  Estrutura

```
auditor-fiscal/
├── app.py               # app web (Streamlit)
├── auditor_fiscal/
│   ├── cli.py           # linha de comando (argparse)
│   ├── documentos.py    # CNPJ (numérico e alfanumérico), CPF e chave de acesso
│   ├── comparador.py    # comparador de dois XMLs com classificação das diferenças
│   ├── campos.py        # dicionário de campos: caminho de cada dado por layout e nome amigável
│   ├── entrada.py       # carrega documento/retorno de bytes ou texto, com limites de tamanho
│   ├── retornos.py      # leitura de retornos da SEFAZ, ABRASF e NFS-e Nacional
│   ├── reforma.py       # validações de IBS/CBS da Reforma Tributária
│   ├── cstat.py         # tabela de cStat da SEFAZ com sugestões de correção
│   ├── sugestoes.py     # sugestão de correção para cada tipo de erro
│   ├── xml_fiscal.py    # NF-e, NFC-e, NFS-e Nacional e ABRASF
│   ├── json_api.py      # payloads JSON de APIs de emissão
│   ├── relatorio.py     # varredura da pasta e geração do CSV
│   └── modelos.py       # estrutura do resultado
├── amostras/            # 20 arquivos FICTÍCIOS + par de exemplo do comparador em amostras/comparador/ (válidos e com erros propositais)
├── tests/               # testes com pytest
└── .github/workflows/   # CI
```

##  Testes

```bash
pip install -r requirements-dev.txt
pytest -v
```

##  Sobre os dados

Todos os arquivos em `amostras/` são **fictícios**, incluindo os códigos de erro dos retornos de prefeitura e da NFS-e Nacional (cada provedor tem os seus), e foram gerados só para demonstração. CNPJs, CPFs e chaves foram calculados para ter dígitos verificadores coerentes, mas não correspondem a empresas, pessoas ou notas reais.
**Nunca versione XMLs reais de clientes**, porque eles contêm dados protegidos por sigilo fiscal e pela LGPD.

As regras da Reforma Tributária mudam a cada nova versão das notas técnicas. Este projeto segue a **NT 2025.002-RTC v1.53 (outubro/2026)** e a situação de obrigatoriedade de novembro/2026: as datas ficam centralizadas em `auditor_fiscal/reforma.py`, para facilitar a atualização.

Esta ferramenta faz uma **triagem**. Ela não substitui a validação contra os schemas XSD oficiais nem o retorno da SEFAZ ou da prefeitura.

##  Próximos passos

- [ ] Validação contra os schemas XSD oficiais
- [ ] Regras configuráveis por provedor municipal (arquivo YAML)
- [x] App web com upload de arquivos e sugestões de correção
- [x] Validações de IBS/CBS da Reforma Tributária (NF-e, NFC-e e NFS-e Nacional)
- [x] Leitura de retornos da SEFAZ, ABRASF e NFS-e Nacional, inclusive embutidos em SOAP/JSON
- [x] Comparador de XMLs com classificação das diferenças e cruzamento com o retorno
- [ ] Agrupar um lote de retornos por código de erro (causa raiz)
- [ ] Validar CST × cClassTrib contra a tabela oficial (Informe Técnico 2025.002)
- [ ] Gráfico com os erros mais frequentes do lote
- [x] Consulta da tabela de `cStat` com a sugestão de correção para cada rejeição
- [ ] Tabela de códigos de erro das NFS-e (Padrão Nacional e principais provedores)

##  Autor

**Iuri Guerra** · Desenvolvedor Python & C# | Integração de APIs, Mensageria Fiscal (NFe/NFSe) & Troubleshooting
[LinkedIn](https://www.linkedin.com/in/iuri-guerra-a8aaa1231)

Licença [MIT](LICENSE).
