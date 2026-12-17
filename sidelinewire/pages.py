"""Page templates for Pregame Notes (index + per-sport pages). Standard library only."""
import html, json, re
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
CT_ZONE = ZoneInfo("America/Chicago")

E = html.escape
OFFSET = -6

# Outlets that publish the same wire/syndicated copy count as ONE voice.
FAMILIES = [
    ("ap", r"^(ap|ap news|associated press)$"), ("reuters", r"reuters"), ("afp", r"^afp"), ("cp", r"canadian press"),
    ("gannett", r"usa today|detroit free press|indystar|cincinnati enquirer|arizona republic|tennessean|milwaukee journal|knoxville news|austin american|florida today|fl times-union|democrat and chronicle|palm beach post|press democrat|des moines register|courier journal|commercial appeal|clarion ledger|desert sun|tallahassee"),
    ("mcclatchy", r"charlotte observer|kansas city star|miami herald|fort worth star|sacramento bee|news (&|&amp;|and) observer|sun herald|lexington herald|bradenton|island packet|idaho statesman|fresno bee|modesto bee|ledger-enquirer|centre daily"),
    ("tribune", r"chicago tribune|baltimore sun|hartford courant|orlando sentinel|sun sentinel|daily press|morning call|daily news"),
    ("advance", r"cleveland\.com|nj\.com|syracuse\.com|nola\.com|^al\.com|masslive|mlive|oregonlive|pennlive|silive|gulflive"),
    ("hearst", r"houston chronicle|san francisco chronicle|sf chronicle|express-news|connecticut post|times union"),
    ("espn", r"^espn"), ("cbs", r"^cbs"), ("fox", r"^fox"), ("nbc", r"^nbc"), ("yahoo", r"^yahoo"),
    ("athletic", r"athletic|new york times|nytimes"), ("si", r"sports illustrated|^si$|^si\.com"),
]
def fam(source):
    s = (source or "").lower().strip()
    for k, p in FAMILIES:
        if re.search(p, s): return k
    return s

SPORT_LABEL = {"nfl": "NFL", "cfb": "College Football", "nba": "NBA", "cbb": "College Hoops", "nhl": "NHL",
               "mlb": "MLB", "soccer": "Soccer", "other": "Other Sports", "media": "Sports Business"}
NICHE_LABEL = {"track": "Track & Field", "swim": "Swimming", "gym": "Gymnastics", "cycling": "Cycling", "rugby": "Rugby",
               "cricket": "Cricket", "mma": "MMA & Boxing", "olympics": "Olympics", "volleyball": "Volleyball",
               "motor": "Motorsports", "tennis": "Tennis", "golf": "Golf", "winter": "Winter Sports", "wrestle": "Pro Wrestling", "darts": "Darts", "college": "College Sports"}
NAV = [("NFL", "nfl"), ("College Football", "cfb"), ("NBA", "nba"), ("College Hoops", "cbb"), ("MLB", "mlb"),
       ("NHL", "nhl"), ("Soccer", "soccer"), ("Golf", "golf"), ("Tennis", "tennis"), ("Motorsports", "motor"), ("Women's", "women"), ("Today", "today"), ("Business", "business"), ("More", "more")]
PAGE_TITLES = {k: n for n, k in NAV}
CLOCKS_L = [("LA", "America/Los_Angeles"), ("CHI", "America/Chicago"), ("NYC", "America/New_York"), ("LON", "Europe/London")]
CLOCKS_R = [("PAR", "Europe/Paris"), ("MOW", "Europe/Moscow"), ("TYO", "Asia/Tokyo"), ("MEL", "Australia/Melbourne")]

CLOCK_JS = """(function(){
  var C=%s;
  function parts(tz){var h=0,m=0;new Intl.DateTimeFormat("en-US",{timeZone:tz,hour:"numeric",minute:"numeric",hour12:false}).formatToParts(new Date()).forEach(function(p){if(p.type==="hour")h=+p.value%%24;if(p.type==="minute")m=+p.value;});return[h,m];}
  function fmt(tz){return new Intl.DateTimeFormat("en-US",{timeZone:tz,hour:"numeric",minute:"2-digit"}).format(new Date());}
  var els=document.querySelectorAll(".clk");
  function tick(){C.forEach(function(c,i){var d=els[i];if(!d)return;var t=parts(c),h=t[0],m=t[1];
    d.querySelector(".h").setAttribute("transform","rotate("+(((h%%12)+m/60)*30)+" 15 15)");
    d.querySelector(".m").setAttribute("transform","rotate("+(m*6)+" 15 15)");
    d.classList.toggle("night",h<6||h>=18);d.querySelector(".tm").textContent=fmt(c);});}
  tick();setInterval(tick,15000);
})();""" % json.dumps([z for _, z in CLOCKS_L + CLOCKS_R])

