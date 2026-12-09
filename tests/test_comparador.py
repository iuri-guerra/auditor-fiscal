"""Testes do comparador de XMLs. Todos os documentos são fictícios, derivados das amostras do projeto."""

import base64
import csv
import gzip
import io
import json
from pathlib import Path

import pytest

from auditor_fiscal.comparador import (
    IRRELEVANTE,
    NEUTRA,
    RELEVANTE,
    comparar,
    para_csv,
    para_json,
    para_markdown,
)
from auditor_fiscal.entrada import ErroEntrada, LIMITE_ARQUIVO, carregar_documento

AMOSTRAS = Path(__file__).resolve().parent.parent / "amostras"
NFE = (AMOSTRAS / "nfe_valida.xml").read_text(encoding="utf-8")
NFE_REFORMA = (AMOSTRAS / "nfe_reforma_ibscbs_valida.xml").read_text(encoding="utf-8")
NFSE_NACIONAL = (AMOSTRAS / "nfse_nacional_com_erros.xml").read_text(encoding="utf-8")
NFSE_ABRASF = (AMOSTRAS / "nfse_abrasf_valida.xml").read_text(encoding="utf-8")
EXEMPLO = AMOSTRAS / "comparador"


def _trocar(texto: str, *pares: tuple[str, str]) -> str:
    for antes, depois in pares:
        assert antes in texto, f"trecho não encontrado: {antes}"
        texto = texto.replace(antes, depois, 1)
    return texto


def _por_caminho(resultado, final: str):
    achadas = [d for d in resultado.diferencas if d.caminho.endswith(final)]
    assert achadas, f"nenhuma diferença terminando em {final}: {[d.caminho for d in resultado.diferencas]}"
    return achadas[0]


# --- Casos da especificação ---------------------------------------------------------

def test_identicos_sem_diferencas():
    r = comparar(NFE, NFE)
    assert r.diferencas == []
    assert r.resumo().startswith("Nenhuma diferença encontrada")


def test_total_alterado_relevante():
    depois = _trocar(NFE, ("<vNF>150.00</vNF>", "<vNF>155.00</vNF>"))
    d = _por_caminho(comparar(NFE, depois), "total/ICMSTot/vNF")
    assert d.classificacao == RELEVANTE
    assert (d.antes, d.depois) == ("150.00", "155.00")
    assert d.campo == "Valor total da nota"
    assert d.motivo


def test_numero_chave_data_irrelevantes():
    depois = _trocar(NFE, ("<nNF>1234</nNF>", "<nNF>1300</nNF>"),
                     ("<dhEmi>2026-11-20T10:30:00-03:00</dhEmi>", "<dhEmi>2026-11-21T08:00:00-03:00</dhEmi>"),
                     ("<cNF>12345678</cNF>", "<cNF>11111111</cNF>"))
    depois = depois.replace('Id="NFe3126', 'Id="NFe3127', 1)
    r = comparar(NFE, depois)
    assert r.diferencas
    assert {d.classificacao for d in r.diferencas} == {IRRELEVANTE}
    assert all("muda a cada emissão" in d.motivo for d in r.diferencas)


def test_item_adicionado_resumido_e_relevante():
    novo_item = NFE[NFE.index('      <det nItem="2">'):NFE.index("      <total>")]
    novo_item = novo_item.replace('nItem="2"', 'nItem="3"').replace("PRODUTO FICTICIO 2", "PRODUTO FICTICIO 3")
    depois = NFE.replace("      <total>", novo_item + "      <total>", 1)
    r = comparar(NFE, depois)
    itens = [d for d in r.diferencas if d.tipo == "grupo_adicionado"]
    assert len(itens) == 1, "o item novo deve virar uma linha só, não uma por subcampo"
    item = itens[0]
    assert item.caminho.endswith("det[3]")
    assert item.classificacao == RELEVANTE
    assert item.antes == "(ausente)" and "PRODUTO FICTICIO 3" in item.depois
    assert any(c.endswith("prod/NCM") for c, _ in item.detalhes)
    assert not any("det[3]/" in d.caminho for d in r.diferencas)


