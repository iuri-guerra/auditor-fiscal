import base64
import gzip
import json
from pathlib import Path

from auditor_fiscal.json_api import validar_json
from auditor_fiscal.sugestoes import separar_sugestao, sugestao_por_texto
from auditor_fiscal.xml_fiscal import validar_xml

AMOSTRAS = Path(__file__).resolve().parent.parent / "amostras"


def _arquivo(tmp_path, nome, conteudo):
    caminho = tmp_path / nome
    caminho.write_text(conteudo, encoding="utf-8")
    return caminho


def test_retorno_sefaz_ignora_autorizada_e_aponta_rejeitada():
    r = validar_xml(AMOSTRAS / "retorno_sefaz_lote_com_rejeicao.xml")
    assert r.documento == "Retorno SEFAZ"
    assert len(r.erros) == 1  # a nota autorizada (100) e o lote processado (104) não são erro
    problema, sugestao = separar_sugestao(r.erros[0])
    assert "cStat 778" in problema and "NCM" in sugestao


def test_retorno_sefaz_rejeicao_do_lote_sem_protocolo(tmp_path):
    xml = """<retEnviNFe xmlns="http://www.portalfiscal.inf.br/nfe"><tpAmb>2</tpAmb>
    <cStat>656</cStat><xMotivo>Rejeição: Consumo Indevido</xMotivo></retEnviNFe>"""
    r = validar_xml(_arquivo(tmp_path, "r.xml", xml))
    assert "Lote: SEFAZ cStat 656" in r.erros[0]


def test_retorno_sefaz_em_processamento_vira_alerta(tmp_path):
    xml = """<retConsReciNFe><cStat>105</cStat><xMotivo>Lote em processamento</xMotivo></retConsReciNFe>"""
    r = validar_xml(_arquivo(tmp_path, "r.xml", xml))
    assert r.status == "ALERTA"


def test_retorno_abrasf_usa_correcao_do_provedor():
    r = validar_xml(AMOSTRAS / "retorno_abrasf_com_erros.xml")
    assert r.documento == "Retorno ABRASF"
    assert len(r.erros) == 2
    assert "Correção indicada pelo provedor" in separar_sugestao(r.erros[0])[1]
    assert "LC 116" in separar_sugestao(r.erros[1])[1]  # sem Correcao: sugestão pelo texto


def test_retorno_abrasf_dentro_de_soap():
    r = validar_xml(AMOSTRAS / "retorno_abrasf_soap_embutido.xml")
    assert r.documento == "Retorno ABRASF"
    assert r.erros[0].startswith("RPS 1501:")


def test_alerta_abrasf(tmp_path):
    xml = """<Resposta><ListaMensagemAlertaRetorno><MensagemRetorno><Codigo>A1</Codigo>
    <Mensagem>Aviso qualquer</Mensagem></MensagemRetorno></ListaMensagemAlertaRetorno></Resposta>"""
    r = validar_xml(_arquivo(tmp_path, "r.xml", xml))
    assert r.status == "ALERTA" and r.erros == []


def test_retorno_nfse_nacional_json():
    r = validar_json(AMOSTRAS / "retorno_nfse_nacional_com_erros.json")
    assert r.documento == "Retorno NFS-e Nacional"
    assert len(r.erros) == 2 and len(r.avisos) == 1
    assert "(cTribNac: 999999)" in r.erros[0]


def test_retorno_sefaz_embrulhado_em_json():
    r = validar_json(AMOSTRAS / "retorno_api_embrulhado.json")
    assert "Retorno SEFAZ" in r.documento
    assert any("cStat 539" in e for e in r.erros)


def test_nfse_em_base64_gzip_dentro_do_json(tmp_path):
    xml = (AMOSTRAS / "nfse_nacional_com_erros.xml").read_bytes()
    dados = {"chaveAcesso": "123", "idDPS": "DPS1", "nfseXmlGZipB64": base64.b64encode(gzip.compress(xml)).decode()}
    r = validar_json(_arquivo(tmp_path, "r.json", json.dumps(dados)))
    assert any("XML embutido (NFSe Nacional)" in e and "<nNFSe>" in e for e in r.erros)


def test_payload_comum_continua_sendo_payload():
    r = validar_json(AMOSTRAS / "api_emissao_valida.json")
    assert r.documento == "Payload API" and r.status == "OK"


def test_retorno_generico_em_xml(tmp_path):
    xml = """<resposta><erros><erro><codigo>X1</codigo><descricao>Certificado vencido</descricao></erro>
    </erros></resposta>"""
    r = validar_xml(_arquivo(tmp_path, "r.xml", xml))
    assert r.documento == "Retorno (genérico)"
    assert "certificado" in separar_sugestao(r.erros[0])[1].lower()


def test_sugestao_por_texto():
    assert "RPS" in sugestao_por_texto("RPS já informado.")
    assert "inscrição municipal" in sugestao_por_texto("Inscrição Municipal não confere").lower()
    assert sugestao_por_texto("loja fechada") is None