TIME_JS = """(function(){
  function rel(s,ts){var m=Math.floor(s/60);if(m<2)return"just now";if(m<60)return m+"m ago";var h=Math.floor(m/60);if(h<24)return h+"h ago";return new Date(ts*1000).toLocaleDateString("en-US",{timeZone:"America/Chicago",month:"short",day:"numeric"});}
  function run(){var now=Date.now()/1000;document.querySelectorAll("time[data-t]").forEach(function(t){var ts=+t.getAttribute("data-t");var s=now-ts;if(s<0)s=0;t.textContent=rel(s,ts);var it=t.closest(".item");if(it)it.classList.toggle("old",s>43200);});}
  run();setInterval(run,60000);
})();"""


def rel(seconds, ts=None):
    m = int(seconds // 60)
    if m < 2: return "just now"
    if m < 60: return f"{m}m ago"
    h = m // 60
    if h < 24 or ts is None: return f"{h}h ago"
    return datetime.fromtimestamp(ts, CT_ZONE).strftime("%b %-d")


def srcs(it):
    return sorted({i["source"] for i in it["cluster"]})


def voices(it):
    """One display name per outlet family, heaviest sources first."""
    seen, out = set(), []
    for i in sorted(it["cluster"], key=lambda i: -i["w"]):
        f = fam(i["source"])
        if f in seen: continue
        seen.add(f); out.append(i["source"])
    return out


def tag_of(it):
    if it.get("wnba"): return "WNBA"
    if it.get("sport") == "other":
        return NICHE_LABEL.get(it.get("niche"), "Other Sports")
    return SPORT_LABEL.get(it.get("sport"), "")


def meta(it, nowts):
    s = voices(it)
    txt = ", ".join(s[:3]) + (f" +{len(s) - 3}" if len(s) > 3 else "")
    out = E(txt)
    if it.get("newest"):
        out += f' &middot; <time data-t="{it["newest"]}">{rel(max(0, nowts - it["newest"]), it["newest"])}</time>'
    if it.get("flag"):
        out += f' &middot; <span class="flag">{E(it["flag"])}</span>'
    return out


def link(it, cls=""):
    return f'<a class="{cls}" href="{E(it["link"])}" title="{E(", ".join(srcs(it)))}" rel="noopener">{E(it["text"])}</a>'


def badge(it):
    b = it.get("badge")
    return f'<span class="badge {"dev" if b == "Developing" else "top"}">{E(b)}</span>' if b else ""


def item(it, nowts, big=False):
    old = it.get("newest") and nowts - it["newest"] > 43200
    cls = "item" + (" big" if big else "") + (" old" if old else "")
    return f'<div class="{cls}"><div class="tagrow"><span class="tag">{E(tag_of(it))}</span>{badge(it)}</div>{link(it)}<small>{meta(it, nowts)}</small></div>'


def clocks(lst):
    return "".join('<div class="clk"><svg viewBox="0 0 30 30"><circle class="face" cx="15" cy="15" r="13.5"/><line class="h" x1="15" y1="15" x2="15" y2="8"/><line class="m" x1="15" y1="15" x2="15" y2="4.5"/></svg>'
                   f'<span>{n}</span><span class="tm"></span></div>' for n, _ in lst)


MOBILE_CSS = """@media(max-width:600px){
 html{-webkit-text-size-adjust:100%}
 .wrap{padding:0 14px}
 .strip{padding:10px 0 8px}
 .mast{padding:8px 0 10px}.tagline{font-size:12px;margin-bottom:6px}
 .logo{font-size:34px}
 .clocks{display:none!important}
 nav{flex-wrap:nowrap;overflow-x:auto;justify-content:flex-start;gap:16px;padding:12px 2px;white-space:nowrap;-webkit-overflow-scrolling:touch;scrollbar-width:none}
 nav::-webkit-scrollbar{display:none}
 nav a.end{margin-left:0}
 .leadc{order:-1}
 .grid>section{padding:16px 0!important}
 h2.glance{font-size:24px}
 .leadc h2{font-size:28px;margin:0 0 12px}
 .dek{margin:0 0 14px;font-size:16px}
 .side h3{font-size:22px}
 .item{padding:11px 0}.item a{font-size:17px}.item.big a{font-size:19px}
 .pagehead{font-size:28px}
 .beyond{gap:12px}.cols{margin-top:0}
 footer{padding:16px 0 32px}
 #scores .sg{grid-template-columns:1fr 1fr}
 #scores .dbar{flex-wrap:wrap;gap:8px}#scores .dbar b{font-size:17px;flex:1 1 100%;order:-1}
 #scores .tabs{flex-wrap:nowrap;overflow-x:auto}#scores .tabs button{white-space:nowrap}
 #scores button{padding:8px 10px}
}"""


def shell(cfg, body, now, stats, js, css, active="home", title=None, og_img="", og_desc=""):
    site = E(cfg["site_name"])
    desc = E(cfg.get("site_description", ""))
    surl = E(cfg.get("site_url", ""))
    local = now.astimezone(CT_ZONE)
    stamp = local.strftime("%A, %B %-d, %Y · updated %-I:%M %p")
    day = local.strftime("%A, %B %-d, %Y")
    nav = "".join(f'<a{" class=on" if k == active else ""} href="{k}.html">{E(n)}</a>' for n, k in NAV)
    ttl = f"{E(title)} · {site}" if title else site
    odesc = E(og_desc) if og_desc else desc
    ogi = og_img if og_img.startswith("http") else ""
    imgm = f'<meta property="og:image" content="{E(ogi)}"><meta name="twitter:image" content="{E(ogi)}">' if ogi else ""
    card = "summary_large_image" if ogi else "summary"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{ttl}</title>
<meta name="description" content="{desc}">
<meta property="og:type" content="website"><meta property="og:title" content="{ttl}"><meta property="og:description" content="{odesc}"><meta property="og:url" content="{surl}">{imgm}
<meta name="twitter:card" content="{card}"><meta name="twitter:title" content="{ttl}"><meta name="twitter:description" content="{odesc}">
<meta name="theme-color" content="#f7f4dc">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' fill='%2314130f'/%3E%3Ctext x='32' y='47' font-size='42' font-weight='bold' text-anchor='middle' fill='%23f7f4dc' font-family='Georgia'%3EB%3C/text%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Newsreader:opsz,wght@6..72,400;6..72,500;6..72,600&family=Playfair+Display:wght@900&display=swap" rel="stylesheet">
<style>{css}{MOBILE_CSS}</style></head><body><div class="wrap">
<div class="strip"><div><a class="pill" href="scores.html">Scores</a></div><div class="dt"><b>{day}</b></div></div>
<div id="ticker"></div>
<header class="mast"><div class="tagline">Every outlet. One look.<span style="display:block;font-size:11px;margin-top:5px">Ranked by how many outlets cover each story.</span></div>
<div class="mrow"><div class="clocks l">{clocks(CLOCKS_L)}</div><h1 class="logo"><a href="./">{site}</a></h1><div class="clocks r">{clocks(CLOCKS_R)}</div></div></header>
<nav><a{" class=on" if active == "home" else ""} href="./">Home</a>{nav}<a class="end" href="scores.html">All Scores &rarr;</a></nav>
{body}
<footer>{stamp} · {stats['ok']} of {stats['total']} sources reporting. Every headline belongs to the outlet that wrote it; we only line them up. <a href="about.html">How this works</a> &middot; <a href="edition/index.html">Morning editions</a> &middot; <a href="https://www.espn.com/scoreboard" rel="noopener">Official scores: ESPN</a></footer>
</div><script>{js}
{CLOCK_JS}
{TIME_JS}</script>
</body></html>"""


HOW_CSS = """.how{border-top:2px solid #14130f;margin:18px 0 6px;padding-top:9px;text-align:left}
.how .hl{display:flex;justify-content:space-between;align-items:baseline;font:600 10px/1 'Inter',sans-serif;letter-spacing:.12em;text-transform:uppercase;color:#14130f}
.how .hl span{font-weight:500;letter-spacing:0;text-transform:none;color:#8d8a78;font-size:11px}
.how .r{display:grid;grid-template-columns:104px 1fr;gap:12px;padding:7px 0;border-bottom:1px dashed var(--rule,#cfc9a4)}
.how .r b{font:500 11px/1.5 'Inter',sans-serif;color:#7d7a69}
.how .r a{font:400 15px/1.3 'Newsreader',serif;color:inherit;text-decoration:none}.how .r a:hover{text-decoration:underline}
.how summary{cursor:pointer;font:500 11.5px/1 'Inter',sans-serif;color:#14130f;padding:9px 0 2px;text-decoration:underline;list-style:none}
.how summary::-webkit-details-marker{display:none}
@media(max-width:560px){.how .r{grid-template-columns:1fr;gap:1px}}"""

_SUFFIX = re.compile(r"\s+(US |UK )?(Sport|Sports|NFL|NBA|MLB|NHL|MLS|College Football|College Basketball|College Hoops|MMA|Soccer|Golf|Tennis|General|Football|Basketball|Baseball|Hockey)$", re.I)

def outlet_name(src):
    return _SUFFIX.sub("", src).strip() or src

def how_box(lead, show=3, cap=15):
    """One row per outlet family showing that outlet's own headline for the lead story."""
    cl = (lead or {}).get("cluster") or []
    rows, seen_f, seen_t = [], set(), set()
    _w = lambda x: {w for w in re.findall(r"[a-z]{4,}", x.lower()) if w not in {"with", "that", "this", "from", "after", "before", "will", "over", "into", "what", "have", "about"}}
    lw = _w(lead.get("text", ""))
    cl = [i for i in cl if len(lw & _w(i["title"])) >= 2]
    for i in sorted(cl, key=lambda i: (-i["w"], -(i["date"].timestamp() if i.get("date") else 0))):
        f = fam(i["source"]); t = re.sub(r"\W+", " ", i["title"].lower()).strip()
        if f in seen_f or t in seen_t or not i.get("link"): continue
        seen_f.add(f); seen_t.add(t); rows.append(i)
        if len(rows) >= cap: break
    if len(rows) < 4: return ""
    def row(i):
        return f'<div class="r"><b>{E(outlet_name(i["source"]))}</b><a href="{E(i["link"])}" rel="noopener">{E(i["title"].strip())}</a></div>'
    more = ""
    if len(rows) > show:
        more = f'<details><summary>Show all {len(rows)} outlets</summary>{"".join(row(i) for i in rows[show:])}</details>'
    return f'<style>{HOW_CSS}</style><div class="how"><div class="hl">The Row: how each outlet is telling it <span>{len(rows)} of {lead["n"]} outlets</span></div>{"".join(row(i) for i in rows[:show])}{more}</div>'


def render_index(cfg, cols, lead, big, topleft, stats, now, lead_img="", media=None, beyond=None, css="", js="", still=None):
    nowts = int(now.timestamp())
    stillhtml = ('<div class="still"><b>Still big</b>' + ''.join(f'<span>{link(i)}</span>' for i in still) + '</div>') if still else ""
    glance = "\n".join(f'<li><div>{link(i)}<small>{meta(i, nowts)}</small></div></li>' for i in topleft)
    credit = f'<div class="credit">{E(cfg["lead_credit"])}</div>' if cfg.get("lead_credit") else ""
    h0 = big[0] if big else None
    if h0 and h0.get("img"):
        img = (f'<div class="photo"><a href="{E(lead["link"])}" rel="noopener"><img src="{E(h0["img"])}" alt="" referrerpolicy="no-referrer" '
               f'onerror="this.style.display=\'none\';this.nextElementSibling.style.display=\'\'">'
               + (f'<img src="{lead_img}" alt="" style="display:none">' if lead_img else "") + '</a>' + (f'<div class="credit">Photo: {E(h0["img_credit"])}</div>' if h0.get("img_credit") else "") + '</div>')
    else:
        img = f'<div class="photo"><a href="{E(lead["link"])}" rel="noopener"><img src="{lead_img}" alt=""></a>{credit}</div>' if lead_img else ""
    h1 = big[1] if len(big) > 1 else None

    def dek(it):
        return f'<p class="dek">{E(it["dek"])}</p>' if it and it.get("dek") else ""

    def head(it, tagname):
        return f'<div class="tagrow"><span class="tag">{E(tag_of(it))}</span>{badge(it)}</div><{tagname}>{link(it)}</{tagname}>{dek(it)}'

    leadhtml = ((head(h0, "h2") + img) if h0 else img) + (how_box(h0) if h0 else "")
    thumb = ""
    if h1 and h1.get("img"):
        thumb = f'<div class="thumb"><img src="{E(h1["img"])}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.parentNode.remove()">' + (f'<div class="credit">Photo: {E(h1["img_credit"])}</div>' if h1.get("img_credit") else "") + '</div>'
    sidehtml = (head(h1, "h3") + thumb) if h1 else ""
    mediahtml = ('<div class="sub"><span class="tag">Sports Business</span>' + "".join(f'<h4>{link(i)}</h4><small>{meta(i, nowts)}</small>' for i in (media or [])[:6]) + "</div>") if media else ""
    beyondhtml = ""
    if beyond:
        beyondhtml = '<div class="beyond"><span class="tag">Beyond the Game</span>' + "".join(f'<div class="bi">{link(i)}<small>{meta(i, nowts)}</small></div>' for i in beyond[:2]) + "</div>"
    colhtml = "".join(f'<div class="cc">{"".join(item(it, nowts, big=(k < 6)) for k, it in enumerate(col))}</div>' for col in cols)
    body = f"""{stillhtml}<main class="grid">
<section><h2 class="glance">The Day<br>at a Glance</h2><div class="upd"><i></i> Updated {now.astimezone(CT_ZONE).strftime("%-I:%M %p")} CT</div><ol class="g">{glance}</ol></section>
<section class="leadc">{leadhtml}</section>
<section class="side">{sidehtml}{mediahtml}</section>
</main>
{beyondhtml}
<div class="cols">{colhtml}</div>"""
    og_i = (h0.get("img") or "") if h0 else ""
    og_d = ("Top story: " + h0["text"] if h0 and h0.get("text") else "")
    return shell(cfg, body, now, stats, js, css, "home", og_img=og_i, og_desc=og_d)


def render_sport(cfg, key, items, stats, now, css="", js=""):
    nowts = int(now.timestamp())
    name = PAGE_TITLES.get(key, key)
    cols = [[], [], []]
    for k, it in enumerate(items):
        cols[k % 3].append((k, it))
    if items:
        colhtml = "".join(f'<div class="cc">{"".join(item(it, nowts, big=(k < 6)) for k, it in col)}</div>' for col in cols)
    else:
        colhtml = '<div class="cc"><p class="empty">Nothing new here yet. The next update lands within the hour.</p></div>'
    body = f'<h2 class="pagehead">{E(name)}</h2>\n<div class="cols">{colhtml}</div>'
    return shell(cfg, body, now, stats, js, css, key, title=name)


def render_about(cfg, stats, now, css="", js="", nfeeds=0, outlets=None):
    sched = "every hour, from 6 AM to 2 AM Central"
    name = E(cfg.get("site_name", "The Big Board"))
    n = nfeeds or stats["total"]
    outlet_html = ""
    if outlets:
        outlet_html = ('<details><summary>See the full outlet list (%d)</summary><p class="outlets">%s</p></details>'
                       % (len(outlets), " &middot; ".join(E(o) for o in outlets)))
    body = f"""<article class="about">
<h2 class="pagehead">About {name}</h2>
<p class="dek" style="margin-left:0">{name} is an automated sports front page. Every {sched.split(',')[0].replace('every ', '')}, a script reads about {n} sports news feeds, groups the headlines that are about the same story, and ranks the stories by how many outlets cover them. Every headline links to the outlet that published it.</p>
<h3>Who makes it</h3>
<p>Built and run by Nick Carr. It is one person's project, part of <a href="../">nicholasncarr.com</a>. No editors choose the stories and no writers rewrite the headlines. The ranking is done by a script, and the code that does it is public on <a href="https://github.com/ctidmississippi/sportsdrudge">GitHub</a>.</p>
<h3>What you are looking at</h3>
<ul><li>Headlines are quoted as each outlet published them, with the outlet's name. Click one and you go to the outlet's own page, where the reporting lives.</li>
<li>The short line under some headlines is the first few words of the outlet's own summary of the story, and the photos are served from the outlets' own sites. Photos only appear when they match the story, and the photo's outlet is the link it points to. Where no photo fits, there is none.</li>
<li>Scores come straight from ESPN's public scoreboard. That feed is unofficial, so if it is down the page says so.</li></ul>
<h3>How stories are ranked</h3>
<p>A story ranks higher when more independent outlets carry it and when it is recent. Outlets that run the same wire or syndicated copy (AP and the papers that reprint it, or a newspaper chain's local sites) count as one voice, not many.</p>
<p><b>What the ranking measures:</b> how widely a story is being covered right now. It does <b>not</b> measure how important a story is, and it can be wrong. A story broken by three local papers will rank below a transaction that 30 national sites repeat, even if the local story matters more to you. The Business box and the sport pages exist so that smaller stories are not buried by the biggest ones.</p>
<p>Women's and men's sports go through the same ranking with no boost or penalty. Because fewer outlets cover women's sports, a Women's tab collects every women's story that two or more outlets are carrying, so none gets buried in the general sports pages.</p>
<h3>What we leave out</h3>
<p>Betting and odds content, fantasy advice, game previews and live blogs, stat and team landing pages, non-sports news, and headlines with profanity or personal insults. A small "Beyond the Game" box appears only when several independent outlets report a story that crosses into sports.</p>
<h3>Where the outlets come from</h3>
<p>Outlets are listed in a public feed file. Some are national networks and newspapers, some are team and conference sites, and a few are opinion and media-criticism sites, which are collected in the Business tab only when a headline is about the business of sports. Having an outlet on the list is not an endorsement of it. If an outlet you read is missing, tell us. {outlet_html}</p>
<h3>Updates and corrections</h3>
<ul><li>The page rebuilds {sched}. The time on each story is the newest publication time among the outlets covering it.</li>
<li>When an outlet changes a headline or removes a story, our next update reflects it.</li>
<li>Claims like "record" or "biggest ever" that only one outlet reports are marked "single source".</li>
<li>Stories are sorted into sports by feed and keywords. Team nicknames shared across leagues (Jets, Giants, Cardinals, Rangers, Panthers, Kings) can occasionally land under the wrong sport.</li></ul>
<h3>Report a problem</h3>
<p>Found a wrong sport, a bad photo, a headline that should not be here, or a missing outlet? Open an issue on <a href="https://github.com/ctidmississippi/sportsdrudge/issues">GitHub</a> and say which headline and when you saw it. We fix what we can.</p>
<h3>Privacy</h3>
<p>No ads, no analytics and no cookies are set by this site. Your browser does load fonts from Google, scores from ESPN, and photos from the outlets that published them, so those services see your visit as they would on any website that uses them.</p>
<h3>Last checked</h3>
<p>{stats['ok']} of {stats['total']} sources reported in the latest update.</p>
</article>"""
    return shell(cfg, body, now, stats, js, css, "about", title="About")

SCORES_JS = r"""(function () {
  var root = document.getElementById("scores");
  if (!root) return;
  var LG = [
    ["football/nfl", "NFL"], ["basketball/nba", "NBA"], ["hockey/nhl", "NHL"],
    ["football/college-football", "College Football", "groups=80&limit=400"],
    ["basketball/mens-college-basketball", "Men's College Hoops", "groups=50&limit=400"],
    ["basketball/womens-college-basketball", "Women's College Hoops", "groups=50&limit=400"],
    ["golf/pga", "PGA Tour", null, "g"], ["tennis/atp", "ATP Tennis", null, "t"], ["tennis/wta", "WTA Tennis", null, "t"],
    ["baseball/mlb", "MLB"], ["soccer/eng.1", "Premier League"], ["soccer/esp.1", "La Liga"],
    ["soccer/ger.1", "Bundesliga"], ["soccer/ita.1", "Serie A"], ["soccer/fra.1", "Ligue 1"],
    ["soccer/uefa.champions", "Champions League"], ["soccer/usa.1", "MLS"]
  ];
  var BASE = "https://site.api.espn.com/apis/site/v2/sports/";
  var off = 0, pick = "all", data = [], failed = 0, stamp = "";
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
  var CT = "America/Chicago";
  function ymd(d) { var p = {}; new Intl.DateTimeFormat("en-US", {timeZone: CT, year: "numeric", month: "2-digit", day: "2-digit"}).formatToParts(d).forEach(function (x) { p[x.type] = x.value; }); return p.year + p.month + p.day; }
  function day() { return new Date(Date.now() + off * 86400000); }
  function ct(d) { return d.toLocaleTimeString("en-US", {timeZone: CT, hour: "numeric", minute: "2-digit"}); }
  function game(ev) {
    var c = ev.competitions && ev.competitions[0];
    if (!c) return null;
    var t = (ev.status && ev.status.type) || {}, h, a;
    (c.competitors || []).forEach(function (x) { if (x.homeAway === "home") h = x; else a = x; });
    if (!h || !a) return null;
    var link = ""; (ev.links || []).forEach(function (l) { if (!link && l.href) link = l.href; });
    var when = new Date(ev.date);
    function side(x) {
      var tm = x.team || {};
      return {n: tm.shortDisplayName || tm.displayName || tm.abbreviation || "?", s: x.score, r: x.records && x.records[0] ? x.records[0].summary : "", w: !!x.winner};
    }
    return {st: t.state || "pre", detail: t.shortDetail || "", date: when, a: side(a), h: side(h), link: link,
            time: isNaN(when) ? (t.shortDetail || "") : ct(when) + " CT"};
  }
  function tennis(m, evn, ds) {
    var cs = m.competitors || [];
    if (cs.length < 2) return null;
    var d = new Date(m.date);
    if (isNaN(d) || ymd(d) !== ds) return null;
    var t = (m.status && m.status.type) || {};
    function side(x) {
      var a = x.athlete || {};
      return {n: a.shortName || a.displayName || "?", s: (x.linescores || []).map(function (l) { return l.value; }).join(" "), r: "", w: !!x.winner};
    }
    return {st: t.state || "pre", detail: t.shortDetail || "", date: d, a: side(cs[0]), h: side(cs[1]), link: "", ev: evn,
            time: ct(d) + " CT"};
  }
  function golf(ev) {
    var c = (ev.competitions && ev.competitions[0]) || {};
    var all = (c.competitors || []).slice().sort(function (a, b) { return (a.order || 999) - (b.order || 999); });
    var rows = all.slice(0, 10).map(function (x, i) {
      var a = x.athlete || {}, same = all.filter(function (y) { return y.score === x.score; }).length > 1;
      var first = 0; while (first < all.length && all[first].score !== x.score) first++;
      return {p: (same ? "T" : "") + (first + 1), n: a.shortName || a.displayName || "?", s: x.score == null ? "" : x.score};
    });
    var link = ""; (ev.links || []).forEach(function (l) { if (!link && l.href) link = l.href; });
    return {name: ev.shortName || ev.name || "PGA Tour", detail: (ev.status && ev.status.type && ev.status.type.detail) || "", rows: rows, link: link};
  }
  function golfHtml(g) {
    var rows = g.rows.map(function (r) { return "<div><span>" + esc(r.p) + "</span><span>" + esc(r.n) + "</span><b>" + esc(r.s) + "</b></div>"; }).join("");
    return '<section class="ls"><h3>PGA Tour &middot; ' + esc(g.name) + ' <span class="lv">LIVE</span></h3><div class="gl">' + rows + "</div>" +
      '<p class="gd">' + esc(g.detail) + (g.link ? ' &middot; <a href="' + esc(g.link) + '" rel="noopener">Full leaderboard</a>' : "") + "</p></section>";
  }
  function card(g) {
    var status = g.st === "in" ? '<span class="lv">LIVE</span> ' + esc(g.detail) : g.st === "post" ? esc(g.detail || "Final") : esc(g.time);
    function line(s) {
      return '<div class="tl' + (s.w ? " w" : "") + '"><span>' + esc(s.n) + (s.r ? ' <i>' + esc(s.r) + "</i>" : "") + "</span><b>" + (g.st === "pre" ? "" : esc(s.s)) + "</b></div>";
    }
    var inner = '<div class="gs ' + g.st + '">' + status + (g.ev ? " &middot; " + esc(g.ev) : "") + "</div>" + line(g.a) + line(g.h);
    return g.link ? '<a class="sc" href="' + esc(g.link) + '" rel="noopener">' + inner + "</a>" : '<div class="sc">' + inner + "</div>";
  }
  function draw() {
    var d = day(), label = d.toLocaleDateString("en-US", {timeZone: CT, weekday: "long", month: "long", day: "numeric"});
    var tabs = '<button data-l="all" class="' + (pick === "all" ? "on" : "") + '">All</button>';
    var secs = "", total = 0;
    data.forEach(function (g, i) {
      if (g.golf) {
        total += 1;
        tabs += '<button data-l="' + i + '" class="' + (pick === String(i) ? "on" : "") + '">' + esc(g.label) + " <em>live</em></button>";
        if (pick === "all" || pick === String(i)) secs += golfHtml(g.golf);
        return;
      }
      if (!g.items.length) return;
      total += g.items.length;
      tabs += '<button data-l="' + i + '" class="' + (pick === String(i) ? "on" : "") + '">' + esc(g.label) + " <em>" + g.items.length + "</em></button>";
      if (pick !== "all" && pick !== String(i)) return;
      var order = {in: 0, pre: 1, post: 2};
      var its = g.items.slice().sort(function (x, y) { return order[x.st] - order[y.st] || x.date - y.date; });
      secs += '<section class="ls"><h3>' + esc(g.label) + '</h3><div class="sg">' + its.map(card).join("") + "</div></section>";
    });
    var msg = "";
    if (failed === LG.length) msg = '<p class="none">The scoreboard feed is not answering right now. <a href="https://www.espn.com/scoreboard" rel="noopener">Try ESPN\'s scoreboard</a>.</p>';
    else if (!total) msg = '<p class="none">Nothing on the slate for this day.</p>';
    root.innerHTML = '<div class="dbar"><button data-d="-1" aria-label="Previous day">&larr;</button><b>' + esc(label) + "</b><button data-d=\"1\" aria-label=\"Next day\">&rarr;</button>" +
      (off ? '<button data-d="0" class="td">Today</button>' : "") + '</div><div class="tabs">' + tabs + "</div>" + msg + secs +
      '<p class="asof">' + (stamp ? "Updated " + esc(stamp) + (off === 0 ? " &middot; refreshes every minute" : "") + " &middot; " : "") + 'Scores from ESPN\'s public feed (unofficial); tap a game for ESPN\'s full box score.</p>';
  }
  function load() {
    var mine = off; failed = 0;
    Promise.all(LG.map(function (l) {
      var url = BASE + l[0] + "/scoreboard?dates=" + ymd(day()) + (l[2] ? "&" + l[2] : "");
      return fetch(url).then(function (r) { return r.json(); }).then(function (j) {
        var ds = ymd(day());
        if (l[3] === "g") {
          var ge = (j.events || []).filter(function (e) { return e.status && e.status.type && e.status.type.state === "in"; })[0];
          return ge && off === 0 ? {label: l[1], golf: golf(ge), items: [0]} : {label: l[1], items: []};
        }
        if (l[3] === "t") {
          var out = [];
          (j.events || []).forEach(function (e) {
            (e.groupings || []).forEach(function (gr) {
              if (!/singles/i.test((gr.grouping && gr.grouping.displayName) || "")) return;
              (gr.competitions || []).forEach(function (m) { var g = tennis(m, e.shortName || e.name, ds); if (g) out.push(g); });
            });
          });
          return {label: l[1], items: out};
        }
        return {label: l[1], items: (j.events || []).map(game).filter(Boolean)};
      }).catch(function () { failed++; return {label: l[1], items: []}; });
    })).then(function (g) {
      if (mine !== off) return;
      data = g; stamp = ct(new Date()) + " CT";
      if (pick !== "all" && !(data[+pick] && data[+pick].items.length)) pick = "all";
      draw();
    });
  }
  root.addEventListener("click", function (e) {
    var b = e.target.closest ? e.target.closest("button") : null;
    if (!b) return;
    if (b.hasAttribute("data-d")) { var v = +b.getAttribute("data-d"); off = v === 0 ? 0 : off + v; data = []; root.querySelector(".dbar b").textContent = "Loading…"; load(); }
    else if (b.hasAttribute("data-l")) { pick = b.getAttribute("data-l"); draw(); }
  });
  root.innerHTML = '<p class="none">Pulling the scoreboard…</p>';
  load();
  setInterval(function () { if (off === 0 && !document.hidden) load(); }, 60000);
})();
"""

SCORES_CSS = r"""#ticker{display:none!important}
#scores .dbar{display:flex;align-items:center;gap:12px;margin:6px 0 8px;font:500 14px/1 'Inter',sans-serif}
#scores .dbar b{font-family:'Newsreader',serif;font-weight:500;font-size:19px;min-width:0}
#scores button{font:500 12px/1 'Inter',sans-serif;border:1px solid var(--rule);background:#fff8;border-radius:3px;padding:5px 8px;cursor:pointer;color:inherit}
#scores button:hover{background:#fff}
#scores .tabs{display:flex;flex-wrap:wrap;gap:4px;margin:0 0 6px}#scores .tabs button{font-size:11px;padding:4px 7px}
#scores .tabs button.on{background:#14130f;color:#f7f4dc;border-color:#14130f}
#scores .tabs em{font-style:normal;opacity:.55;margin-left:3px}
#scores .ls h3{font:600 10px/1 'Inter',sans-serif;letter-spacing:.12em;text-transform:uppercase;color:#8d8a78;margin:12px 0 5px}
#scores .sg{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:5px}
#scores .sc{display:block;border:1px solid var(--rule);background:#fff9;border-radius:3px;padding:5px 8px;font:500 12px/1.3 'Inter',sans-serif;color:inherit;text-decoration:none}
#scores a.sc:hover{background:#fff}
#scores .gs{font:600 9.5px/1 'Inter',sans-serif;color:#7d7a69;margin-bottom:3px}
#scores .gs.in{color:var(--red)}#scores .lv{letter-spacing:.1em}
#scores .tl{display:flex;justify-content:space-between;gap:8px}
#scores .tl i{font-style:normal;color:#8d8a78;font-size:10px;margin-left:3px}
#scores .tl.w{font-weight:600}#scores .tl b{font-weight:600}
#scores .none{color:#7d7a69;font:15px/1.5 'Inter',sans-serif;margin:24px 0}
#scores .asof{color:#8d8a78;font:11px/1.5 'Inter',sans-serif;margin:22px 0 4px}
#scores .gl{border:1px solid var(--rule);background:#fff9;border-radius:3px;padding:4px 8px;max-width:340px;font:500 12px/1.5 'Inter',sans-serif}
#scores .gl div{display:flex;gap:8px}#scores .gl div span:first-child{width:26px;color:#8d8a78}#scores .gl div span:nth-child(2){flex:1}
#scores .gd{font:11px/1.4 'Inter',sans-serif;color:#8d8a78;margin:4px 0 0}#scores .gd a{color:inherit}"""

def render_scores(cfg, stats, now, css=""):
    body = '<style>' + SCORES_CSS + '</style><article class="about"><h2 class="pagehead">Scores</h2><div id="scores"></div></article>'
    return shell(cfg, body, now, stats, SCORES_JS, css, "scores", "Scores")
