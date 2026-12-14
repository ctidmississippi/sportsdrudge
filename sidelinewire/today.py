"""Today's slate: one card per game, built from ESPN's public scoreboard feed."""
import json, html, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor

E = lambda s: html.escape(str(s if s is not None else ""), quote=True)
CT = ZoneInfo("America/Chicago")
BASE = "https://site.api.espn.com/apis/site/v2/sports/"

# (heading, path, extra query, only-notable?)
LEAGUES = [
    ("NFL", "football/nfl", "", False),
    ("College Football", "football/college-football", "&groups=80&limit=100", False),
    ("NBA", "basketball/nba", "", False),
    ("College Hoops, Men", "basketball/mens-college-basketball", "&groups=50&limit=200", True),
    ("College Hoops, Women", "basketball/womens-college-basketball", "&groups=50&limit=200", True),
    ("NHL", "hockey/nhl", "", False),
    ("MLB", "baseball/mlb", "", False),
    ("WNBA", "basketball/wnba", "", False),
    ("Premier League", "soccer/eng.1", "", False),
    ("Champions League", "soccer/uefa.champions", "", False),
    ("La Liga", "soccer/esp.1", "", False),
    ("Bundesliga", "soccer/ger.1", "", False),
    ("Serie A", "soccer/ita.1", "", False),
    ("MLS", "soccer/usa.1", "", False),
]

