from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime

from ..config import GROQ_MODEL, REFORMULATOR_MODEL


class SQLGenerateRequest(BaseModel):
    question: str = Field(..., description="Pregunta en lenguaje natural")
    model: str = Field(
        default="deepseek-coder-1.7b-instruct", description="Modelo LLM a usar"
    )
    use_rag: bool = Field(default=True, description="Usar RAG para contexto")
    prompt_mode: str = Field(
        default="minimal",
        description="Modo de prompt: full, schema, minimal, qwen, cloud, groq",
    )


class SQLQueryRequest(BaseModel):
    """Request para query completo: generar SQL + ejecutar + retornar resultados."""

    question: str = Field(..., description="Pregunta en lenguaje natural")
    model: str = Field(
        default="deepseek-coder-1.7b-instruct", description="Modelo LLM a usar"
    )
    use_rag: bool = Field(default=True, description="Usar RAG para contexto")
    prompt_mode: str = Field(
        default="minimal",
        description="Modo de prompt: minimal, full, schema, qwen, cloud, groq",
    )
    use_groq: bool = Field(default=False, description="Usar Groq en lugar de Ollama")
    use_cloud: bool = Field(default=False, description="Usar un modelo en la nube")
    groq_model: str = Field(default=GROQ_MODEL, description="Modelo Groq a usar")
    sql_context: Optional[Dict[str, Any]] = Field(
        default=None, description="Contexto conversacional para follow-ups"
    )
    validate_before_execute: bool = Field(
        default=True, description="Validar SQL antes de ejecutar"
    )


class SQLQueryResponse(BaseModel):
    """Response completo con SQL generado y resultados ejecutados."""

    success: bool
    question: str
    sql: Optional[str] = None
    valid: bool = True
    errors: Optional[List[str]] = None
    warnings: Optional[List[str]] = None
    columns: Optional[List[str]] = None
    rows: Optional[List[Dict[str, Any]]] = None
    row_count: int = 0
    tables: Optional[List[str]] = None
    params: Optional[Dict[str, Any]] = None
    rag_examples: Optional[List[Dict[str, Any]]] = None
    cached: bool = False
    execution_time: Optional[float] = None
    model_used: str
    timestamp: datetime = Field(default_factory=datetime.now)
    error: Optional[str] = None


class SQLReformulateRequest(BaseModel):
    """Request para reformular pregunta con contexto."""

    question: str = Field(..., description="Pregunta actual del usuario")
    history: List[Dict[str, str]] = Field(..., description="Historial de conversación")
    model: str = Field(
        default=REFORMULATOR_MODEL,
        description="Modelo de Groq a usar para reformulación",
    )


class SQLReformulateResponse(BaseModel):
    """Response con pregunta reformulada."""

    original_question: str
    reformulated_question: str
    was_reformed: bool
    model_used: str


class SQLGenerateResponse(BaseModel):
    question: str
    raw_sql: str
    valid: bool
    errors: Optional[List[str]] = None
    suggested_fix: Optional[str] = None
    execution_time: Optional[float] = None
    model_used: str
    timestamp: datetime = Field(default_factory=datetime.now)


class SQLValidateRequest(BaseModel):
    sql: str = Field(..., description="SQL a validar")


class SQLValidateResponse(BaseModel):
    sql: str
    valid: bool
    syntax_valid: bool
    schema_valid: bool
    errors: Optional[List[str]] = None
    warnings: Optional[List[str]] = None
    tables_used: Optional[List[str]] = None
    columns_checked: Optional[Dict[str, List[str]]] = None


class SQLExecuteRequest(BaseModel):
    sql: str = Field(..., description="SQL a ejecutar")
    validate_first: bool = Field(
        default=True, description="Validar SQL antes de ejecutar"
    )


class SQLExecuteResponse(BaseModel):
    success: bool
    sql: str
    columns: Optional[List[str]] = None
    rows: Optional[List[Dict[str, Any]]] = None
    row_count: int = 0
    execution_time: Optional[float] = None
    error: Optional[str] = None


class TableInfo(BaseModel):
    name: str
    columns: List[Dict[str, Any]]
    row_count: Optional[int] = None
    primary_key: Optional[str] = None
    foreign_keys: List[Dict[str, Any]] = Field(default_factory=list)


class TablesListResponse(BaseModel):
    tables: List[TableInfo]


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None
    status_code: int
