# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.core.m04_workspace import TABLE_NAME
from agentic_tabular_data_onboarding_demo.core.m04_workspace import MAX_LIMIT
from agentic_tabular_data_onboarding_demo.core.m04_workspace import SqlResult
from agentic_tabular_data_onboarding_demo.core.m04_workspace import Workspace
from agentic_tabular_data_onboarding_demo.core.m04_workspace import quote_identifier

import pytest

from agentic_tabular_data_onboarding_demo.core.m03_read_table import read_table


@pytest.fixture
def workspace(tmp_path):
    lines = ['Order "ID"\tQty']
    for index in range(1, 301):
        lines.append(f"SO-{index}\t{index}")
    path = tmp_path / "a.tsv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with Workspace(read_table(path)) as ws:
        yield ws


def test_quote_identifier():
    assert quote_identifier('Order "ID"') == '"Order ""ID"""'


class TestWorkspace:
    def test_query(self, workspace):
        result = workspace.query(
            f'SELECT _row_no, "Order ""ID""", Qty FROM {TABLE_NAME} ORDER BY _row_no',
            limit=2,
        )
        assert isinstance(result, SqlResult)
        assert result.columns == ["_row_no", 'Order "ID"', "Qty"]
        assert result.rows == [[1, "SO-1", "1"], [2, "SO-2", "2"]]
        assert result.truncated is True
        assert result.error is None

    def test_not_truncated(self, workspace):
        result = workspace.query(f"SELECT COUNT(*) AS n FROM {TABLE_NAME}")
        assert result.rows == [[300]]
        assert result.truncated is False

    def test_limit_clamped(self, workspace):
        assert (
            len(workspace.query(f"SELECT * FROM {TABLE_NAME}", limit=1000).rows)
            == MAX_LIMIT
        )
        assert len(workspace.query(f"SELECT * FROM {TABLE_NAME}", limit=0).rows) == 1

    def test_cte_and_functions(self, workspace):
        sql = f"WITH t AS (SELECT CAST(Qty AS INTEGER) AS q FROM {TABLE_NAME}) SELECT MAX(q), LENGTH('abc') FROM t"
        assert workspace.query(sql).rows == [[300, 3]]

    def test_syntax_error(self, workspace):
        result = workspace.query("SELEC nothing")
        assert result.error
        assert result.rows == []

    @pytest.mark.parametrize(
        "sql",
        [
            f"DELETE FROM {TABLE_NAME}",
            f"UPDATE {TABLE_NAME} SET Qty = '0'",
            f"DROP TABLE {TABLE_NAME}",
            "CREATE TABLE x (a TEXT)",
            "PRAGMA query_only = OFF",
            "ATTACH DATABASE ':memory:' AS other",
            f"SELECT 1; DELETE FROM {TABLE_NAME}",
        ],
    )
    def test_writes_denied(self, workspace, sql):
        result = workspace.query(sql)
        assert result.error
        assert workspace.query(f"SELECT COUNT(*) FROM {TABLE_NAME}").rows == [[300]]

    def test_statement_without_rows(self, workspace):
        assert workspace.query("") == SqlResult()


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.core.m04_workspace",
        preview=False,
    )
