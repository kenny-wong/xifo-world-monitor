"""Each shared page module finds in its own file (me-own.js, nms-own.js, ...) every name it asks for. No server, database,
game, screen or Node.

    python tests/test_world_monitor_own_names.py
"""
import glob
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "world_monitor")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def exported(text):
    names = set(re.findall(r"^export (?:async )?(?:const|let|function|class) (\w+)", text, re.M))
    for group in re.findall(r"^export \{([^}]*)\}", text, re.M):
        names |= {part.split(" as ")[-1].strip() for part in group.split(",") if part.strip()}
    return names


class OwnNames(unittest.TestCase):
    def test_every_name_is_there(self):
        seen = 0
        for path in glob.glob(os.path.join(PAGE, "*.js")):
            text = read(path)
            code = re.sub(r"^\s*//.*$", "", text, flags=re.M)
            for as_name, own in re.findall(r"^import \* as (\w+) from '\./([\w-]+-own\.js)'", text, re.M):
                used = set(re.findall(r"(?<![\w.])%s\.(\w+)" % as_name, code)) - {"js"}
                has = exported(read(os.path.join(PAGE, own)))
                with self.subTest(os.path.basename(path)):
                    self.assertTrue(used)
                    self.assertEqual(sorted(used - has), [], "%s asks %s for names it does not have" % (os.path.basename(path), own))
                seen += 1
        self.assertTrue(seen, "no module with an own file was found")


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
