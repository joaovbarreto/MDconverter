from __future__ import annotations

from mdconverter.mdtext import MAX_LINE, finalize, inline_code, render_table
from mdconverter.pdf.render import _reindent_json, split_sql


def test_tabela_escapa_pipe_e_remove_colunas_vazias():
    out = render_table([["A", "", "B"], ["x|y", "", "z"]])
    assert out == "| A | B |\n|---|---|\n| x\\|y | z |"


def test_tabela_larga_vira_registros():
    rows = [["Campo", "Descrição"]] + [[f"c{i}", "texto " * 300] for i in range(2)]
    out = render_table(rows)
    assert out.startswith("**Registro 1**")
    assert "- Campo: c0" in out


def test_tabela_de_uma_coluna_vira_lista():
    assert render_table([["Item"], ["a"], ["b"]]) == "- Item\n- a\n- b"


def test_finalize_quebra_linhas_longas_fora_de_codigo():
    paragraph = ("Frase de teste com várias palavras. " * 80).strip()
    code = "x" * 1500
    out = finalize(f"{paragraph}\n\n```\n{code}\n```\n")
    lines = out.splitlines()
    assert all(len(ln) <= MAX_LINE for ln in lines)
    assert sum(1 for ln in lines if ln.startswith("Frase")) >= 3


def test_inline_code_com_crase():
    assert inline_code("a`b") == "``a`b``"
    assert inline_code("x") == "`x`"


def test_json_reindentado_sem_alterar_numeros():
    lines = _reindent_json('{"price": 89.90, "itens": [1, 2], "ok": true}')
    assert lines == ['{', '  "price": 89.90,', '  "itens": [', '    1,', '    2', '  ],', '  "ok": true', '}']


def test_sql_colado_e_separado():
    assert split_sql("SELECT * FROM A; SELECT * FROM B;") == ["SELECT * FROM A;", "SELECT * FROM B;"]


def test_hifenizacao_resolvida_pelo_vocabulario():
    from mdconverter.pdf import _resolve_hyphens
    from mdconverter.pdf.blocks import HYPHEN_JOIN

    text = f"transduction models. A transduc-{HYPHEN_JOIN}tion step. Um guarda-{HYPHEN_JOIN}chuva."
    assert _resolve_hyphens(text) == "transduction models. A transduction step. Um guarda-chuva."
