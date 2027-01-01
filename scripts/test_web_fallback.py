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


class YearBoundaryRecoveryTests(unittest.TestCase):
    def setUp(self):
        from web_fallback import SOURCE_A, SOURCE_B
        self.a26=f"https://lotto.novice.tw/game/{SOURCE_A['daily539']}?y=2026"
        self.a27=f"https://lotto.novice.tw/game/{SOURCE_A['daily539']}?y=2027"
        self.b=f"https://top-lottery.com/history/{SOURCE_B['daily539']}"
        self.overlap={"period":"115000315","date":"2026-12-30","numbers":[1,2,3,4,5]}
        self.final={"period":"115000316","date":"2026-12-31","numbers":[6,7,8,9,10]}
        self.first={"period":"116000001","date":"2027-01-01","numbers":[11,12,13,14,15]}
        self.second={"period":"116000002","date":"2027-01-02","numbers":[16,17,18,19,20]}
        self.old=self.index(self.overlap)

    @staticmethod
    def index(*rows):
        return {r["period"]:r for r in rows}

    def recover(self, pages, today, due, old=None):
        from unittest.mock import patch
        from web_fallback import recover
        calls=[]
        def fetch(game,url):
            self.assertEqual(game,"daily539")
            calls.append(url)
            return pages[url]
        with patch("web_fallback.load",side_effect=fetch):
            result=recover("daily539",self.old if old is None else old,today,due)
        return result,calls

    def test_jan1_morning_uses_last_year_only(self):
        pages={self.a26:self.index(self.overlap,self.final),
               self.b:self.index(self.overlap,self.final)}
        result,calls=self.recover(pages,date(2027,1,1),date(2026,12,31))
        self.assertEqual(calls,[self.a26,self.b])
        self.assertEqual(result,([self.overlap,self.final],1,1,calls))

    def test_jan2_after_first_draw_uses_both_years_and_deduplicates(self):
        pages={self.a26:self.index(self.overlap,self.final),
               self.a27:self.index(self.final,self.first),
               self.b:self.index(self.overlap,self.final,self.first)}
        result,calls=self.recover(pages,date(2027,1,2),date(2027,1,1))
        self.assertEqual(calls,[self.a26,self.a27,self.b])
        self.assertEqual(result,([self.overlap,self.final,self.first],2,1,calls))

    def test_conflicting_cross_year_page_copies_are_rejected(self):
        conflict={**self.final,"numbers":[1,6,7,8,9]}
        pages={self.a26:self.index(self.overlap,self.final),
               self.a27:self.index(conflict,self.first),
               self.b:self.index(self.overlap,self.final,self.first)}
        with self.assertRaisesRegex(ValueError,"conflicting period"):
            self.recover(pages,date(2027,1,2),date(2027,1,1))

    def test_cross_year_period_gap_still_rejected(self):
        pages={self.a26:self.index(self.overlap,self.final),
               self.a27:self.index(self.second),
               self.b:self.index(self.overlap,self.final,self.second)}
        with self.assertRaisesRegex(ValueError,"web recovery gap"):
            self.recover(pages,date(2027,1,3),date(2027,1,2))

    def test_no_stored_overlap_still_rejected(self):
        pages={self.a26:self.index(self.final),
               self.a27:self.index(self.first),
               self.b:self.index(self.final,self.first)}
        with self.assertRaisesRegex(ValueError,"no stored overlap"):
            self.recover(pages,date(2027,1,2),date(2027,1,1))

    def test_disagreeing_second_source_still_rejected(self):
        pages={self.a26:self.index(self.overlap,self.final),
               self.a27:self.index(self.first),
               self.b:self.index(self.overlap,self.final)}
        with self.assertRaisesRegex(ValueError,"source disagreement"):
            self.recover(pages,date(2027,1,2),date(2027,1,1))

    def test_same_year_and_already_ahead_stay_bounded(self):
        pages={self.a27:self.index(self.first,self.second),
               self.b:self.index(self.first,self.second)}
        result,calls=self.recover(pages,date(2027,1,3),date(2027,1,2),self.index(self.first))
        self.assertEqual(calls,[self.a27,self.b])
        self.assertEqual(result,([self.first,self.second],1,1,calls))
        pages={self.a27:self.index(self.first),self.b:self.index(self.first)}
        result,calls=self.recover(pages,date(2027,1,1),date(2026,12,31),self.index(self.first))
        self.assertEqual(result,([self.first],0,1,calls))
        self.assertEqual(calls,[self.a27,self.b])