def test_ordem_de_tags_nao_e_diferenca():
    depois = _trocar(NFE, (
        "<CNPJ>11222333000181</CNPJ>\n        <xNome>EMPRESA FICTICIA DE TESTES LTDA</xNome>",
        "<xNome>EMPRESA FICTICIA DE TESTES LTDA</xNome>\n        <CNPJ>11222333000181</CNPJ>",
    ))
    assert depois != NFE
    assert comparar(NFE, depois).diferencas == []


def test_namespace_diferente_nao_quebra():
    depois = NFE.replace('xmlns="http://www.portalfiscal.inf.br/nfe"',
                         'xmlns="http://exemplo.ficticio/outro-namespace"')
    sem_namespace = NFE.replace(' xmlns="http://www.portalfiscal.inf.br/nfe"', "")
    assert comparar(NFE, depois).diferencas == []
    assert comparar(NFE, sem_namespace).diferencas == []


def test_numero_formatacao_ignorada():
    depois = _trocar(NFE, ("<vNF>150.00</vNF>", "<vNF>150.0</vNF>"),
                     ("<vProd>150.00</vProd>", "<vProd> 150.000 </vProd>"))
    r = comparar(NFE, depois)
    assert r.diferencas == []
    assert r.formatacao_ignorada == 2
    assert "formatação ignoradas: 2" in r.resumo()


def test_tipos_diferentes_erro():
    with pytest.raises(ErroEntrada) as erro:
        comparar(NFE, NFSE_ABRASF)
    assert "NF-e" in str(erro.value) and "NFS-e ABRASF" in str(erro.value)


def test_campo_removido_e_adicionado():
    depois = _trocar(NFE, ("        <xNome>CLIENTE FICTICIO LTDA</xNome>\n",
                           "        <email>contato@exemplo.ficticio</email>\n"))
    r = comparar(NFE, depois)
    removido = _por_caminho(r, "dest/xNome")
    adicionado = _por_caminho(r, "dest/email")
    assert removido.tipo == "removido" and removido.depois == "(ausente)"
    assert adicionado.tipo == "adicionado" and adicionado.antes == "(ausente)"


def test_cruzamento_retorno_destaca_relacionada():
    r = comparar((EXEMPLO / "nfe_antes_autorizada.xml").read_bytes(),
                 (EXEMPLO / "nfe_depois_rejeitada.xml").read_bytes(),
                 (EXEMPLO / "retorno_rejeicao_ncm.xml").read_bytes())
    primeira = r.diferencas[0]
    assert primeira.relacionada_rejeicao
    assert primeira.caminho.endswith("det[2]/prod/NCM")
    assert "778" in primeira.motivo_relacao and "Pode estar" in primeira.motivo_relacao
    assert sum(d.relacionada_rejeicao for d in r.diferencas) == 1


def test_relatorio_csv_json_estrutura():
    r = comparar((EXEMPLO / "nfe_antes_autorizada.xml").read_bytes(),
                 (EXEMPLO / "nfe_depois_rejeitada.xml").read_bytes(),
                 (EXEMPLO / "retorno_rejeicao_ncm.xml").read_bytes())

    linhas = list(csv.DictReader(io.StringIO(para_csv(r).decode("utf-8-sig")), delimiter=";"))
    assert list(linhas[0].keys()) == ["campo", "caminho", "antes", "depois", "classificacao", "motivo",
                                      "relacionada_rejeicao"]
    assert len(linhas) == len(r.diferencas)
    assert linhas[0]["relacionada_rejeicao"].startswith("Pode estar")

    dados = json.loads(para_json(r))
    assert dados["tipo_documento"] == "NF-e"
    assert dados["contagens"]["total"] == len(r.diferencas)
    assert dados["contagens"]["relacionadas_rejeicao"] == 1
    assert {"campo", "caminho", "antes", "depois", "classificacao", "motivo", "relacionada_rejeicao",
            "tipo", "detalhes"} <= set(dados["diferencas"][0])

    markdown = para_markdown(r)
    assert "| Campo | Caminho |" in markdown and "heurística" in markdown


def test_xml_malformado_em_um_lado():
    quebrado = NFE.replace("</ide>", "", 1)
    with pytest.raises(ErroEntrada) as erro:
        comparar(NFE, quebrado)
    mensagem = str(erro.value)
    assert "depois" in mensagem and "malformado" in mensagem and "linha" in mensagem
    assert "11222333000181" not in mensagem  # erro nunca mostra conteúdo do arquivo


