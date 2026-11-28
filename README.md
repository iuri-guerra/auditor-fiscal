# Auditor Fiscal: validador de XML e JSON para NF-e, NFC-e e NFS-e

![Testes](https://github.com/iuri-guerra/auditor-fiscal/actions/workflows/testes.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-green)

Ferramenta de linha de comando que audita **lotes de XMLs fiscais** e **payloads JSON de APIs de emissão** e gera um relatório CSV com o diagnóstico de cada arquivo.

Nasceu da rotina de suporte técnico em mensageria fiscal. Quando um cliente integrador manda dezenas de notas com problema, abrir arquivo por arquivo pra achar uma chave divergente, um CNPJ com DV errado ou um total que não fecha leva muito tempo. O auditor faz essa triagem inicial em segundos e já aponta **onde** está o erro.

##  O que é validado

| Documento | Validações |
|---|---|
| **NF-e / NFC-e** (modelos 55 e 65) | Tags obrigatórias de `ide`, `emit` e totais · CNPJ/CPF do emitente e do destinatário com dígito verificador · **chave de acesso**: DV em módulo 11 e cruzamento com `cUF`, ano/mês de `dhEmi`, CNPJ, modelo, série, número, `tpEmis`, `cNF` e `cDV` · soma dos itens × `vProd` do total · valores com vírgula decimal · `cStat` do protocolo, com **sugestão de correção** para rejeições e denegações |
| **NFS-e Padrão Nacional** | `nNFSe`, emitente, prestador e tomador, descrição do serviço, `vServ` e `vLiq` |
| **NFS-e ABRASF** (provedores municipais) | Número, código de verificação, CNPJ/CPF do prestador e do tomador, item da lista de serviço, discriminação, `ValorServicos` |
| **JSON de API** | JSON bem formado (com linha e coluna do erro) · raiz como objeto · campos obrigatórios · `ambiente` (1/2) · CNPJ/CPF do emitente · itens (quantidade > 0, valores numéricos) · `valor_total` × soma dos itens |

**Destaques técnicos**

-  **CNPJ alfanumérico**: já suporta o novo formato da Receita Federal (IN RFB nº 2.229/2024), inclusive dentro da chave de acesso.
-  **Leitura segura de XML** com [`defusedxml`](https://pypi.org/project/defusedxml/), que bloqueia ataques XXE e *billion laughs* em arquivos vindos de terceiros.
-  **Detecção automática do layout** (NF-e, NFC-e, NFS-e Nacional ou ABRASF), ignorando namespaces.
-  Relatório CSV com `;` e UTF-8 com BOM, que abre direto no Excel em português.
-  47 testes automatizados com `pytest` e CI no GitHub Actions (Python 3.10 a 3.13).

##  Como usar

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
[ OK ] nfce_cnpj_alfanumerico_valida.xml (NFCe)
[ERRO] nfe_chave_divergente.xml (NFe)
         - Destinatário: CNPJ '44555666000100' com dígito verificador inválido (esperado 81)
         - Chave de acesso diverge de <nNF>: chave=000001239, XML=1240
[ERRO] nfe_rejeitada_duplicidade.xml (NFe)
         - Nota não autorizada pela SEFAZ: cStat 204 - Rejeição: Duplicidade de NF-e >> Sugestão: Já existe nota com essa chave. Consulte a chave na SEFAZ: se estiver autorizada, recupere o protocolo em vez de reenviar.
[ERRO] nfe_totais_divergentes.xml (NFe)
         - <vNF> não é um número válido: '150,00' (use ponto como separador decimal, ex.: 150.00)
         - Soma dos itens (150.00) diferente de <vProd> do total (140.00)
[ OK ] nfse_abrasf_valida.xml (NFSe ABRASF)
[ERRO] nfse_nacional_com_erros.xml (NFSe Nacional)
         - Tag obrigatória ausente ou vazia: <nNFSe>
         - Tomador: CPF '12345678900' com dígito verificador inválido (esperado 09)
         - <vServ> com valor inválido: 0.00
[ERRO] api_json_malformado.json (Payload API)
         - JSON inválido na linha 5, coluna 70: Illegal trailing comma before end of array

Resumo: 12 arquivo(s) | 4 OK | 8 com erro
Relatório salvo em: relatorio_auditoria.csv
```

##  Estrutura

```
auditor-fiscal/
├── auditor_fiscal/
│   ├── cli.py           # linha de comando (argparse)
│   ├── documentos.py    # CNPJ (numérico e alfanumérico), CPF e chave de acesso
│   ├── cstat.py         # tabela de cStat da SEFAZ com sugestões de correção
│   ├── xml_fiscal.py    # NF-e, NFC-e, NFS-e Nacional e ABRASF
│   ├── json_api.py      # payloads JSON de APIs de emissão
│   ├── relatorio.py     # varredura da pasta e geração do CSV
│   └── modelos.py       # estrutura do resultado
├── amostras/            # 12 arquivos FICTÍCIOS (válidos e com erros propositais)
├── tests/               # testes com pytest
└── .github/workflows/   # CI
```

##  Testes

```bash
pip install -r requirements-dev.txt
pytest -v
```

##  Sobre os dados

Todos os arquivos em `amostras/` são **fictícios** e foram gerados só para demonstração. CNPJs, CPFs e chaves foram calculados para ter dígitos verificadores coerentes, mas não correspondem a empresas, pessoas ou notas reais.
**Nunca versione XMLs reais de clientes**, porque eles contêm dados protegidos por sigilo fiscal e pela LGPD.

Esta ferramenta faz uma **triagem**. Ela não substitui a validação contra os schemas XSD oficiais nem o retorno da SEFAZ ou da prefeitura.

##  Próximos passos

- [ ] Validação contra os schemas XSD oficiais
- [ ] Regras configuráveis por provedor municipal (arquivo YAML)
- [ ] Relatório em HTML/Excel com gráfico de erros mais frequentes
- [x] Consulta da tabela de `cStat` com a sugestão de correção para cada rejeição
- [ ] Tabela de códigos de erro das NFS-e (Padrão Nacional e principais provedores)

##  Autor

**Iuri Guerra** · Desenvolvedor Python & C# | Integração de APIs, Mensageria Fiscal (NFe/NFSe) & Troubleshooting
[LinkedIn](https://www.linkedin.com/in/iuri-guerra-a8aaa1231)

Licença [MIT](LICENSE).
