"""시연 문서를 Supabase에 적재합니다. 실행: uv run python load_rag.py"""

import os
from pathlib import Path

from dotenv import load_dotenv

from rag import save_documents


def main() -> None:
    load_dotenv(".env", override=False)
    data_dir = Path(__file__).parent / "data"
    documents = {path.stem: path.read_text(encoding="utf-8") for path in sorted(data_dir.glob("*.txt"))}
    count = save_documents(
        os.environ.get("SUPABASE_DB_URL", ""),
        os.environ.get("UPSTAGE_API_KEY", ""),
        documents,
    )
    print(f"비교기업 사례 문단 {count}개를 적재했습니다.")


if __name__ == "__main__":
    main()