# --- Bordas e layouts ---------------------------------------------------------------

def test_autorizada_com_protocolo_x_rejeitada_sem_protocolo():
    """nfeProc (com protNFe) x NFe puro: compara os dois <NFe> e ignora o protocolo."""
    so_nfe = NFE[NFE.index("<NFe>"):NFE.index("</NFe>") + len("</NFe>")]
    so_nfe = so_nfe.replace("<NFe>", '<NFe xmlns="http://www.portalfiscal.inf.br/nfe">', 1)
    r = comparar(NFE, so_nfe)
    assert r.elemento_base == "NFe"
    assert r.diferencas == []


def test_assinatura_resumida_e_irrelevante():
    assinatura = "<Signature><SignedInfo><DigestValue>{}</DigestValue></SignedInfo></Signature>"
    antes = NFE.replace("  </NFe>", "    " + assinatura.format("AAAA") + "\n  </NFe>", 1)
    depois = NFE.replace("  </NFe>", "    " + assinatura.format("BBBB") + "\n  </NFe>", 1)
    r = comparar(antes, depois)
    assert len(r.diferencas) == 1
    assert r.diferencas[0].classificacao == IRRELEVANTE
    assert "AAAA" not in r.diferencas[0].antes and "BBBB" not in r.diferencas[0].depois


def test_grupo_fiscal_removido_relevante():
    inicio = NFE_REFORMA.index("        <imposto>")
    fim = NFE_REFORMA.index("        </imposto>\n") + len("        </imposto>\n")
    depois = NFE_REFORMA[:inicio] + NFE_REFORMA[fim:]
    r = comparar(NFE_REFORMA, depois)
    grupos = [d for d in r.diferencas if d.tipo == "grupo_removido"]
    assert len(grupos) == 1
    assert grupos[0].caminho.endswith("det[1]/imposto")
    assert grupos[0].classificacao == RELEVANTE


def test_vazio_x_ausente_neutro():
    depois = _trocar(NFE, ("        <xNome>CLIENTE FICTICIO LTDA</xNome>\n",
                           "        <xNome>CLIENTE FICTICIO LTDA</xNome>\n        <email></email>\n"))
    d = _por_caminho(comparar(NFE, depois), "dest/email")
    assert d.tipo == "vazio_ausente" and d.classificacao == NEUTRA
    assert (d.antes, d.depois) == ("(ausente)", "(vazio)")


def test_data_mesmo_instante_e_formatacao():
    depois = _trocar(NFE, ("<dhEmi>2026-11-20T10:30:00-03:00</dhEmi>", "<dhEmi>2026-11-20T13:30:00Z</dhEmi>"))
    r = comparar(NFE, depois)
    assert r.diferencas == [] and r.formatacao_ignorada == 1


def test_muitos_itens_viram_uma_linha_por_item():
    item = NFE[NFE.index('      <det nItem="2">'):NFE.index("      <total>")]
    novos = "".join(item.replace('nItem="2"', f'nItem="{n}"') for n in range(3, 13))
    r = comparar(NFE, NFE.replace("      <total>", novos + "      <total>", 1))
    assert len([d for d in r.diferencas if d.tipo == "grupo_adicionado"]) == 10
    assert len(r.diferencas) == 10


def test_cruzamento_respeita_numero_do_item():
    depois = NFE.replace("<NCM>84713012</NCM>", "<NCM>84719999</NCM>")  # muda o NCM dos dois itens
    retorno = ("<retEnviNFe><cStat>104</cStat><protNFe><infProt><cStat>778</cStat>"
               "<xMotivo>Rejeição: Informado NCM inexistente [nItem:2]</xMotivo></infProt></protNFe></retEnviNFe>")
    r = comparar(NFE, depois, retorno)
    relacionadas = [d.caminho for d in r.diferencas if d.relacionada_rejeicao]
    assert len(relacionadas) == 1 and relacionadas[0].endswith("det[2]/prod/NCM")


