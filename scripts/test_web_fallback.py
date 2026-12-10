import unittest
from datetime import date
from web_fallback import parse_tables, consensus
class WebFallbackTests(unittest.TestCase):
    def test_parse(self):
        h='<table><tr><td>115000001</td><td>2026-01-01</td><td>01 02 03 04 05</td></tr></table>'
        self.assertEqual(parse_tables("daily539",h)["115000001"]["numbers"],[1,2,3,4,5])
    def test_special(self):
        h='<table><tr><td>115000001</td><td>2026-01-01</td><td>01 02 03 04 05 06</td><td>07</td></tr></table>'
        self.assertEqual(parse_tables("lotto649",h)["115000001"]["special"],7)
        self.assertEqual(parse_tables("superlotto638",h)["115000001"]["second_zone"],7)
    def test_reject(self):
        with self.assertRaises(ValueError): parse_tables("daily539","<html>Forbidden</html>")
    def test_consensus(self):
        a={"period":"115000001","date":"2026-01-01","numbers":[1,2,3,4,5]}
        b={"period":"115000002","date":"2026-01-02","numbers":[2,3,4,5,6]}
        old={a["period"]:a}; fresh={**old,b["period"]:b}
        self.assertEqual(consensus("daily539",fresh,fresh,old,date(2026,1,3)),[b])
        with self.assertRaises(ValueError): consensus("daily539",fresh,old,old,date(2026,1,3))
        with self.assertRaises(ValueError): consensus("daily539",{b["period"]:b},fresh,old,date(2026,1,3))
        with self.assertRaises(ValueError): consensus("daily539",fresh,fresh,old,date(2026,1,1))
