"""Page templates for Pregame Notes (index + per-sport pages). Standard library only."""
import html, json, re
from datetime import datetime, timezone, timedelta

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
               "mlb": "MLB", "soccer": "Soccer", "other": "Other Sports", "media": "Sports Media"}
NICHE_LABEL = {"track": "Track & Field", "swim": "Swimming", "gym": "Gymnastics", "cycling": "Cycling", "rugby": "Rugby",
               "cricket": "Cricket", "mma": "MMA & Boxing", "olympics": "Olympics", "volleyball": "Volleyball",
               "motor": "Motorsports", "tennis": "Tennis", "golf": "Golf", "winter": "Winter Sports", "college": "College Sports"}
NAV = [("NFL", "nfl"), ("College Football", "cfb"), ("NBA", "nba"), ("College Hoops", "cbb"), ("MLB", "mlb"),
       ("NHL", "nhl"), ("Soccer", "soccer"), ("Golf", "golf"), ("Tennis", "tennis"), ("Motorsports", "motor"), ("More", "more")]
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
  function rel(s,ts){var m=Math.floor(s/60);if(m<2)return"just now";if(m<60)return m+"m ago";var h=Math.floor(m/60);if(h<24)return h+"h ago";return new Date(ts*1000).toLocaleDateString([],{month:"short",day:"numeric"});}
  function run(){var now=Date.now()/1000;document.querySelectorAll("time[data-t]").forEach(function(t){var ts=+t.getAttribute("data-t");var s=now-ts;if(s<0)s=0;t.textContent=rel(s,ts);var it=t.closest(".item");if(it)it.classList.toggle("old",s>43200);});}
  run();setInterval(run,60000);
})();"""


def rel(seconds, ts=None):
    m = int(seconds // 60)
    if m < 2: return "just now"
    if m < 60: return f"{m}m ago"
    h = m // 60
    if h < 24 or ts is None: return f"{h}h ago"
    return datetime.fromtimestamp(ts, timezone(timedelta(hours=OFFSET))).strftime("%b %-d")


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


def shell(cfg, body, now, stats, js, css, active="home", title=None):
    site = E(cfg["site_name"])
    desc = E(cfg.get("site_description", ""))
    surl = E(cfg.get("site_url", ""))
    local = now.astimezone(timezone(timedelta(hours=cfg.get("utc_offset", -6))))
    stamp = local.strftime("%A, %B %-d, %Y · updated %-I:%M %p")
    day = local.strftime("%A, %B %-d, %Y")
    nav = "".join(f'<a{" class=on" if k == active else ""} href="{k}.html">{E(n)}</a>' for n, k in NAV)
    ttl = f"{E(title)} · {site}" if title else site
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{ttl}</title>
<meta name="description" content="{desc}">
<meta property="og:type" content="website"><meta property="og:title" content="{ttl}"><meta property="og:description" content="{desc}"><meta property="og:url" content="{surl}">
<meta name="twitter:card" content="summary"><meta name="twitter:title" content="{ttl}"><meta name="twitter:description" content="{desc}">
<meta name="theme-color" content="#f7f4dc">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' fill='%2314130f'/%3E%3Ctext x='32' y='47' font-size='42' font-weight='bold' text-anchor='middle' fill='%23f7f4dc' font-family='Georgia'%3EP%3C/text%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Newsreader:opsz,wght@6..72,400;6..72,500;6..72,600&family=Playfair+Display:wght@900&display=swap" rel="stylesheet">
<style>{css}</style></head><body><div class="wrap">
<div class="strip"><div><a class="pill" href="https://www.espn.com/scoreboard" rel="noopener">Scores</a></div><div class="dt"><b>{day}</b></div></div>
<div id="ticker"></div>
<header class="mast"><div class="tagline">Everything in sports, from every outlet, in one place</div>
<div class="mrow"><div class="clocks l">{clocks(CLOCKS_L)}</div><h1 class="logo"><a href="./">{site}</a></h1><div class="clocks r">{clocks(CLOCKS_R)}</div></div></header>
<nav><a{" class=on" if active == "home" else ""} href="./">Home</a>{nav}<a class="end" href="https://www.espn.com/scoreboard" rel="noopener">All Scores &rarr;</a></nav>
{body}
<footer>{stamp} · {stats['ok']} of {stats['total']} sources reporting. Headlines link to the original outlets. <a href="about.html">How this works</a> &middot; <a href="https://www.espn.com/scoreboard" rel="noopener">Official scores: ESPN</a></footer>
</div><script>{js}
{CLOCK_JS}
{TIME_JS}</script>
</body></html>"""