def test_nfse_nacional_valor_relevante_e_dps_x_nfse():
    depois = _trocar(NFSE_NACIONAL, ("<vServ>0.00</vServ>", "<vServ>350.00</vServ>"))
    d = _por_caminho(comparar(NFSE_NACIONAL, depois), "vServPrest/vServ")
    assert d.classificacao == RELEVANTE and d.campo == "Valor do serviço"

    # NFS-e autorizada (NFSe com DPS dentro) x DPS enviada: compara as duas DPS
    dps = NFSE_NACIONAL[NFSE_NACIONAL.index("<DPS"):NFSE_NACIONAL.index("</DPS>") + len("</DPS>")]
    r = comparar(NFSE_NACIONAL, dps)
    assert r.elemento_base == "DPS" and r.diferencas == []


def test_nfse_abrasf_e_cruzamento_pelo_texto_do_retorno():
    depois = _trocar(NFSE_ABRASF, ("<ItemListaServico>01.07</ItemListaServico>",
                                   "<ItemListaServico>01.08</ItemListaServico>"))
    retorno = ("<GerarNfseResposta><ListaMensagemRetorno><MensagemRetorno><Codigo>X1</Codigo>"
               "<Mensagem>Item da lista de serviço não permitido.</Mensagem></MensagemRetorno>"
               "</ListaMensagemRetorno></GerarNfseResposta>")
    r = comparar(NFSE_ABRASF, depois, retorno)
    item = _por_caminho(r, "Servico/ItemListaServico")
    assert item.classificacao == RELEVANTE and item.relacionada_rejeicao
    assert r.diferencas[0] is item


def test_cruzamento_cnpj_do_tomador_nao_marca_o_prestador():
    tomador = NFSE_ABRASF[NFSE_ABRASF.index("<TomadorServico>"):]
    cnpj_tomador = tomador[tomador.index("<Cnpj>") + 6:tomador.index("</Cnpj>")]
    depois = NFSE_ABRASF.replace("<Cnpj>11222333000181</Cnpj>", "<Cnpj>11222333000100</Cnpj>")
    depois = depois.replace(f"<Cnpj>{cnpj_tomador}</Cnpj>", f"<Cnpj>{cnpj_tomador[:-2]}00</Cnpj>")
    retorno = ("<Resposta><ListaMensagemRetorno><MensagemRetorno><Codigo>X2</Codigo>"
               "<Mensagem>CNPJ do tomador inválido.</Mensagem></MensagemRetorno></ListaMensagemRetorno></Resposta>")
    r = comparar(NFSE_ABRASF, depois, retorno)
    relacionadas = [d.caminho for d in r.diferencas if d.relacionada_rejeicao]
    assert len(relacionadas) == 1 and "TomadorServico" in relacionadas[0]


def test_retorno_nao_interpretavel_segue_com_aviso():
    depois = _trocar(NFE, ("<vNF>150.00</vNF>", "<vNF>155.00</vNF>"))
    r = comparar(NFE, depois, "isto não é um retorno")
    assert len(r.diferencas) == 1
    assert any("cruzamento" in a for a in r.avisos)


def test_retorno_no_lugar_do_documento_erro():
    retorno = (EXEMPLO / "retorno_rejeicao_ncm.xml").read_bytes()
    with pytest.raises(ErroEntrada) as erro:
        comparar(NFE, retorno)
    assert "retorno de autorização" in str(erro.value)


def test_documento_dentro_de_json_em_base64_gzip():
    depois = _trocar(NFSE_NACIONAL, ("<vServ>0.00</vServ>", "<vServ>350.00</vServ>"))
    embrulhado = json.dumps({"idDPS": "DPS1", "nfseXmlGZipB64":
                             base64.b64encode(gzip.compress(depois.encode())).decode()})
    doc = carregar_documento(embrulhado, "teste")
    assert doc.layout == "NFSe Nacional" and doc.embutido
    assert len(comparar(NFSE_NACIONAL, embrulhado).diferencas) == 1


def test_limite_de_tamanho():
    with pytest.raises(ErroEntrada) as erro:
        carregar_documento(b"<a>" + b"x" * LIMITE_ARQUIVO + b"</a>", "antes")
    assert "10 MB" in str(erro.value)


