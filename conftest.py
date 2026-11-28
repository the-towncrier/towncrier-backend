import pytest


@pytest.fixture(scope="session")
def django_db_modify_db_settings():
    # Creating/dropping the test database through Neon's pooler (PgBouncer) leaves sessions open on it,
    # so tests use the branch's direct host: same URL without "-pooler".
    from django.db import connections

    db = connections["default"].settings_dict
    db["HOST"] = db["HOST"].replace("-pooler.", ".")
