"""Design2Code(HTML) → web_patterns 적재.

SALT-NLP/Design2Code (ODC-BY): 웹페이지 HTML → html_parser → 거버넌스 → DB.
html_parser 가 section_order/table_structure/card_count/layout_type 추출.
original_text 는 abstraction_guard 가 leak_probe 로 처리 → 원문 미저장.

사용:
  python scripts/ingest_design2code.py \
    --input ~/Downloads/opensource_web_designs/design2code \
    --db-url sqlite+aiosqlite:///x.db --create-tables
"""
from __future__ import annotations

import argparse, asyncio, glob, os, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy import select

from app.models.tables import Base, WebSource, WebPattern
from app.models.enums import SourceStatus
from app.workers.html_parser import parse_html
from app.pattern_build import build_and_persist_pattern


async def _run(args) -> int:
    html_files = sorted(glob.glob(os.path.join(args.input, "*.html")))
    if not html_files:
        print("[design2code] HTML 파일 없음 — --input 경로 확인")
        return 1
    print(f"[design2code] HTML {len(html_files)}개")

    engine = create_async_engine(args.db_url)
    if args.create_tables:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    async with factory() as session:
        sid = uuid.uuid4()
        session.add(WebSource(
            id=sid,
            url="https://huggingface.co/datasets/SALT-NLP/Design2Code",
            domain="huggingface.co",
            source_type="design2code",
            crawl_status=SourceStatus.parsed.value,
            license_status="allowed",
            discovery_method="hf_download",
        ))
        await session.flush()

        n = appr = skip = 0
        for path in html_files:
            fid = os.path.splitext(os.path.basename(path))[0]
            try:
                html = open(path, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            feat = parse_html(html, url=f"design2code:{fid}")
            if feat.get("layout_type") == "unknown":
                skip += 1
                continue
            _p, d = await build_and_persist_pattern(
                session, source_id=sid, raw_feature=feat,
                pattern_type="web_layout", license_status="allowed",
            )
            n += 1
            appr += 1 if d.operational else 0
            if args.limit and n >= args.limit:
                break

        await session.commit()
        total = len((await session.execute(select(WebPattern))).scalars().all())

    await engine.dispose()
    print(f"[design2code] persisted={n} approved={appr} skipped_unknown={skip}")
    print(f"[db] web_patterns total={total}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="Design2Code HTML → web_patterns")
    p.add_argument("--input", required=True, help="HTML 디렉터리")
    p.add_argument("--db-url", default=None)
    p.add_argument("--create-tables", action="store_true")
    p.add_argument("--limit", type=int, default=None)
    args = p.parse_args()
    if not args.db_url:
        args.db_url = os.getenv("UPE_DATABASE_URL", "sqlite+aiosqlite:///upe_patterns.db")
    return asyncio.run(_run(args))


if __name__ == "__main__":
    sys.exit(main())