def test_mesma_entrada_mesma_saida():
    a = (EXEMPLO / "nfe_antes_autorizada.xml").read_bytes()
    b = (EXEMPLO / "nfe_depois_rejeitada.xml").read_bytes()
    assert para_json(comparar(a, b)) == para_json(comparar(a, b))


def test_markdown_escapa_barra_vertical():
    depois = _trocar(NFE, ("<xProd>PRODUTO FICTICIO 1</xProd>", "<xProd>PRODUTO | MODELO A</xProd>"))
    assert "PRODUTO \\| MODELO A" in para_markdown(comparar(NFE, depois))


# --- Tabela de classificação ampliada ------------------------------------------------

from auditor_fiscal.comparador import _classificar  # noqa: E402


@pytest.mark.parametrize("layout, caminho, esperado", [
    ("NFCe", "NFe/infNFe/pag/detPag/tPag", RELEVANTE),
    ("NFCe", "NFe/infNFe/pag/vTroco", RELEVANTE),
    ("NFe", "NFe/infNFe/cobr/dup/vDup", RELEVANTE),
    ("NFe", "NFe/infNFe/transp/modFrete", RELEVANTE),
    ("NFe", "NFe/infNFe/det/prod/cEAN", RELEVANTE),
    ("NFe", "NFe/infNFe/det/prod/qTrib", RELEVANTE),
    ("NFe", "NFe/infNFe/det/prod/comb/cProdANP", RELEVANTE),
    ("NFe", "NFe/infNFe/ide/NFref/refNFe", RELEVANTE),
    ("NFe", "NFe/infNFe/dest/ISUF", RELEVANTE),
    ("NFe", "NFe/infNFe/infRespTec/CNPJ", RELEVANTE),
    ("NFe", "NFe/infNFe/det/prod/xProd", NEUTRA),
    ("NFe", "NFe/infNFe/transp/vol/qVol", NEUTRA),
    ("NFe", "NFe/infNFe/infAdic/infCpl", NEUTRA),
    ("NFSe Nacional", "DPS/infDPS/dCompet", RELEVANTE),
    ("NFSe Nacional", "DPS/infDPS/tpEmit", RELEVANTE),
    ("NFSe Nacional", "DPS/infDPS/toma/end/endNac/cMun", RELEVANTE),
    ("NFSe Nacional", "DPS/infDPS/toma/end/xLgr", NEUTRA),
    ("NFSe Nacional", "DPS/infDPS/serv/cServ/xDescServ", NEUTRA),
    ("NFSe ABRASF", "CompNfse/Nfse/InfNfse/x/ConstrucaoCivil/CodigoObra", RELEVANTE),
    ("NFSe ABRASF", "InfDeclaracaoPrestacaoServico/TomadorServico/Endereco/CodigoMunicipio", RELEVANTE),
    ("NFSe ABRASF", "InfDeclaracaoPrestacaoServico/Intermediario/IdentificacaoIntermediario/CpfCnpj/Cnpj",
     RELEVANTE),
    ("NFSe ABRASF", "InfDeclaracaoPrestacaoServico/TomadorServico/Endereco/Bairro", NEUTRA),
])
def test_classificacao_ampliada(layout, caminho, esperado):
    classificacao, motivo = _classificar(caminho, layout)
    assert classificacao == esperado
    assert motivo


def test_identificadores_continuam_irrelevantes_mesmo_dentro_de_grupo_relevante():
    assert _classificar("NFe/infNFe/ide/nNF", "NFe")[0] == IRRELEVANTE
    assert _classificar("NFe/infNFe/ide/dhEmi", "NFCe")[0] == IRRELEVANTE


def test_pagamento_alterado_na_nfce_ponta_a_ponta():
    nfce = (AMOSTRAS / "nfce_cnpj_alfanumerico_valida.xml").read_text(encoding="utf-8")
    pagamento = ("      <pag>\n        <detPag>\n          <tPag>01</tPag>\n          <vPag>37.50</vPag>\n"
                 "        </detPag>\n      </pag>\n    </infNFe>")
    antes = nfce.replace("    </infNFe>", pagamento, 1)
    depois = antes.replace("<tPag>01</tPag>", "<tPag>17</tPag>")
    d = _por_caminho(comparar(antes, depois), "pag/detPag/tPag")
    assert d.classificacao == RELEVANTE and "Pagamento" in d.motivo