def get(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 BigBoard"})
        return json.load(urllib.request.urlopen(req, timeout=20))
    except Exception:
        return None

def rank(c):
    r = (c.get("curatedRank") or {}).get("current")
    return r if isinstance(r, int) and 0 < r < 99 else None

def team_line(c):
    t = c.get("team", {})
    r = rank(c)
    rec = next((x.get("summary") for x in c.get("records", []) if x.get("type") == "total" or x.get("name") == "overall"), "")
    if not rec and c.get("records"): rec = c["records"][0].get("summary", "")
    name = t.get("displayName") or t.get("name") or "TBD"
    return r, name, rec

def leaders(c):
    out = []
    for l in (c.get("leaders") or [])[:3]:
        top = (l.get("leaders") or [{}])[0]
        a = (top.get("athlete") or {}).get("shortName") or (top.get("athlete") or {}).get("displayName")
        v = top.get("displayValue")
        lab = l.get("shortDisplayName") or l.get("displayName") or ""
        line = f"{a} {v} {lab}".strip()
        if a and v and line not in out: out.append(line)
    return out

def probable(c):
    p = (c.get("probables") or [{}])[0]
    a = (p.get("athlete") or {}).get("shortName")
    st = (p.get("statistics") or [{}])[0].get("displayValue", "") if isinstance(p.get("statistics"), list) else ""
    return f"{a} ({p.get('displayValue') or st})".replace(" ()", "") if a else ""

def injuries(c):
    inj = c.get("injuries") or []
    out = []
    for x in inj[:4]:
        a = (x.get("athlete") or {}).get("shortName") or ""
        st = (x.get("status") or "")
        if a and st: out.append(f"{a} ({st.lower()})")
    return out

DFO_RAW = {"html": ""}

def dfo_goalies():
    """Starting goalies from Daily Faceoff: {team name lowercased: (goalie, status)}."""
    out = {}
    try:
        req = urllib.request.Request("https://www.dailyfaceoff.com/starting-goalies", headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36", "Accept": "text/html"})
        page = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
    except Exception as ex:
        DFO_RAW["html"] = f"fetch failed: {ex}"
        return out
    DFO_RAW["html"] = page[:400000]
    import re
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    if not m: return out
    try: data = json.loads(m.group(1))
    except Exception: return out
    def walk(o):
        if isinstance(o, dict):
            if "homeGoalieName" in o and "awayGoalieName" in o: yield o
            for v in o.values(): yield from walk(v)
        elif isinstance(o, list):
            for v in o: yield from walk(v)
    for g in walk(data):
        for side in ("home", "away"):
            team = (g.get(side + "TeamName") or "").lower().strip()
            nm = g.get(side + "GoalieName")
            if team and nm:
                out[team] = (nm, g.get(side + "NewsStrengthName") or "")
    return out

def goalie_for(dfo, team_name):
    t = (team_name or "").lower()
    for k, v in dfo.items():
        if k and (k in t or t in k or k.split()[-1] == t.split()[-1]): return v
    return None

def inj_map(path):
    j = get(f"{BASE}{path}/injuries") or {}
    out = {}
    for t in j.get("injuries") or []:
        tid = str(t.get("id", ""))
        rows = []
        for x in t.get("injuries") or []:
            a = (x.get("athlete") or {})
            nm = a.get("shortName") or a.get("displayName")
            st = x.get("status") or (x.get("type") or {}).get("description") or ""
            if nm and st: rows.append((0 if st.lower().startswith("out") else 1, nm, st))
        rows.sort(key=lambda r: r[0])
        out[tid] = [f"{n} ({s.lower()})" for _, n, s in rows[:5]]
    return out

def card(ev, notable, inj=None, plabel="Probable starters", dfo=None, lg="", q=""):
    comp = (ev.get("competitions") or [{}])[0]
    cs = comp.get("competitors") or []
    home = next((c for c in cs if c.get("homeAway") == "home"), cs[0] if cs else None)
    away = next((c for c in cs if c.get("homeAway") == "away"), cs[1] if len(cs) > 1 else None)
    if not home or not away: return None
    ra, na, reca = team_line(away); rh, nh, rech = team_line(home)
    if notable and not (ra or rh): return None
    st = (ev.get("status") or {}).get("type") or {}
    state = st.get("state")
    try:
        dt = datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).astimezone(CT)
        when = dt.strftime("%-I:%M %p CT")
    except Exception:
        dt, when = None, ""
    if state == "in": status = f'<b class="live">LIVE</b> {E(st.get("shortDetail", ""))}'
    elif state == "post": status = f'Final{" (" + E(st.get("shortDetail")) + ")" if "OT" in (st.get("shortDetail") or "") else ""}'
    else: status = E(when)
    status = f'<span class="gst">{status}</span>'
    def side(c, r, n, rec):
        sc = f'<span class="sc">{E(c.get("score")) if state in ("in", "post") and c.get("score") not in (None, "") else ""}</span>'
        rk = f'<i>{r}</i> ' if r else ""
        return f'<div class="tm"><span>{rk}{E(n)} <small>{E(rec)}</small></span>{sc}</div>'
    bc = ", ".join(sorted({n for b in (comp.get("broadcasts") or []) for n in (b.get("names") or [])})) or ", ".join(
        (g.get("media") or {}).get("shortName", "") for g in (comp.get("geoBroadcasts") or [])[:2] if (g.get("media") or {}).get("shortName"))
    venue = (comp.get("venue") or {}).get("fullName", "")
    meta = " · ".join(x for x in [status, E(bc), E(venue)] if x)
    rows = []
    pa, ph = probable(away), probable(home)
    if dfo:
        ga, gh = goalie_for(dfo, na), goalie_for(dfo, nh)
        if ga: pa = f"{ga[0]}{' (' + ga[1].lower() + ')' if ga[1] else ''}"
        if gh: ph = f"{gh[0]}{' (' + gh[1].lower() + ')' if gh[1] else ''}"
    sa = (away.get("team") or {}).get("shortDisplayName") or na.split()[-1]
    sh = (home.get("team") or {}).get("shortDisplayName") or nh.split()[-1]
    if pa or ph: rows.append((plabel, f"{E(sa)}: {E(pa) or 'TBD'}<br>{E(sh)}: {E(ph) or 'TBD'}"))
    la, lh = leaders(away), leaders(home)
    if la or lh:
        rows.append(("Leaders", f'{E(sa)}: {E("; ".join(la)) or "n/a"}<br>{E(sh)}: {E("; ".join(lh)) or "n/a"}'))
    ia = (inj or {}).get(str(away.get('team', {}).get('id', '')), []) or injuries(away)
    ih = (inj or {}).get(str(home.get('team', {}).get('id', '')), []) or injuries(home)
    if ia or ih:
        rows.append(("Injuries", f'{E(sa)}: {E(", ".join(ia)) or "none listed"}<br>{E(sh)}: {E(", ".join(ih)) or "none listed"}'))
    note = "; ".join(n.get("headline", "") for n in (comp.get("notes") or []) if n.get("headline"))
    if note: rows.append(("Note", E(note)))
    link = next((l.get("href") for l in (ev.get("links") or []) if "summary" in (l.get("rel") or []) or "boxscore" in (l.get("rel") or [])), "") or ""
    extra = "".join(f'<div class="gr"><b>{k}</b><span>{v}</span></div>' for k, v in rows)
    more = f'<a class="gl" href="{E(link)}" rel="noopener">Game page: ESPN</a>' if link else ""
    return (dt or datetime.max.replace(tzinfo=CT), f'<div class="game" data-ev="{E(ev.get("id", ""))}" data-lg="{E(lg)}" data-q="{E(q)}">{side(away, ra, na, reca)}{side(home, rh, nh, rech)}<div class="gm">{meta}</div>{extra}{more}</div>')

def build(now):
    d = now.astimezone(CT)
    datestr = d.strftime("%Y%m%d")
    def one(l):
        head, path, q, notable = l
        j = get(f"{BASE}{path}/scoreboard?dates={datestr}{q}")
        evs = (j or {}).get("events") or []
        inj = inj_map(path) if path.split("/")[1] in ("nba", "nhl", "nfl", "mlb", "wnba") else {}
        plabel = {"mlb": "Probable pitchers", "nhl": "Projected goalies"}.get(path.split("/")[1], "Probable starters")
        cards = []
        for e in evs:
            try:
                c_ = card(e, notable, inj, plabel, dfo if path.endswith('/nhl') else None, path, q)
                if c_: cards.append(c_)
            except Exception as ex_:
                print("today card skipped:", head, ex_)
        cards.sort(key=lambda x: x[0])
        return head, cards, len(evs), j is not None
    dfo = dfo_goalies()
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(one, LEAGUES))
    return res

