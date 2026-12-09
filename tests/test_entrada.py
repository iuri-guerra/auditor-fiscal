import json
from pathlib import Path

import pytest

from auditor_fiscal.campos import CAMPOS, rotulo_para_caminho
from auditor_fiscal.cstat import CAMPOS_POR_CSTAT, consultar_cstat, campos_relacionados
from auditor_fiscal.entrada import (
    LIMITE_TEXTO_COLADO,
    ErroEntrada,
    carregar_documento,
    carregar_retorno,
)

AMOSTRAS = Path(__file__).resolve().parent.parent / "amostras"


def test_carrega_documento_de_bytes_e_de_texto():
    conteudo = (AMOSTRAS / "nfe_valida.xml").read_bytes()
    assert carregar_documento(conteudo).layout == "NFe"
    assert carregar_documento(conteudo.decode("utf-8")).nome_layout == "NF-e"


def test_documento_dentro_de_soap_e_embutido():
    nfe = (AMOSTRAS / "nfe_valida.xml").read_text(encoding="utf-8").split("\n", 1)[1]
    soap = ("<Envelope><Body><resposta>" + nfe.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            + "</resposta></Body></Envelope>")
    doc = carregar_documento(soap)
    assert doc.layout == "NFe" and doc.embutido


@pytest.mark.parametrize("conteudo, trecho", [
    ("", "vazio"),
    ("   ", "vazio"),
    ("texto qualquer", "nem JSON"),
    ('{"a": 1,}', "JSON inválido"),
    ("<pedido><numero>1</numero></pedido>", "layout"),
])
def test_entradas_invalidas(conteudo, trecho):
    with pytest.raises(ErroEntrada) as erro:
        carregar_documento(conteudo, "Teste")
    assert trecho in str(erro.value) and str(erro.value).startswith("Teste:")


def test_limite_de_texto_colado():
    with pytest.raises(ErroEntrada) as erro:
        carregar_documento("<a>" + "x" * LIMITE_TEXTO_COLADO + "</a>")
    assert "5 MB" in str(erro.value)


def test_xxe_bloqueado():
    ataque = '<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><a>&x;</a>'
    with pytest.raises(ErroEntrada) as erro:
        carregar_documento(ataque)
    assert "bloqueado por segurança" in str(erro.value)


def test_carregar_retorno_xml_json_e_irreconhecivel():
    assert carregar_retorno((AMOSTRAS / "retorno_sefaz_lote_com_rejeicao.xml").read_bytes()).tipo == "Retorno SEFAZ"
    nacional = carregar_retorno((AMOSTRAS / "retorno_nfse_nacional_com_erros.json").read_text(encoding="utf-8"))
    assert nacional.tipo == "Retorno NFS-e Nacional" and len(nacional.ocorrencias) == 3
    assert carregar_retorno(json.dumps({"qualquer": "coisa"})) is None


def test_campos_relacionados_por_cstat():
    assert campos_relacionados("778") == ("NCM",)
    assert campos_relacionados(539) == campos_relacionados("0539")
    assert campos_relacionados("12345") == () and campos_relacionados(None) == ()
    assert all(consultar_cstat(c) is not None for c in CAMPOS_POR_CSTAT), "todo cStat mapeado existe na tabela"


def test_rotulo_amigavel_pelo_sufixo_mais_longo():
    assert rotulo_para_caminho("NFe", "NFe/infNFe/total/ICMSTot/vNF") == "Valor total da nota"
    assert rotulo_para_caminho("NFe", "NFe/infNFe/total/ICMSTot/vProd") == "Total dos produtos"
    assert rotulo_para_caminho("NFe", "NFe/infNFe/det/prod/vProd") == "Valor do item (vProd)"
    assert rotulo_para_caminho("NFSe Nacional", "DPS/infDPS/toma/xNome") == "Nome do destinatário/tomador"
    assert rotulo_para_caminho("NFe", "NFe/infNFe/qualquer/coisa") is None
    assert all(c.rotulo and c.caminhos for c in CAMPOS.values())
