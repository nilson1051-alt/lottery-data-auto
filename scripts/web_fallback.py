"""Fail-closed HTML table adapters. No authentication, proxies or anti-bot bypass."""
import re
from datetime import date
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.robotparser import RobotFileParser
from urllib.parse import urlsplit
from import_official_history import validate

UA = "lottery-data-auto/2.6.1"
class Table(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows=[]; self.row=None; self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=="tr": self.row=[]
        elif tag in ("td","th") and self.row is not None: self.cell=[]
    def handle_data(self,data):
        if self.cell is not None: self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ("td","th") and self.cell is not None:
            self.row.append(" ".join(self.cell).strip()); self.cell=None
        elif tag=="tr" and self.row is not None:
            self.rows.append(self.row); self.row=None

def parse_tables(game,html):
    p=Table(); p.feed(html)
    out={}
    n=5 if game=="daily539" else 6
    for cells in p.rows:
        if len(cells)<3: continue
        period=re.fullmatch(r"(?:第\s*)?(\d{9})(?:\s*期)?(?:\s*最新)?",cells[0])
        day=re.match(r"^(\d{4}-\d{2}-\d{2})(?:\s|[（(]|$)",cells[1])
        if not period or not day: continue
        need=n+(game!="daily539")
        nums=[]
        for c in cells[2:]:
            if not re.fullmatch(r"\d{1,2}(?:\s+\d{1,2})*",c): break
            nums.extend(map(int,c.split()))
            if len(nums)>=need: break
        if len(nums)!=need: raise ValueError("unexpected number layout")
        row={"period":period[1],"date":day[1]}
        if game=="superlotto638": row.update(first_zone=sorted(nums[:n]),second_zone=nums[n])
        else:
            row["numbers"]=sorted(nums[:n])
            if game=="lotto649": row["special"]=nums[n]
        validate(game,row)
        if row["period"] in out: raise ValueError("duplicate HTML period")
        out[row["period"]]=row
    if not out: raise ValueError("no recognized historical rows")
    return out

def consensus(game, first, second, old, today):
    """Two sources must agree on every candidate; no silent intersection gaps."""
    last=max(old)
    candidate={p:r for p,r in first.items() if p>last}
    other={p:r for p,r in second.items() if p>last}
    if candidate!=other: raise ValueError("source disagreement or missing period")
    for source in (first,second):
        overlap=set(source)&set(old)
        if not overlap: raise ValueError("no stored overlap")
        if any(source[p]!=old[p] for p in overlap): raise ValueError("stored overlap conflict")
    for p,r in candidate.items():
        validate(game,r)
        if date.fromisoformat(r["date"])>today: raise ValueError("future result")
    return sorted(candidate.values(),key=lambda r:r["period"])

def fetch_html(url, browser=False):
    u=urlsplit(url)
    if u.scheme!="https": raise ValueError("HTTPS required")
    robots=RobotFileParser()
    robots.set_url(f"https://{u.netloc}/robots.txt")
    try:
        with urlopen(Request(robots.url,headers={"User-Agent":UA}),timeout=15) as r:
            robots.parse(r.read(100000).decode("utf-8").splitlines())
    except HTTPError as e:
        if e.code!=404: raise
        robots.parse([])
    if not robots.can_fetch(UA,url): raise PermissionError("robots.txt disallows automated access")
    if browser:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b=pw.chromium.launch()
            try:
                page=b.new_page(user_agent=UA)
                response=page.goto(url,wait_until="domcontentloaded",timeout=30000)
                if not response or response.status>=400: raise ValueError("browser HTTP failure")
                page.locator("table tr").first.wait_for(timeout=15000)
                return page.content()
            finally: b.close()
    with urlopen(Request(url,headers={"User-Agent":UA}),timeout=30) as r:
        raw=r.read(5_000_001)
        if len(raw)>5_000_000: raise ValueError("page too large")
        return raw.decode(r.headers.get_content_charset() or "utf-8")

def load(game,url):
    # Only render accessible but dynamically populated pages, never retry HTTP denial via browser.
    html=fetch_html(url)
    try: return parse_tables(game,html)
    except ValueError: return parse_tables(game,fetch_html(url,browser=True))

SOURCE_A={"daily539":"daily539","lotto649":"lotto649","superlotto638":"super638"}
SOURCE_B={"daily539":"539","lotto649":"big","superlotto638":"super"}

def recover(game,old,today,due):
    # Source A is partitioned by calendar year. Use the last stored draw
    # for overlap and the due date for catch-up, not the runner's wall-clock year.
    # January 1 before the first draw needs only the previous year's page.
    if not old: raise ValueError("missing stored history")
    last_date=max(date.fromisoformat(r["date"]) for r in old.values())
    if last_date>today or due>today: raise ValueError("future recovery date")
    end_year=max(last_date.year,due.year)
    if end_year-last_date.year>3: raise ValueError("web recovery exceeds bounded year span")
    urls=[f"https://lotto.novice.tw/game/{SOURCE_A[game]}?y={year}"
          for year in range(last_date.year,end_year+1)]
    urls.append(f"https://top-lottery.com/history/{SOURCE_B[game]}")
    first={}
    for url in urls[:-1]:
        for period,row in load(game,url).items():
            if period in first and first[period]!=row:
                raise ValueError("conflicting period across Source A year pages")
            first[period]=row
    second=load(game,urls[-1])
    rows=consensus(game,first,second,old,today)
    merged=sorted([*old.values(),*rows],key=lambda r:r["period"])
    if date.fromisoformat(merged[-1]["date"])<due:
        raise ValueError("web sources stale")
    for a,b in zip(merged,merged[1:]):
        p,q=a["period"],b["period"]
        if not (int(q)==int(p)+1 if p[:3]==q[:3] else int(q[:3])==int(p[:3])+1 and int(q[3:])==1):
            raise ValueError("web recovery gap")
        if a["date"]>=b["date"]: raise ValueError("nonchronological recovery")
    return merged,len(rows),len(set(first)&set(second)&set(old)),urls
