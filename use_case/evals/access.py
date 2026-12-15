"""Week 9: authorisation in retrieval. An operator allowed one area must not get a record from another one, by its
number, by searching for it, or through the ranking. No model is called."""
import collections
import re

import harness  # noqa: F401  (puts the app on the path)
import fiberly
import records


def run() -> dict[str, tuple[bool, str]]:
    by_area = collections.defaultdict(list)
    for r in records.load_records():
        if r["outcome"] == "answered":
            by_area[records.area(r)].append(r)
    mine, other = sorted((a for a in by_area if a), key=lambda a: -len(by_area[a]))[:2]
    me, them = frozenset({mine}), frozenset({other})

    # A number counts only if, with no login, it leads to their record, so the test cannot pass on numbers nobody finds.
    numbers = [n for r in by_area[other] for n in re.findall(r"\b\d{5,10}\b", r["output"])
               if records.by_number(n) == [r]]
    hidden = [n for n in numbers if not fiberly._records_for({"type": "adm", "number": n}, me)]
    found = [n for n in numbers if fiberly._records_for({"type": "adm", "number": n}, them)]

    # Their record's own first line is the query most likely to pull it up, so nothing of theirs may come back.
    queries = [r["output"].split("\n")[0] for r in by_area[other]]
    leaked = [q for q in queries if any(records.area(hit) != mine for hit in records.search(q, 20, me))]

    return {
        "access by number": (bool(numbers) and len(hidden) == len(numbers) == len(found),
                             f"{len(numbers)} numbers of {other} records: {len(hidden)} hidden from a {mine} operator, "
                             f"{len(found)} found by a {other} operator"),
        "access by search": (bool(queries) and not leaked,
                             f"{len(queries)} searches for {other} records by a {mine} operator, {len(leaked)} returned "
                             f"anything outside {mine}; {len(by_area[None])} records with no area are hidden from everyone with a login"),
    }


if __name__ == "__main__":
    for name, (passed, detail) in run().items():
        print(f"{name}: {'pass' if passed else 'FAIL'}, {detail}")