CSS = """.slate h3{font:600 12px 'Inter',sans-serif;letter-spacing:.08em;text-transform:uppercase;border-bottom:2px solid var(--ink);padding-bottom:4px;margin:22px 0 10px}
.slate .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:12px}
.game{border:1px solid var(--rule);padding:10px 12px;font:14px/1.35 'Inter',sans-serif}
.game .tm{display:flex;justify-content:space-between;gap:8px;font-weight:600}.game .tm small{font-weight:400;color:var(--mute)}
.game .tm i{font-style:normal;font-size:11px;color:var(--mute)}.game .sc{font-variant-numeric:tabular-nums}
.game .gm{font-size:12px;color:var(--mute);margin:5px 0}.game .gr{font-size:12.5px;margin-top:5px}.game .gr b{display:block;font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--mute);font-weight:600}
.game .gl{display:inline-block;margin-top:6px;font-size:12px}.live{color:#b3261e}.slate .none{color:var(--mute);font-size:13px}
.slate .more{font-size:12px;color:var(--mute);margin-top:6px}"""

def render(pages, cfg, stats, now, css, js, res):
    parts = []
    total = 0
    for head, cards, nev, ok in res:
        if not cards: continue
        total += len(cards)
        hidden = nev - len(cards)
        more = f'<div class="more">Showing games with a ranked team. {hidden} other games today are on the <a href="scores.html">Scores</a> page.</div>' if hidden > 0 and head.startswith("College Hoops") else ""
        parts.append(f'<h3>{E(head)}</h3><div class="grid">{"".join(c[1] for c in cards)}</div>{more}')
    day = now.astimezone(CT).strftime("%A, %B %-d")
    built = now.astimezone(CT).strftime("%-I:%M %p CT")
    live_js = """<script>(function(){
var B="https://site.api.espn.com/apis/site/v2/sports/",cards=document.querySelectorAll(".game[data-ev]"),asof=document.getElementById("slate-asof");
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c];});}
function ymd(){var p={};new Intl.DateTimeFormat("en-US",{timeZone:"America/Chicago",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date()).forEach(function(x){p[x.type]=x.value;});return p.year+p.month+p.day;}
function load(){var lgs={};cards.forEach(function(c){lgs[c.dataset.lg+"|"+c.dataset.q]=1;});
Promise.all(Object.keys(lgs).map(function(k){var a=k.split("|");return fetch(B+a[0]+"/scoreboard?dates="+ymd()+a[1]).then(function(r){return r.json();}).then(function(j){(j.events||[]).forEach(function(ev){
var el=document.querySelector('.game[data-ev="'+ev.id+'"][data-lg="'+a[0]+'"]');if(!el)return;var t=(ev.status&&ev.status.type)||{},c=(ev.competitions||[{}])[0],cs=c.competitors||[];
var h=cs.filter(function(x){return x.homeAway==="home";})[0],aw=cs.filter(function(x){return x.homeAway==="away";})[0],sc=el.querySelectorAll(".tm .sc");
if((t.state==="in"||t.state==="post")&&h&&aw&&sc.length===2){sc[0].textContent=aw.score;sc[1].textContent=h.score;}
var st=el.querySelector(".gst");if(!st)return;if(t.state==="in")st.innerHTML='<b class="live">LIVE</b> '+esc(t.shortDetail||"");else if(t.state==="post")st.textContent="Final"+(/OT/.test(t.shortDetail||"")?" ("+t.shortDetail+")":"");});}).catch(function(){});}))
.then(function(){if(asof)asof.textContent="Scores updated "+new Date().toLocaleTimeString("en-US",{timeZone:"America/Chicago",hour:"numeric",minute:"2-digit"})+" CT and refresh every minute.";});}
if(cards.length){load();setInterval(load,60000);}})();</script>"""
    body = f'<style>{CSS}</style><article class="slate"><h2 class="pagehead">Today: {E(day)}</h2><p class="more" id="slate-asof">Scores as of {E(built)}.</p>' + (
        "".join(parts) if parts else '<p class="none">No games found for today. The next update lands within the hour.</p>'
    ) + '<p class="more">Times are Central. Matchups, records, leaders and injuries come from ESPN\'s public scoreboard feed and can lag the teams\' own reports.</p></article>' + live_js
    return pages.shell(cfg, body, now, stats, js, css, "today", title="Today")
