import json
from pathlib import Path

from auditor_fiscal.json_api import validar_json

AMOSTRAS = Path(__file__).resolve().parent.parent / "amostras"


def _json(tmp_path, dados):
    caminho = tmp_path / "payload.json"
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    return validar_json(caminho)


def _payload(**extra):
    base = {
        "ambiente": 2,
        "emitente": {"cnpj": "11222333000181"},
        "itens": [{"descricao": "Item", "quantidade": 2, "valor_unitario": 10.5}],
    }
    base.update(extra)
    return base


def test_json_valido_com_bom():
    assert validar_json(AMOSTRAS / "api_emissao_valida.json").erros == []


def test_json_malformado_informa_linha():
    r = validar_json(AMOSTRAS / "api_json_malformado.json")
    assert r.erros[0].startswith("JSON inválido na linha")


def test_raiz_lista():
    r = validar_json(AMOSTRAS / "api_lote_raiz_lista.json")
    assert "veio list" in r.erros[0]


def test_payload_minimo_ok(tmp_path):
    assert _json(tmp_path, _payload()).erros == []


def test_campos_obrigatorios(tmp_path):
    r = _json(tmp_path, {"ambiente": 2})
    assert "Campo obrigatório ausente ou vazio: 'emitente'" in r.erros
    assert "Campo obrigatório ausente ou vazio: 'itens'" in r.erros


def test_valor_total_divergente(tmp_path):
    r = _json(tmp_path, _payload(valor_total=30))
    assert any("diferente da soma dos itens (21.00)" in e for e in r.erros)


def test_valor_total_correto(tmp_path):
    assert _json(tmp_path, _payload(valor_total=21.0)).erros == []


def test_booleano_nao_e_numero(tmp_path):
    dados = _payload()
    dados["itens"][0]["quantidade"] = True
    r = _json(tmp_path, dados)
    assert any("deve ser numérico" in e for e in r.erros)


def test_emitente_com_cnpj_alfanumerico(tmp_path):
    r = _json(tmp_path, _payload(emitente={"cnpj": "12.ABC.345/01DE-35"}))
    assert r.erros == []
