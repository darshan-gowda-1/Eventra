from unittest.mock import MagicMock

import pytest
from app.database import check_database_connection
from sqlalchemy.exc import OperationalError


@pytest.mark.unit
def test_check_database_connection_returns_true_on_success() -> None:
    """check_database_connection returns True when SELECT 1 succeeds."""
    mock_engine = MagicMock()
    mock_conn = MagicMock()
    mock_engine.connect.return_value.__enter__.return_value = mock_conn

    assert check_database_connection(mock_engine) is True
    mock_conn.execute.assert_called_once()


@pytest.mark.unit
def test_check_database_connection_returns_false_on_sqlalchemy_error() -> None:
    """check_database_connection returns False when SQLAlchemy raises an error."""
    mock_engine = MagicMock()
    mock_engine.connect.side_effect = OperationalError("SELECT 1", {}, Exception("conn refused"))

    assert check_database_connection(mock_engine) is False
