"""국내 IT 기획서(GitHub) → web_patterns 적재.

PDF → pdf_parser / PPTX → ppt_parser 로 구조 특징 추출 → 거버넌스 → DB.
원문 미보존: pdf_parser/ppt_parser 폴백은 original_text="" 반환.

사용:
  python scripts/ingest_kr_planning_docs.py \
    --input ~/Downloads/korean_it_planning_docs \
    --db-url sqlite+aiosqlite:///x.db --create-tables
"""
from __future__ import annotations

import argparse, asyncio, glob, os, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy import select

from app.models.tables import Base, WebSource, WebPattern
from app.models.enums import SourceStatus
from app.workers.pdf_parser import parse_pdf
from app.workers.ppt_parser import parse_pptx
from app.pattern_build import build_and_persist_pattern

_PARSERS = {
    ".pdf": lambda b, url: parse_pdf(b, url=url),
    ".pptx": lambda b, url: parse_pptx(b, url=url),
    ".ppt": lambda b, url: parse_pptx(b, url=url),
}


async def _run(args) -> int:
    files = []
    for ext in _PARSERS:
        files.extend(glob.glob(os.path.join(args.input, f"*{ext}")))
    files = sorted(files)
    if not files:
        print("[kr_planning] 지원 파일(PDF/PPTX) 없음 — --input 확인")
        return 1
    print(f"[kr_planning] 파일 {len(files)}개 (PDF/PPTX)")

    engine = create_async_engine(args.db_url)
    if args.create_tables:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    async with factory() as session:
        sid = uuid.uuid4()
        session.add(WebSource(
            id=sid,
            url="https://github.com/search?q=기획서",
            domain="github.com",
            source_type="kr_planning",
            crawl_status=SourceStatus.parsed.value,
            license_status="conditional_approved",
            discovery_method="github_search",
        ))
        await session.flush()

        n = appr = skip = err = 0
        for path in files:
            ext = os.path.splitext(path)[1].lower()
            parser = _PARSERS.get(ext)
            if not parser:
                continue
            fname = os.path.basename(path)
            try:
                content = open(path, "rb").read()
            except Exception:
                err += 1; continue
            feat = parser(content, url=f"kr_planning:{fname}")
            if feat.get("layout_type") == "unknown":
                skip += 1; continue
            _p, d = await build_and_persist_pattern(
                session, source_id=sid, raw_feature=feat,
                pattern_type="planning_doc", license_status="conditional_approved",
            )
            n += 1
            appr += 1 if d.operational else 0
            if args.limit and n >= args.limit:
                break

        await session.commit()
        total = len((await session.execute(select(WebPattern))).scalars().all())

    await engine.dispose()
    print(f"[kr_planning] persisted={n} approved={appr} skipped={skip} error={err}")
    print(f"[db] web_patterns total={total}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="국내 IT 기획서(PDF/PPTX) → web_patterns")
    p.add_argument("--input", required=True, help="기획서 디렉터리")
    p.add_argument("--db-url", default=None)
    p.add_argument("--create-tables", action="store_true")
    p.add_argument("--limit", type=int, default=None)
    args = p.parse_args()
    if not args.db_url:
        args.db_url = os.getenv("UPE_DATABASE_URL", "sqlite+aiosqlite:///upe_patterns.db")
    return asyncio.run(_run(args))


if __name__ == "__main__":
    sys.exit(main())
