import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from study import scan, qwerty, SUMMARY
from verify import verify


def one(header, body="pass"):
    return scan(f"try: f()\nexcept{header}: {body}")[0]


class Rules(unittest.TestCase):
    def test_bare(self):
        self.assertEqual(one("")["kind"], "bare")

    def test_tuple(self):
        self.assertEqual(one(" (KeyError, builtins.Exception) as e")["broad"], 1)

    def test_priority(self):
        self.assertEqual(one(" (Exception, BaseException)")["kind"], "base")

    def test_other(self):
        self.assertFalse(one(" pkg.Exception")["broad"])

    def test_dynamic(self):
        self.assertEqual(one(" types()")["kind"], "dynamic")

    def test_star(self):
        self.assertEqual(one("* ValueError")["star"], 1)

    def test_mixed(self):
        self.assertFalse(one(" Exception","pass; log()")["pass_only"])

    def test_comment(self):
        self.assertTrue(one(" IndexError","pass # ignore")["pass_only"])

    def test_raise(self):
        self.assertEqual(one(" KeyError as e","raise RuntimeError from e")["raise_lines"],"2")

    def test_scope(self):
        rows = scan("""class A:
 async def f(self):
  try: work()
  except:
   def g():
    raise
   class B:
    raise
""")
        self.assertEqual(rows[0]["scope"], "A.f")
        self.assertFalse(rows[0]["has_raise"])

    def test_nested(self):
        rows = scan("""try: a()
except* Exception:
 try: b()
 except: raise
""")
        self.assertEqual([(r["star"],r["has_raise"]) for r in rows],[(1,0),(0,1)])

    def test_conditional(self):
        self.assertTrue(one(" Exception","\n if flag: raise")["has_raise"])

    def test_invalid(self):
        with self.assertRaises(SyntaxError):
            scan("try:")

    def test_text(self):
        self.assertEqual(scan("'except: pass' # except: raise"),[])


class Storage(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root/"pkg").mkdir()
        self.src = self.root/"pkg"/"a.py"
        self.src.write_bytes(b"# coding: latin-1\n# \xe9\nx=1\n")
        self.store = qwerty(self.root/"data")
        self.addCleanup(self.store.db.close)

    def test_zero(self):
        self.store.build(self.root,["pkg"])
        row = self.store.db.execute(SUMMARY).fetchone()
        self.assertEqual(row[1:3],(1,0))
        self.assertIsNone(row[-1])

    def test_error(self):
        (self.root/"pkg"/"bad.py").write_bytes(b"try:")
        self.store.build(self.root,["pkg"])
        self.assertEqual(self.store.export(),1)
        self.assertEqual(self.store.db.execute(SUMMARY).fetchone()[1],1)

    def test_rollback(self):
        self.store.build(self.root,["pkg"])
        with self.assertRaises(ValueError):
            self.store.build(self.root,["zzz"])
        self.assertEqual(self.store.db.execute("select count(*) from files").fetchone()[0],1)

    def test_repeat_and_verify(self):
        self.src.write_bytes(b"try: a()\nexcept: pass")
        for _ in range(2):
            self.store.build(self.root,["pkg"])
        self.store.export()
        verify(self.store.out,self.root)
        self.src.write_bytes(b"x=2")
        with self.assertRaises(ValueError):
            verify(self.store.out,self.root)


if __name__ == "__main__":
    unittest.main()
