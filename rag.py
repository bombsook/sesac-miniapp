"""비교기업 시연 문서를 Supabase에서 검색하고 근거가 있는 답을 만듭니다."""

import json
import re
from dataclasses import dataclass

import psycopg
from psycopg import sql
from langchain_upstage import UpstageEmbeddings
from pydantic import SecretStr

from solar import chat


COLLECTION = "miniapp_peer_case_shopify_2026"
UNKNOWN = "저장된 문서에서 답을 확인하지 못했습니다. 각 기업의 공식 제품 설명이나 최신 공시를 확인해 주세요."


@dataclass(frozen=True)
class Evidence:
    document_name: str
    paragraph_number: int
    content: str
    source_url: str

    @property
    def label(self) -> str:
        return f"{self.document_name} 문단 {self.paragraph_number}"


@dataclass(frozen=True)
class RagAnswer:
    answer: str
    evidence: tuple[Evidence, ...]


def split_paragraphs(text: str) -> list[str]:
    """빈 줄을 경계로 문단을 나눕니다."""
    return [part.strip() for part in re.split(r"\n\s*\n", text.replace("\r\n", "\n")) if part.strip()]


def _database_url(value: str) -> str:
    if not value:
        raise ValueError("SUPABASE_DB_URL 설정이 필요합니다.")
    if value.startswith("postgresql+asyncpg://"):
        return "postgresql://" + value.removeprefix("postgresql+asyncpg://")
    if value.startswith("postgres://"):
        return "postgresql://" + value.removeprefix("postgres://")
    if not value.startswith("postgresql://"):
        raise ValueError("Supabase의 PostgreSQL 연결 주소를 확인해 주세요.")
    return value


def _connect(database_url: str):
    return psycopg.connect(_database_url(database_url), sslmode="require", connect_timeout=10)


def _vector_type(cursor):
    cursor.execute(
        """SELECT namespace.nspname
           FROM pg_extension AS extension
           JOIN pg_namespace AS namespace ON namespace.oid = extension.extnamespace
           WHERE extension.extname = 'vector'"""
    )
    row = cursor.fetchone()
    if not row:
        raise ValueError("Supabase에서 vector 확장을 찾지 못했습니다.")
    return sql.Identifier(row[0], "vector")


def _embeddings(api_key: str) -> UpstageEmbeddings:
    if not api_key:
        raise ValueError("UPSTAGE_API_KEY 설정이 필요합니다.")
    return UpstageEmbeddings(
        model="solar-embedding-2",
        base_url="https://api.upstage.ai/v1",
        api_key=SecretStr(api_key),
    )


def prepare_database(database_url: str) -> None:
    """시연 전용 테이블을 만듭니다. 기존 수업 청크 테이블은 건드리지 않습니다."""
    with _connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute("CREATE SCHEMA IF NOT EXISTS extensions")
            cursor.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions")
            vector_type = _vector_type(cursor)
            cursor.execute(
                sql.SQL("""CREATE TABLE IF NOT EXISTS public.miniapp_rag_chunks (
                    collection_id text NOT NULL,
                    document_name text NOT NULL,
                    paragraph_number integer NOT NULL,
                    content text NOT NULL,
                    source_url text NOT NULL DEFAULT '',
                    embedding {}(1024) NOT NULL,
                    PRIMARY KEY (collection_id, document_name, paragraph_number)
                )""").format(vector_type)
            )


