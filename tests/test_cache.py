from infra.cache_repository import SQLCacheRepository


def test_la_clave_ignora_forma_pero_no_fechas(tmp_path):
    repo = SQLCacheRepository(str(tmp_path / "cache.json"))
    a = repo.normalize_question("¿Cuántas ventas hubo en enero de 2025?", ["enero"])
    b = repo.normalize_question("cuántas ventas hubo en enero de 2025", ["enero"])
    c = repo.normalize_question("¿Cuántas ventas hubo en enero de 2024?", ["enero"])
    d = repo.normalize_question("¿Cuántas ventas hubo en marzo de 2025?", ["enero", "marzo"])
    assert a == b
    assert a != c   # otro año: otro SQL
    assert a != d   # otro mes: otro SQL


def test_guarda_y_carga(tmp_path):
    repo = SQLCacheRepository(str(tmp_path / "cache.json"))
    repo.save({"k": {"sql": "SELECT 1;", "tables": []}})
    assert repo.load()["k"]["sql"] == "SELECT 1;"
