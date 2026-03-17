from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional
import time

from ..schemas.validation import (
    SQLGenerateRequest,
    SQLGenerateResponse,
    SQLValidateRequest,
    SQLValidateResponse,
    SQLExecuteRequest,
    SQLExecuteResponse,
    TableInfo,
    TablesListResponse,
    ErrorResponse
)
from ..services import db_manager, sql_generator


router = APIRouter(prefix="/api", tags=["SQL API"])


@router.post("/sql/generate", response_model=SQLGenerateResponse)
async def generate_sql(request: SQLGenerateRequest):
    result = sql_generator.generate_sql(
        question=request.question,
        model=request.model,
        use_rag=request.use_rag,
        prompt_mode=request.prompt_mode
    )
    
    if not result["success"]:
        raise HTTPException(status_code=500, detail=result.get("error", "Error generando SQL"))
    
    raw_sql = result["sql"]
    
    syntax_valid, syntax_error = db_manager.validate_sql_syntax(raw_sql)
    schema_valid, schema_errors, schema_warnings = db_manager.validate_sql_schema(raw_sql)
    
    valid = syntax_valid and schema_valid
    errors = []
    if syntax_error:
        errors.append(syntax_error)
    errors.extend(schema_errors)
    
    suggested_fix = None
    if not valid and raw_sql:
        suggested_fix = f"Verifica nombres de tablas: {db_manager.get_tables()}"
    
    return SQLGenerateResponse(
        question=request.question,
        raw_sql=raw_sql,
        valid=valid,
        errors=errors if errors else None,
        suggested_fix=suggested_fix,
        execution_time=result.get("execution_time"),
        model_used=result["model_used"]
    )


@router.post("/sql/validate", response_model=SQLValidateResponse)
async def validate_sql(request: SQLValidateRequest):
    syntax_valid, syntax_error = db_manager.validate_sql_syntax(request.sql)
    schema_valid, schema_errors, schema_warnings = db_manager.validate_sql_schema(request.sql)
    
    tables_used = []
    columns_checked = {}
    
    try:
        import sqlite3
        import sqlparse
        from sqlparse import tokens
        
        conn = sqlite3.connect("/home/germanl/database/databaseuno.sqlite")
        cursor = conn.cursor()
        
        parsed = sqlparse.parse(request.sql)
        if parsed:
            statement = parsed[0]
            
            for token in statement.tokens:
                if token.ttype is tokens.Keyword and token.value.upper() == "FROM":
                    idx = statement.tokens.index(token)
                    if len(statement.tokens) > idx + 2:
                        from_token = statement.tokens[idx + 2]
                        if from_token.ttype is tokens.Name:
                            tables_used.append(from_token.value)
                
                if token.ttype is tokens.Keyword and token.value.upper() == "JOIN":
                    idx = statement.tokens.index(token)
                    if len(statement.tokens) > idx + 2:
                        join_token = statement.tokens[idx + 2]
                        if join_token.ttype is tokens.Name:
                            tables_used.append(join_token.value)
        
        for table in tables_used:
            if table in db_manager.get_tables():
                cursor.execute(f"PRAGMA table_info({table})")
                columns_checked[table] = [row[1] for row in cursor.fetchall()]
        
        conn.close()
    
    except Exception:
        pass
    
    valid = syntax_valid and schema_valid
    errors = []
    if syntax_error:
        errors.append(syntax_error)
    errors.extend(schema_errors)
    
    return SQLValidateResponse(
        sql=request.sql,
        valid=valid,
        syntax_valid=syntax_valid,
        schema_valid=schema_valid,
        errors=errors if errors else None,
        warnings=schema_warnings if schema_warnings else None,
        tables_used=tables_used if tables_used else None,
        columns_checked=columns_checked if columns_checked else None
    )


@router.post("/sql/execute", response_model=SQLExecuteResponse)
async def execute_sql(request: SQLExecuteRequest):
    if request.validate_first:
        syntax_valid, _ = db_manager.validate_sql_syntax(request.sql)
        schema_valid, schema_errors, _ = db_manager.validate_sql_schema(request.sql)
        
        if not syntax_valid or not schema_valid:
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "SQL inválido",
                    "errors": schema_errors
                }
            )
    
    success, columns, rows, row_count, execution_time = db_manager.execute_sql(request.sql)
    
    if not success:
        raise HTTPException(status_code=500, detail="Error ejecutando SQL")
    
    return SQLExecuteResponse(
        success=True,
        sql=request.sql,
        columns=columns,
        rows=rows,
        row_count=row_count,
        execution_time=execution_time
    )


@router.get("/tables", response_model=TablesListResponse)
async def list_tables():
    tables_info = db_manager.get_all_tables_info()
    
    tables = []
    for info in tables_info:
        try:
            table_info = TableInfo(
                name=info["name"],
                columns=[{"name": col["name"], "type": col["type"]} for col in info["columns"]],
                row_count=info.get("row_count"),
                primary_key=info.get("primary_key"),
                foreign_keys=[{"table": fk.get("table"), "column": fk.get("column")} for fk in info.get("foreign_keys", [])]
            )
            tables.append(table_info)
        except Exception:
            continue
    
    return TablesListResponse(tables=tables)


@router.get("/tables/{table_name}", response_model=TableInfo)
async def get_table_info(table_name: str):
    try:
        info = db_manager.get_table_info(table_name)
        
        return TableInfo(
            name=info["name"],
            columns=[{"name": col["name"], "type": col["type"]} for col in info["columns"]],
            row_count=info["row_count"],
            primary_key=info["primary_key"],
            foreign_keys=[{"table": fk["table"], "column": fk["column"]} for fk in info["foreign_keys"]]
        )
    except Exception:
        raise HTTPException(status_code=404, detail=f"Tabla '{table_name}' no encontrada")