def save_documents(database_url: str, api_key: str, documents: dict[str, str]) -> int:
    """문단을 임베딩한 뒤 시연 전용 문서만 갱신합니다."""
    rows = []
    for document_name, text in documents.items():
        for number, paragraph in enumerate(split_paragraphs(text), start=1):
            urls = re.findall(r"https?://[^\s]+", paragraph)
            source_url = urls[0] if urls else ""
            rows.append((document_name, number, paragraph, source_url))
    if not rows:
        raise ValueError("저장할 문단이 없습니다.")

    vectors = _embeddings(api_key).embed_documents([row[2] for row in rows])
    if len(vectors) != len(rows) or any(len(vector) != 1024 for vector in vectors):
        raise ValueError("임베딩 결과의 개수 또는 차원이 예상과 다릅니다.")

    prepare_database(database_url)
    with _connect(database_url) as connection:
        with connection.cursor() as cursor:
            vector_type = _vector_type(cursor)
            for name in documents:
                cursor.execute(
                    "DELETE FROM public.miniapp_rag_chunks WHERE collection_id = %s AND document_name = %s",
                    (COLLECTION, name),
                )
            for (name, number, content, source_url), vector in zip(rows, vectors):
                cursor.execute(
                    sql.SQL("""INSERT INTO public.miniapp_rag_chunks
                    (collection_id, document_name, paragraph_number, content, source_url, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s::{})""").format(vector_type),
                    (COLLECTION, name, number, content, source_url, str(vector)),
                )
    return len(rows)


def search(database_url: str, api_key: str, question: str, limit: int = 5) -> list[Evidence]:
    """시연 문서 중 질문과 의미가 가까운 문단을 찾습니다."""
    if not question.strip():
        return []
    vector = _embeddings(api_key).embed_query(question.strip())
    if len(vector) != 1024:
        raise ValueError("질문 임베딩의 차원이 예상과 다릅니다.")
    with _connect(database_url) as connection:
        with connection.cursor() as cursor:
            vector_type = _vector_type(cursor)
            cursor.execute(
                sql.SQL("""SELECT document_name, paragraph_number, content, source_url
                   FROM public.miniapp_rag_chunks
                   WHERE collection_id = %s
                   ORDER BY embedding <=> %s::{}
                   LIMIT %s""").format(vector_type),
                (COLLECTION, str(vector), limit),
            )
            return [Evidence(*row) for row in cursor.fetchall()]


def answer_question(database_url: str, api_key: str, question: str) -> RagAnswer:
    """검색 문단으로만 답하고, 확인한 문단을 함께 돌려줍니다."""
    found = search(database_url, api_key, question)
    if not found:
        return RagAnswer(UNKNOWN, ())

    context = "\n\n".join(
        f"[근거 {index}] {item.label}\n{item.content}"
        for index, item in enumerate(found, start=1)
    )
    result = chat(
        [
            {
                "role": "system",
                "content": (
                    "제공된 근거 문단만으로 한국어로 답한다. 질문에 답할 직접적인 근거가 없으면 "
                    "found를 false로 한다. 근거가 있으면 found를 true로 하고 사용한 근거의 번호와 "
                    "원문에서 그대로 복사한 짧은 문구를 evidence에 적는다. "
                    "반드시 JSON 객체만 반환한다: "
                    '{"found":true,"answer":"답변","evidence":[{"id":1,"quote":"원문 문구"}]}.'
                ),
            },
            {"role": "user", "content": f"질문: {question}\n\n{context}"},
        ],
        api_key=api_key,
        temperature=0,
        response_format={"type": "json_object"},
    )
    try:
        payload = json.loads(result["choices"][0]["message"]["content"])
        if not isinstance(payload, dict):
            return RagAnswer(UNKNOWN, ())
        if payload.get("found") is not True or not isinstance(payload.get("answer"), str):
            return RagAnswer(UNKNOWN, ())
        cited = []
        for item in payload.get("evidence", []):
            if not isinstance(item, dict):
                continue
            index = item.get("id")
            quote = item.get("quote")
            if not isinstance(index, int) or not 1 <= index <= len(found):
                continue
            evidence = found[index - 1]
            if isinstance(quote, str) and quote.strip() and quote.strip() in evidence.content:
                if evidence not in cited:
                    cited.append(evidence)
        if cited and payload["answer"].strip():
            return RagAnswer(payload["answer"].strip(), tuple(cited))
    except (KeyError, IndexError, TypeError, ValueError):
        pass
    return RagAnswer(UNKNOWN, ())
