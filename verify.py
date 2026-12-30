"""Validate the archived scan against source bytes and Python's tokenizer."""
import csv
import hashlib
import io
import sqlite3
import sysconfig
import tokenize
from pathlib import Path
from argparse import ArgumentParser
from study import SUMMARY


def check(ok, info):
    if not ok:
        raise ValueError(info)


def verify(out, root):
    db = sqlite3.connect((out/"qwerty.sqlite").resolve().as_uri()+"?mode=ro", uri=True)
    try:
        check(db.execute("PRAGMA integrity_check").fetchone()==("ok",), "sqlite")
        check(not db.execute("PRAGMA foreign_key_check").fetchall(), "foreign keys")
        files = db.execute("SELECT * FROM files ORDER BY path").fetchall()
        check(files, "empty sample")
        expected = {path.relative_to(root).as_posix() for pkg in {r[1] for r in files}
                    for path in (root/pkg).rglob("*.py")}
        check(expected == {r[0] for r in files}, "file list mismatch")
        total = 0
        for path, _, digest, error in files:
            data = (root/path).read_bytes()
            check(not error and hashlib.sha256(data).hexdigest()==digest, path)
            lines = [t.start[0] for t in tokenize.tokenize(io.BytesIO(data).readline)
                     if t.type==tokenize.NAME and t.string=="except"]
            actual = [r[0] for r in db.execute(
                "SELECT line FROM handlers WHERE path=? ORDER BY line",(path,))]
            check(lines == actual, path+" handler positions")
            total += len(lines)
        for name,sql in [("summary",SUMMARY),("handlers","SELECT * FROM handlers ORDER BY path,line"),
                         ("files","SELECT * FROM files ORDER BY path")]:
            cur = db.execute(sql)
            rows = [[c[0] for c in cur.description]]
            rows.extend(["" if v is None else str(v) for v in row] for row in cur)
            with (out/(name+".csv")).open(encoding="utf-8-sig",newline="") as f:
                check(list(csv.reader(f))==rows,name)
        print(f"OK: {len(files)} files, {total} except positions, 3 CSV exports")
    finally:
        db.close()


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path(sysconfig.get_path("stdlib")))
    p.add_argument("--out",type=Path,default=Path("results"))
    args = p.parse_args()
    verify(args.out,args.root)
