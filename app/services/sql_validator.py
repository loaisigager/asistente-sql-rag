import time
from typing import Any, Dict, List, cast

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker

try:
    from ..config import DB_PATH
    from ..domain.sql_postprocessor import enforce_safe_sql
except ImportError:  # Streamlit importa services como paquete principal
    from config import DB_PATH
    from domain.sql_postprocessor import enforce_safe_sql


class DatabaseManager:
    def __init__(
        self,
        db_path: str | None = None,
    ):
        db_path = db_path or DB_PATH
        # Conexión de solo lectura: aunque una consulta pasara el filtro, SQLite no deja escribir.
        self.engine = create_engine(
            f"sqlite:///file:{db_path}?mode=ro&uri=true",
            connect_args={"check_same_thread": False},
            echo=False,
        )
        self.SessionLocal = sessionmaker(bind=self.engine)
        self.inspector = inspect(self.engine)

    def get_tables(self) -> List[str]:
        return self.inspector.get_table_names()

    def get_table_info(self, table_name: str) -> Dict[str, Any]:
        columns = self.inspector.get_columns(table_name)
        primary_keys = [col["name"] for col in columns if col.get("primary_key", False)]
        foreign_keys = self.inspector.get_foreign_keys(table_name)

        with self.engine.connect() as conn:
            result = conn.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
            row_count = result.scalar()

        columns_serializable = [
            {
                "name": col["name"],
                "type": str(col["type"]),
                "nullable": col.get("nullable", True),
                "default": (
                    str(col.get("default")) if col.get("default") is not None else None
                ),
            }
            for col in columns
        ]

        foreign_keys_serializable = [
            {
                "table": fk.get("table"),
                "column": fk.get("column"),
                "referred_column": fk.get("referred_columns", []),
            }
            for fk in foreign_keys
        ]

        return {
            "name": table_name,
            "columns": columns_serializable,
            "row_count": row_count,
            "primary_key": primary_keys[0] if primary_keys else None,
            "foreign_keys": foreign_keys_serializable,
        }

    def validate_sql_syntax(self, sql: str) -> tuple:
        try:
            text(sql)
            return True, None
        except SQLAlchemyError as e:
            return False, str(e)

    def validate_sql_schema(self, sql: str) -> tuple:
        errors: list[str] = []
        warnings: list[str] = []
        tables_used = []

        sql_upper = sql.strip().upper()

        # Check for prohibited statements first
        prohibited = ["INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE"]
        for stmt in prohibited:
            if sql_upper.startswith(stmt):
                errors.append(f"Statement prohibido: {stmt}")
                return False, errors, warnings

        try:
            import sqlparse
            from sqlparse import tokens

            parsed = sqlparse.parse(sql)

            if not parsed:
                return False, ["SQL vacío o inválido"], warnings

            statement = parsed[0]

            for token in statement.tokens:
                if token.ttype is tokens.DDL:
                    if token.value.upper() in prohibited:
                        errors.append(f"Statement prohibido: {token.value}")

                if token.ttype is tokens.Keyword:
                    if token.value.upper() == "FROM":
                        from_token = statement.tokens[statement.tokens.index(token) + 2]
                        if from_token and from_token.ttype is tokens.Name:
                            table_name = from_token.value
                            tables_used.append(table_name)

                            if table_name not in self.get_tables():
                                errors.append(f"Tabla '{table_name}' no existe")

                    if token.value.upper() == "JOIN":
                        join_token = statement.tokens[statement.tokens.index(token) + 2]
                        if join_token and join_token.ttype is tokens.Name:
                            table_name = join_token.value
                            tables_used.append(table_name)

                            if table_name not in self.get_tables():
                                errors.append(f"Tabla '{table_name}' no existe")

        except Exception as e:
            warnings.append(f"Error analizando schema: {str(e)}")

        return len(errors) == 0, errors, warnings

    def execute_sql(self, sql: str) -> tuple:
        start_time = time.time()
        try:
            enforce_safe_sql(sql)
        except ValueError:
            return False, None, None, 0, 0

        try:
            with self.SessionLocal() as session:
                result = session.execute(text(sql))

                if sql.strip().upper().startswith("SELECT"):
                    columns = list(result.keys())
                    rows = [dict(zip(columns, row)) for row in result.fetchall()]
                    row_count = len(rows)
                else:
                    columns = None
                    rows = None
                    rowcount = cast(int | None, getattr(result, "rowcount", None))
                    row_count = (
                        rowcount if rowcount is not None and rowcount >= 0 else 0
                    )

                session.commit()
                execution_time = time.time() - start_time

                return True, columns, rows, row_count, execution_time

        except OperationalError:
            return False, None, None, 0, 0
        except SQLAlchemyError:
            return False, None, None, 0, 0

    def get_all_tables_info(self) -> List[Dict[str, Any]]:
        tables_info = []
        for table_name in self.get_tables():
            try:
                info = self.get_table_info(table_name)
                tables_info.append(info)
            except Exception as e:
                print(f"Error getting info for {table_name}: {e}")
                continue
        return tables_info


db_manager = DatabaseManager()