def render_index(cfg, cols, lead, big, topleft, stats, now, lead_img="", media=None, beyond=None, css="", js=""):
    nowts = int(now.timestamp())
    glance = "\n".join(f'<li><div>{link(i)}<small>{meta(i, nowts)}</small></div></li>' for i in topleft)
    credit = f'<div class="credit">{E(cfg["lead_credit"])}</div>' if cfg.get("lead_credit") else ""
    h0 = big[0] if big else None
    if h0 and h0.get("img"):
        img = (f'<div class="photo"><a href="{E(lead["link"])}" rel="noopener"><img src="{E(h0["img"])}" alt="" referrerpolicy="no-referrer" '
               f'onerror="this.style.display=\'none\';this.nextElementSibling.style.display=\'\'">'
               + (f'<img src="{lead_img}" alt="" style="display:none">' if lead_img else "") + '</a></div>')
    else:
        img = f'<div class="photo"><a href="{E(lead["link"])}" rel="noopener"><img src="{lead_img}" alt=""></a>{credit}</div>' if lead_img else ""
    h1 = big[1] if len(big) > 1 else None

    def dek(it):
        return f'<p class="dek">{E(it["dek"])}</p>' if it and it.get("dek") else ""

    def head(it, tagname):
        return f'<div class="tagrow"><span class="tag">{E(tag_of(it))}</span>{badge(it)}</div><{tagname}>{link(it)}</{tagname}>{dek(it)}'

    leadhtml = (head(h0, "h2") + img) if h0 else img
    thumb = ""
    if h1 and h1.get("img"):
        thumb = f'<div class="thumb"><img src="{E(h1["img"])}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.parentNode.remove()"></div>'
    sidehtml = (head(h1, "h3") + thumb) if h1 else ""
    mediahtml = ('<div class="sub"><span class="tag">Sports Media</span>' + "".join(f'<h4>{link(i)}</h4><small>{meta(i, nowts)}</small>' for i in (media or [])[:4]) + "</div>") if media else ""
    beyondhtml = ""
    if beyond:
        beyondhtml = '<div class="beyond"><span class="tag">Beyond the Game</span>' + "".join(f'<div class="bi">{link(i)}<small>{meta(i, nowts)}</small></div>' for i in beyond[:2]) + "</div>"
    colhtml = "".join(f'<div class="cc">{"".join(item(it, nowts, big=(k < 6)) for k, it in enumerate(col))}</div>' for col in cols)
    body = f"""<main class="grid">
<section><h2 class="glance">The Day<br>at a Glance</h2><div class="upd"><i></i> Updated {now.astimezone(timezone(timedelta(hours=cfg.get("utc_offset", -6)))).strftime("%-I:%M %p")} CT</div><ol class="g">{glance}</ol></section>
<section class="leadc">{leadhtml}</section>
<section class="side">{sidehtml}{mediahtml}</section>
</main>
{beyondhtml}
<div class="cols">{colhtml}</div>"""
    return shell(cfg, body, now, stats, js, css, "home")


def render_sport(cfg, key, items, stats, now, css="", js=""):
    nowts = int(now.timestamp())
    name = PAGE_TITLES.get(key, key)
    cols = [[], [], []]
    for k, it in enumerate(items):
        cols[k % 3].append((k, it))
    if items:
        colhtml = "".join(f'<div class="cc">{"".join(item(it, nowts, big=(k < 6)) for k, it in col)}</div>' for col in cols)
    else:
        colhtml = '<div class="cc"><p class="empty">No fresh stories right now. Check back after the next update.</p></div>'
    body = f'<h2 class="pagehead">{E(name)}</h2>\n<div class="cols">{colhtml}</div>'
    return shell(cfg, body, now, stats, js, css, key, title=name)


def render_about(cfg, stats, now, css="", js="", nfeeds=0):
    sched = "every hour from 6 AM to 2 AM Central"
    body = f"""<article class="about">
<h2 class="pagehead">How this works</h2>
<p class="dek" style="margin-left:0">Pregame Notes is an automated front page. It reads about {nfeeds or stats['total']} sports news feeds, groups headlines about the same story, and ranks them. No one hand-picks stories, and we do not write the headlines. Every headline links to the original outlet.</p>
<h3>Updates</h3>
<p>The page rebuilds {sched} (it may shift an hour during daylight saving time). The time on each story ("12m ago", or a date once it is over a day old) is the newest publication time among the outlets covering it. The live scoreboard at the top reads ESPN's public scoreboard every minute. That feed is unofficial, so if it is down the page says so and links to ESPN's own scoreboard.</p>
<h3>Ranking</h3>
<p>A story ranks higher when more independent outlets carry it, when those outlets are trusted sources, and when it is recent. Outlets that run the same wire or syndicated copy (for example AP and the newspapers that reprint it, or a newspaper chain's local sites) count as one voice, not many. The count you see is those independent voices.</p>
<h3>What we leave out</h3>
<p>Betting and odds content, fantasy advice, game previews and live blogs, stat and team landing pages, and non-sports news. A small "Beyond the Game" box appears only when several independent outlets report a story that crosses into sports, such as a league, athlete or coach in the news.</p>
<h3>Accuracy and corrections</h3>
<ul><li>Headlines are quoted from the outlets as they publish them. When an outlet changes a headline or removes a story, our next update reflects it.</li>
<li>Claims such as "record" or "biggest ever" that only one outlet reports are marked "single source".</li>
<li>Stories are sorted into sports by feed and by keywords. Team nicknames shared across leagues (Jets, Giants, Cardinals, Rangers, Panthers, Kings) can occasionally land under the wrong sport. Tell us if you spot one.</li>
<li>Some links pass through Google News before reaching the outlet. Where a direct link to the same story exists, we prefer it.</li></ul>
<h3>Last checked</h3>
<p>{stats['ok']} of {stats['total']} sources reported in the latest update.</p>
</article>"""
    return shell(cfg, body, now, stats, js, css, "about", title="How this works")
