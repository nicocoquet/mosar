"""Jointure gauche : le recensement Mosar définit la population publiée."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from journals_model import build_record
from mosar_model import proximity_sort_key


def build_journals_dataset(
    titles: list[dict],
    themes_by_journal: dict[int, list[str]],
    mosar: dict[str, dict],
    *,
    cluster_id: int,
    mosar_source: str,
    generated_at: datetime | None = None,
) -> tuple[list[dict], dict]:
    if generated_at is None:
        generated_at = datetime.now(timezone.utc)

    by_journal = {}
    duplicate_active_titles = Counter()
    for title in titles:
        if not title.get("revueid"):
            continue
        journal_id = int(title["revueid"])
        duplicate_active_titles[journal_id] += 1
        by_journal.setdefault(journal_id, title)

    records = []
    missing_ids = []
    external_ids = Counter()
    for mosar_id, data in mosar.items():
        rid = data.get("mirabel_id")
        if rid is None:
            missing_ids.append(mosar_id)
        else:
            external_ids[rid] += 1
        title = by_journal.get(rid)
        records.append(build_record(
            title, themes_by_journal.get(rid, []) if title is not None else [],
            data, mosar_id=mosar_id, mirabel_id=rid,
        ))

    records.sort(key=proximity_sort_key)
    cluster_ids = set(by_journal)
    aligned_ids = set(external_ids)
    matched_ids = sorted(cluster_ids & aligned_ids)
    report = {
        "generated_at": generated_at.isoformat(timespec="seconds"),
        "cluster_id": cluster_id,
        "mirabel_active_titles": len(titles),
        "mirabel_unique_reviews": len(cluster_ids),
        "mosar_source": mosar_source,
        "mosar_ids": len(mosar),
        "published_count": len(records),
        "mosar_with_mirabel_id_count": sum(external_ids.values()),
        "mosar_without_mirabel_ids": sorted(missing_ids),
        "unmatched_mosar": [
            {key: record[key] for key in ("mosar_id", "title", "mirabel_id", "mirabel_status")}
            for record in records if record["mirabel_status"] != "matched"
        ],
        "matched_ids": matched_ids,
        "matched_count": sum(external_ids[rid] for rid in matched_ids),
        "mirabel_without_mosar_count": len(cluster_ids - aligned_ids),
        "mirabel_without_mosar_ids": sorted(cluster_ids - aligned_ids),
        "mosar_outside_cluster_ids": sorted(aligned_ids - cluster_ids),
        "duplicate_mosar_mirabel_ids": sorted(rid for rid, count in external_ids.items() if count > 1),
        "duplicate_active_title_review_ids": sorted(rid for rid, count in duplicate_active_titles.items() if count > 1),
    }
    return records, report
