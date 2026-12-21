#!/usr/bin/env python3
"""Fetch sports RSS/Atom feeds, cluster duplicate stories, rank, and render a
Drudge-style front page to public/index.html. Standard library only."""
import argparse, base64, html, json, math, os, re, sys, time
import urllib.request, urllib.error, urllib.parse, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
import art, pages
import today as todaypg
SPAM = re.compile(r"\b(promo codes?|bonus|odds|predictions?|parlays?|best bets?|betting|sportsbook|draftkings|fanduel|bet365|caesars|prizepicks|how to watch|live stream|where to watch|tv channels?|kickoff times?|start time|fantasy|start 'em|waiver|dfs|player props|power rankings|subscriber chat|mock draft|trivia|this week in|highlights|video|pregame|postgame|post-game|game day|gameday|live blog|live (?:news )?updates?|live news|how to watch|game rewind|rewind|recap|preview|take on|taking on|what to know|everything you need|key matchups|game thread|matchup|how to follow|live updates|live blog|live coverage|live thread|scores, recaps|high school|state (?:volleyball|football|basketball|soccer) (?:championship|title)|what channel|which channel|five questions with|morning news|(?:leads?|trails?|tied with) .{0,40}\bat (?:the )?half(?:time)?|prep football|how to bet|spread|moneyline|over/under|injury report|newsletter|podcast|quiz|slideshow|gallery|news & analysis|news, scores|scores, & standings|scores & standings|scores and standings|schedule, scores|standings|game summary|scoring stats|player stats|career stats|team stats|stat leaders|game log|college football scoring|latest news|sports news|mailbag|sports on tv|open thread|game recap|box score|final score|live score|expert picks|staff picks|week \d+ picks|nfl picks)\b", re.I)
TEAMPAGE = re.compile(r"\bnews,?\s*(?:&\s*)?(?:rumors|updates|stats|scores)\b|\bnews\s*[-–—|]\s*\w+|[-–—|]\s*(?:college football|college basketball|nfl|nba|nhl|mlb|mls|soccer|football|basketball|hockey|baseball)\s*$|\bnews\s*$|\bstats\s*[-–—|]|[-–—|]\s*ncaa\w*\b|\bstats per game\b|\bstats\s*\(\d{4}\)|\bplayers? stats\s*$", re.I)
POLITICS = re.compile(r"\b(trump|biden|harris|vance|congress|senate|senator|white house|democrat|democrats|republican|republicans|supreme court|nvidia|buffett|berkshire|jensen huang|lawmakers|tariff|tariffs|stock market|wall street|federal reserve|inflation|ukraine|russia|gaza|israel(?! adesanya)|election|immigration|ceo|ai chip|bitcoin|crypto|episodes?|showrunners?|season \d+|box office|movies?|films?|album|netflix|hbo|rings of power|tv series|tv show|streaming series|black friday|cyber monday|gift guide|stock indexes|stock index|stocks|nasdaq|s&p 500|dow jones|treasury|oil prices)\b", re.I)
CROSSOVER = re.compile(r"\b(athletes?|players?|coach(?:es)?|league|stadium|sports|olympic\w*|ncaa|nil|college sports|referees?|teams?)\b", re.I)
DATED = re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2}, \d{4}\s*$", re.I)
GAMERESULT = re.compile(r"\b(blanks?|beats?|tops?|edges?|routs?|downs?|stuns?|holds? off|falls? to|rallies past|rally past|overcomes?|outlasts?|shuts? out|defeats?|wins? over|sinks?|clips?|nips?|squeaks? past|powers? past|cruises? past|survives?|handles?)\b", re.I)
NONLATIN = re.compile(r"[\u0370-\u03ff\u0400-\u052f\u0590-\u06ff\u0900-\u0dff\u0e00-\u0eff\u1100-\u11ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uff00-\uffef]")
VIEWING = re.compile(r"\b(how to watch|where to watch|how to stream|watch live|live ?stream(?:ing)?|tv channel|tv schedule|start time|kickoff time|game preview|odds|predictions?)\b", re.I)
HOSTING = re.compile(r"\bhosts? (?:the )?(?:ncaa|conference|regional|sectional)\b", re.I)
LOCALLIST = re.compile(r"(\ball-(?:parish|district|area|county|metro|region)\b|\b(?:named|names|earns?|earned|selected|picked|honou?red|tabbed)\b.{0,40}\b(?:all[- ][a-z0-9&]+|first|second|third)[- ](?:team|conference)\b|\ball[- ][a-z0-9&]+ (?:first|second|third) team\b|\b(?:first|second|third)[- ]team all[- ]|\bhonorable mention\b|\b(?:player|athlete|rookie|freshman|goalie|goaltender|defenseman|pitcher) of the (?:week|month)\b|\bweekly (?:honors|awards)\b|\b(?:prep|high school|hs)\s+(?:girls|boys)\b|\b(?:girls|boys)['’]?\s+(?:wrestling|basketball|volleyball|soccer|swimming|bowling|track|cross country|lacrosse|hockey)\b|\ball[- ](?:area|conference|league|county|district|region|state|metro|city)\b|\bplayer of the year\b.*\b(?:girls|boys)\b|\b(?:ap top stories|top stories for)\b|^\s*top (?:stories|headlines)\b)", re.I)
SCHEDREL = re.compile(r"\b(?:releases?|announces?|unveils?|reveals?|sets?|finalizes?)\b.{0,30}\b(?:\d{4}|spring|fall|winter|summer|conference|non-conference|home)\b.{0,20}\b(?:slate|schedule|schedules)\b", re.I)
MAJORSCHED = re.compile(r"\b(nfl|nba|mlb|nhl|wnba|premier league|world cup|masters|olympics|f1|formula|nascar|cfp|college football playoff|ncaa tournament|march madness|super bowl)\b", re.I)
LIVEPOST = re.compile(r"[–—-]\s*live\s*$|\blive:\s|\blive (?:updates?|blog|thread|coverage|q ?& ?a|chat|reaction|commentary|text)\b|\bas it happened\b|\blive (?:results|tracker|scores?|game tracker)\b|\bgame tracker\b|\btop performers\b", re.I)
GOSSIP = re.compile(r"\b(baby bump|red carpet|celeb(?:rity)?[- ]packed|outfit|prada|gucci|met gala|wedding dress|engagement ring|bikini)\b|/athlete-lifestyle/|/highschool|/high-school|/preps?/", re.I)
LIVEURL = re.compile(r"/live/|/liveblog|live-blog|-live-updates|/live-(?:updates|coverage|reaction)|nba\.com/game/[^/]+/(?:blueprint|preview)|/playoff-picture-simulator|/image_[0-9a-f-]+\.html|/game/discuss/", re.I)
LOWSRC = re.compile(r"nfhs", re.I)
WORLDCUP = re.compile(r"\bworld cup\b", re.I)
NOTWC = re.compile(r"\b(ski|skiing|alpine|biathlon|luge|bobsled|skeleton|snowboard|cricket|rugby|speed skating|cross[- ]country|ski jump|freestyle|nordic|curling|t20|odi)\b", re.I)
HSPREP = re.compile(r"\b(khsaa|mhsaa|ihsaa|ihsa|ghsa|fhsaa|ahsaa|lhsaa|tssaa|ohsaa|piaa|vhsl|nchsaa|uil|cif|nfhs|high school|prep (?:football|basketball|wrestling|sports)|hs (?:football|basketball|wrestling))\b", re.I)
HSKEEP = re.compile(r"\b(commit\w*|recruit\w*|signs? with|signing day|five-star|four-star|5-star|4-star|nfl|nba|mlb|nhl|draft|transfer portal)\b", re.I)
NONSPORT = re.compile(r"\b(food pantr\w+|food drive|toy drive|fundrais\w+|canned food|coat drive|blood drive|obituar\w+|school board|city council|road closure|weather forecast|snowfall|power outage|house fire|tesla|cybercab|robotaxi|cyclist (?:injured|killed|struck|hit|dies)|crocodile|shark attack)\b", re.I)
SPORTWORD = re.compile(r"\b(win|wins|won|beat|beats|defeat\w*|lose|loses|lost|game|games|match|season|champion\w*|tournament|coach\w*|player\w*|league|team|teams|final|finals|playoff\w*|medal\w*|olympic\w*|race|racing|title|fight|bout|golf\w*|tennis|swim\w*|gymnast\w*|athlet\w*|rugby|cricket|cycl\w*|rider|ski|skier|skiing|volleyball|lacrosse|wrestl\w*|wwe|aew|marathon runner|sprint\w*|score[sd]?|points|goal|goals|open|cup|grand slam|ranking|ranked|draft|trade[sd]?|sign[sd]?|injur\w*|vs\.?|v\.)\b", re.I)
TONE = re.compile(r"\b(shit\w*|fuck\w*|bullshit|asshole\w*|dumbass|jackass|pervert\w*|scumbag\w*|sleazeball\w*|moron\w*|idiot\w*|imbecile\w*|retard\w*|piss(?:ed)? off|crippled|cripples?)\b", re.I)
FILLER = re.compile(r"\b(scores and recaps|recaps? (?:for|of) (?:every|all)|every week \d+ game|grading (?:every|each|all|the)|grades? (?:for )?every|report cards?|rating every|ranking every|power ranking|pff grades?|grades are (?:live|in)|snap counts?|page \d+ of \d+|predicting|playoff simulator|playoff picture simulator|(?:cfp|playoff|bowl) picks|nba blueprint|how to (?:watch|stream)|where to (?:watch|stream)|game discussion|game thread|who will win|^poll|^(?:the )?\d+ (?:greatest|best|worst|most)|^ranking the|food deals?|freebies|free food|deals fans can get)\b", re.I)
STOCKCOL = re.compile(r"\b(stock (?:market )?report|stock watch|stock up,? stock down|stock risers?|risers? (?:and|&) fallers?|buy,? sell,? hold|grades?:|report card)\b", re.I)
LEAGUEWIDE = re.compile(r"\b(nfl|nba|mlb|nhl|wnba|mls|college football|cfb|ncaa|big ten|sec|acc|big 12|top 25|league|all 32|every team|power rankings?)\b", re.I)
NEWSHOOK = re.compile(r"\b(records?|playoffs?|championship|finals?|historic|history|injur\w*|fired|trade[sd]?|signs?|agrees?|suspend\w*|retire\w*|dies|death|scandal|arrest\w*|ruled out|clinch\w*|eliminat\w*|title|super bowl|world series|stanley cup|mvp|bench\w*|release[sd]?|comeback|upset|streak|milestone)\b", re.I)
MEDIA_OK = re.compile(r"\b(espn|fox sports|fox|nbc|cbs|abc|tnt|amazon|dazn|peacock|paramount|broadcast\w*|rights|ratings|viewership|viewers|network|streaming|tv deal|media deal|sponsor\w*|nil|conference|ncaa|athletic director|commissioner|league|team|teams|owner|franchise|stadium|coach|coaches|players?|athletes?|sports|nfl|nba|mlb|nhl|fifa|ufc|wnba|college sports|anchor|analyst|commentator|announcer|play-by-play|valuation|revenue|tickets?|pricing|sec|big ten|alberts)\b", re.I)
BIZ_OK = re.compile(r"\b(deals?|rights|sales?|sells?|sold|buys?|bought|acquir\w*|acquisition|valuations?|revenues?|profits?|profitable|sponsor\w*|stadiums?|arenas?|ticket\w*|lawsuits?|sues?|sued|antitrust|collective bargaining|cba|lockout|strike|union|labou?r|salary cap|luxury tax|revenue sharing|nil|house settlement|broadcast\w*|ratings|viewership|streaming|network|ipo|invest\w*|private equity|owners?|ownership|franchise|expansion|relocat\w*|betting|sportsbooks?|prediction markets?|kalshi|polymarket|commissioner|realignment|merger|bankruptcy|budget|funding|tax|brands?|advertis\w*|marketing|merch\w*|licens\w*|partnership|ceo|exec|executives?|financ\w*|bonds?|pricing|fees?)\b", re.I)
OPINION = re.compile(r"defector|deadspin", re.I)
# Publishers' own housekeeping posts, not news: sponsor thank-yous, event sign-ups, webinars, newsletters.
# general news that rides in on wide feeds (disasters, celebrity deaths, politics) with no sport in the headline
HARDNEWS = re.compile(r"\b(earthquake|hurricane|tornado|wildfire|flood\w*|tsunami|shooting|gunman|kill(?:s|ed)|dies|died|dead at|death toll|election|senate|congress|lawmakers|dnc|rnc|political convention)\b", re.I)
# Pro wrestling entertainment (WWE, AEW...) stays off the board unless the news is huge: a sale or merger, a death, an arrest.
PROWRES = re.compile(r"\b(wwe|aew|wrestlemania|smackdown|monday night raw|royal rumble|summerslam|survivor series|money in the bank|nxt|tna|njpw|impact wrestling|the bloodline|pro wrestling|professional wrestling|wrestling legend|hall of famer? wrestler|roman reigns|cody rhodes|seth rollins|cm punk|rhea ripley|triple h|stephanie mcmahon|vince mcmahon|tko group)\b", re.I)
PROWRES_BIG = re.compile(r"\b(sold|sells?|sale|selling|buys?|bought|acquir\w*|acquisition|merger|merg(?:e|es|ing)|dies|died|death|dead|passes away|passed away|killed|arrested|charged|indicted|lawsuit|sued)\b", re.I)
# World news riding in on sports feeds: summits, trade talks, diplomacy. A golf club or course named only as the venue doesn't make it sports.
WORLDNEWS = re.compile(r"\b(world leaders|g-?20|g-?7|summit|trade (?:deal|talks|agreement|war)|tariffs?|prime minister|parliament|ceasefire|white house|foreign minister|diplomat\w*|embassy|nato)\b", re.I)
SPORTSHOOK = re.compile(r"\b(sports?|athletes?|teams?|ioc|olympic\w*|fifa|uefa|stadium|arena|league|players?|coach\w*|world cup|games)\b", re.I)
def worldnews(title):
    t = title.lower().replace("’", "'")
    if not WORLDNEWS.search(t): return False
    t2 = re.sub(r"\bgolf (?:club|course|resort)s?\b", " ", t)
    return not SPORTSHOOK.search(t2) and not any(re.search(p, t2) for k, p in KW if k != "other") and not re.search(r"\bgolf\b|tennis|nascar|f1|boxing|ufc", t2)
PROMO = re.compile(r"\b(thank(?:s| you) to our\b.*\bsponsors?|our sponsors|presented by our|register (?:now|today|here)|registration (?:is )?open|webinar|save the date|join us (?:at|for|in)|subscribe (?:now|to)|sign up for|newsletter|sponsored content|partner content|call for (?:nominations|speakers|entries))\b", re.I)
def media_ok(c):
    return any(BIZ_OK.search(i["title"]) and not OPINION.search(i["source"]) for i in c["items"][:5])
def offtopic(title):
    """Politics/business headline with no sport keyword anywhere in it."""
    t = title.lower()
    if not POLITICS.search(t):
        return False
    return not any(re.search(p, t) for _, p in KW)
SPAM2 = re.compile(r"\(\s*(?:[A-Za-z]+\s+)?\d{1,2}[ /]+[A-Za-z]+,?\s+\d{4}\s*\)|\(\s*[A-Za-z]+\s+\d{1,2},?\s+\d{4}\s*\)|\(\s*\d{1,2}/\d{1,2}/\d{2,4}\s*\)")
UA = "Mozilla/5.0 (compatible; SidelineWire/1.0; +https://github.com)"
STOP = set("signing national recruiting class classes 2026 2027 a an the of to in on at for and or vs v with as by is are be from after before over into its it his her their will not out up new says say report reports reportedly per via just".split())

# ---------- config ----------
def load_config():
    cfg = json.load(open(ROOT / "config.json"))
    return cfg

# ---------- fetching ----------
def fetch(feed, timeout, retries=2):
    t0 = time.time(); err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(feed["url"], headers={"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read(3_000_000)
            return feed, parse(data, feed), None, round(time.time() - t0, 1)
        except urllib.error.HTTPError as e:
            err = f"HTTPError: {e.code}"
            if e.code in (429, 503) and attempt < retries:
                time.sleep(8 * (attempt + 1)); continue
            break
        except Exception as e:
            err = f"{type(e).__name__}: {str(e)[:120]}"
            break
    return feed, [], err, round(time.time() - t0, 1)

def tag(el):  # strip namespace
    return el.tag.rsplit("}", 1)[-1].lower()

def parse_date(s):
    if not s: return None
    s = s.strip()
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        try: d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception: return None
    if d.tzinfo is None: d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)

def parse(data, feed):
    root = ET.fromstring(data)
    out = []
    for el in root.iter():
        if tag(el) not in ("item", "entry"): continue
        title = link = date = img = desc = None
        for ch in el:
            t = tag(ch)
            if t == "title": title = "".join(ch.itertext()).strip()
            elif t == "link":
                link = ch.get("href") or (ch.text or "").strip() or link
                if ch.get("rel") not in (None, "alternate") and link and ch.get("href"): 
                    link = link  # keep first
            elif t in ("pubdate", "published", "updated", "date") and not date:
                date = parse_date(ch.text)
            elif not img and ((t == "thumbnail") or (t == "content" and (ch.get("medium") == "image" or (ch.get("type") or "").startswith("image"))) or (t == "enclosure" and (ch.get("type") or "").startswith("image"))) and (ch.get("url") or "").startswith("https://"):
                img = ch.get("url")
            elif t in ("description", "summary") and not desc:
                desc = "".join(ch.itertext())
        src = feed["name"]
        if title and "news.google.com" in feed["url"] and " - " in title:
            title, src = title.rsplit(" - ", 1)
        if desc and "news.google.com" not in feed["url"]:
            d = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", desc))).strip()
            d = re.sub(r"\s*The post .* appeared first on .*$", "", d).strip()
            desc = d[:400] if len(d) >= 50 else None
        else:
            desc = None
        if title and link:
            out.append({"title": html.unescape(re.sub(r"<[^>]+>", "", title)), "link": link.strip(), "date": date,
                        "source": src, "tag": feed.get("tag", "general"), "w": float(feed.get("w", 1)), "img": img, "desc": desc, "gn": "news.google.com" in feed["url"]})
    return out

STRONG_W = re.compile(r"\b(wnba|nwsl|wta|pwhl|unrivaled|women'?s|womens|softball|volleyball|uswnt|lionesses|lpga|lady (?:vols|tigers|rebels|bulldogs|gators|hogs|bears|cougars|jackets|raiders|wolfpack|seminoles|gamecocks))\b", re.I)
def is_w(t): return bool(STRONG_W.search(t))
SOFT = re.compile(r"\b(shares why|explains why|reveals why|why (?:she|he|they) (?:chose|chooses|picked|joined|left|stayed)|chose|opens up|reflects?|weighs in|reacts?|responds?|sounds off|hot take|on caitlin clark|says she|says he)\b", re.I)
def women_page_ok(c):
    if not is_wc(c) or c["n"] < 2: return False
    t = c["rep"]["title"]
    if SOFT.search(t) and c["n"] < 5: return False
    return c["n"] >= 3 or bool(NEWSHOOK.search(t))
def is_wc(c):
    return is_w(c["rep"]["title"]) or sum(is_w(i["title"]) for i in c["items"]) >= max(1, len(c["items"]) // 2)

# ---------- classification ----------
KW = [
 ("nfl", r"\b(nfl|quarterback|touchdown|super bowl|week \d+ (?:picks|preview)|chiefs|eagles|cowboys|packers|patriots|49ers|ravens|bengals|steelers|seahawks|commanders|giants|jets|bills|dolphins|texans|colts|titans|jaguars|broncos|raiders|chargers|rams|cardinals|saints|panthers|falcons|buccaneers|bears|lions|vikings|browns)\b"),
 ("cfb", r"\b(college football|fcs|fbs|rose bowl|sugar bowl|orange bowl|cotton bowl|fiesta bowl|peach bowl|holiday bowl|citrus bowl|coaching carousel|cfp|heisman|ncaa football|sec|big ten|big 12|acc|bowl game|ranked|no\. \d+)\b"),
 ("cbb", r"\b(college basketball|march madness|ncaa tournament|final four|cbb|women'?s basketball|womens basketball|wbb|ncaa women'?s)\b"),
 ("nba", r"\b(nba|wnba|lakers|celtics|warriors|knicks|bucks|heat|spurs|nuggets|suns|clippers|thunder|rockets|mavericks|pistons|cavaliers|pacers|nets|bulls|hawks|magic|wizards|hornets|raptors|grizzlies|pelicans|kings(?! island)|blazers|timberwolves|jazz|76ers|sixers|indiana fever|las vegas aces|new york liberty|minnesota lynx|phoenix mercury|chicago sky|los angeles sparks|seattle storm|atlanta dream|dallas wings|connecticut sun|valkyries|caitlin clark|a'ja wilson)\b"),
 ("nhl", r"\b(nhl|stanley cup|hockey|bruins|rangers|maple leafs|canadiens|oilers|flames|canucks|avalanche|golden knights|kraken|predators|stars|blackhawks|red wings|lightning|panthers|hurricanes|devils|islanders|capitals|penguins|flyers|sabres|senators|minnesota wild|wild(?! card)|blues|jets|ducks|sharks|blue jackets|coyotes|mammoth)\b"),
 ("mlb", r"\b(mlb|world series|yankees|dodgers|mets|red sox|cubs|braves|astros|padres|phillies|orioles|rays|blue jays|guardians|tigers|twins|royals|mariners|rangers|angels|athletics|brewers|reds|pirates|cardinals|giants|rockies|diamondbacks|marlins|nationals|white sox|cy young|al mvp|nl mvp)\b"),
 ("soccer", r"\b(chicago stars|nwsl|women'?s soccer|women'?s college cup|women'?s world cup|lionesses|gotham fc|angel city|premier league|la liga|bundesliga|serie a|champions league|mls|world cup|fifa|uefa|manchester|man city|man utd|man united|liga mx|concacaf|arsenal|chelsea|liverpool|tottenham|real madrid|barcelona|bayern|psg|usmnt|uswnt|nations league|transfer|ligue 1|eredivisie|primeira liga|scottish premiership|efl|fa cup|carabao cup|europa league|conference league|crystal palace|newcastle united|aston villa|everton|brighton|brentford|fulham|west ham|bournemouth|nottingham forest|leeds united|sunderland|rennes|marseille|juventus|inter milan|ac milan|napoli|atletico madrid|dortmund|ajax|kansas city current|orlando pride|portland thorns|washington spirit|san diego wave|seattle reign|racing louisville|houston dash|bay fc)\b"),
 ("other", r"\b(f1|formula 1|formula one|nascar|indycar|motogp|golf|pga|liv golf|tennis|atp|wta|ufc|mma|boxing|olympic|olympics|nba cup|track and field|world athletics|athletics championships?|marathon|darts|swimming|gymnastics|cycling|tour de france|rugby|cricket|volleyball|lacrosse|softball|wrestling|skiing|figure skating|curling)\b"),
]
NICHE = [
 ("darts", r"\bdarts\b|\bpdc\b"),
 ("track", r"track and field|world athletics|athletics championships?|european athletics|marathon|sprinter|diamond league"),
 ("swim", r"swimming|swimmer|aquatics|\bdiving\b"),
 ("gym", r"gymnast"),
 ("cycling", r"cycling|tour de france|cyclist"),
 ("rugby", r"rugby|springboks|all blacks?\b|wallabies|six nations|super rugby|rassie erasmus"),
 ("cricket", r"cricket|the ashes|\bipl\b"),
 ("mma", r"\bufc\b|\bmma\b|boxing|boxer|title fight|heavyweight|tyson fury|anthony joshua|usyk|canelo|terence crawford|naoya inoue|claressa shields|jake paul|frank warren|eddie hearn|matchroom"),
 ("olympics", r"olympic|\bioc\b"),
 ("volleyball", r"volleyball"),
 ("motor", r"\bf1\b|formula 1|formula one|nascar|indycar|motogp|(?<!rolex )grand prix(?! final)|ferrari|red bull racing|aston martin f1|mclaren"),
 ("tennis", r"tennis|\batp\b|\bwta\b|grand slam|australian open|wimbledon|roland garros|french open|davis cup|billie jean king cup|united cup"),
 ("golf", r"\bgolf|\bpga\b|\blpga\b|\bthe masters\b|\bmasters (?:field|invit\w*|berth)|\b20\d\d masters\b|\bq-school\b|\bryder cup\b"),
 ("winter", r"skiing|biathlon|figure skating|speed skating|curling"),
 ("wrestle", r"\bwwe\b|\baew\b|pro wrestling|professional wrestling"),
 ("college", r"lacrosse|wrestling|softball"),
]
NICHE_URL = [("darts", r"/darts/"), ("mma", r"/(boxing|mma|ufc)/"), ("golf", r"/golf/"), ("tennis", r"/tennis/"), ("motor", r"/(formula-?1|f1|motorsport|nascar|indycar|motogp)/"),
             ("cycling", r"/(cycling|pro-cycling)/"), ("rugby", r"/rugby(-union|-league)?/"), ("cricket", r"/cricket/"), ("track", r"/athletics/"),
             ("swim", r"/swimming/"), ("winter", r"/(figure-skating|curling|skiing|alpine-skiing|biathlon)/"), ("olympics", r"/olympics?/"), ("volleyball", r"/volleyball/")]
NICHE_SRC = [("tennis", r"tennis|\batp\b|\bwta\b"), ("golf", r"golf"), ("cycling", r"cycling|velo"), ("mma", r"\bmma\b|ufc|sherdog|boxing|bloody elbow"), ("motor", r"motorsport|formula|\bf1\b|nascar|indycar|crash\.net|autosport|the race"), ("darts", r"darts"), ("cricket", r"cricket|cricinfo|wisden"), ("rugby", r"rugby")]
VBCOLLEGE = re.compile(r"\b(ncaa|college|collegiate|final four|big ten|\bsec\b|\bacc\b|big 12|huskers|cornhuskers|nebraska|pitt|penn state|wisconsin|louisville|stanford|kentucky|creighton|minnesota|purdue|ucla|usc|byu|texas|florida|tennessee|baylor|oregon|arizona state|kansas)\b")
def niche(c):
    # the outlet's own section in the shown headline's link decides first, then the headline's words
    lk = re.sub(r"^https?://[^/]+", "", ((c.get("rep") or c["items"][0]).get("link") or "").lower()).split("?")[0]
    vb = [i["title"].lower() for i in c["items"][:6]]
    if any("volleyball" in t for t in vb) and any(VBCOLLEGE.search(t) for t in vb if "volleyball" in t): return "college"
    for k, pat in NICHE_URL:
        if re.search(pat, lk): return k
    src = ((c.get("rep") or c["items"][0]).get("source") or "").lower()
    for k, pat in NICHE_SRC:
        if re.search(pat, src): return k
    head = (c.get("rep") or c["items"][0])["title"].lower()
    for k, pat in NICHE:
        if re.search(pat, head): return k
    # other headlines in the group count only when most of them agree
    its = c["items"][:6]
    for k, pat in NICHE:
        if len(its) >= 2 and sum(bool(re.search(pat, i["title"].lower())) for i in its) * 2 > len(its): return k
    return None

CTX = {"nhl": r"\b(nhl|hockey|puck|power play|goalie|stanley cup)\b", "nfl": r"\b(nfl|quarterback|touchdown|gridiron|super bowl)\b",
       "mlb": r"\b(mlb|baseball|home run|innings?|pitcher|bullpen)\b", "nba": r"\b(nba|basketball|dunk|three-pointer)\b", "soccer": r"\b(soccer|premier league|mls)\b"}
CLAIM = re.compile(r"\b(biggest|largest|greatest|first time|first ever|records?|all-time|in history|historic|unprecedented|ever)\b", re.I)

# Conference names and rankings fit college basketball as well as football, so they decide nothing alone.
CFB_WEAK = re.compile(r"\b(sec|big ten|big 12|acc|ranked|no\. \d+)\b")
HOOPS = re.compile(r"\b(basketball|hoops|points|rebounds?|assists?|three-pointers?|3-pointers?|buzzer-beater|double-double|triple-double|free throws?|tip-off|guard|forward)\b")
GRIDIRON = re.compile(r"\b(football|touchdowns?|quarterback|qb|yards|rushing|passing|interception|field goal|bowl|cfp|heisman|coaching carousel|kickoff)\b")
def hoops_score(t):
    """A final like 91-78: both sides 45+ is a basketball score."""
    return any(int(a) >= 45 and int(b) >= 45 for a, b in re.findall(r"\b(\d{2,3})-(\d{2,3})\b", t))
def is_hoops(t):
    return bool(HOOPS.search(t) or hoops_score(t)) and not GRIDIRON.search(t)

MLB_COLLEGE_NICKS = {"tigers", "athletics", "cardinals", "rangers", "giants", "pirates"}
COLLEGEISH = re.compile(r"\b(college|university|recruit\w*|commits?|lineman|freshman|athletic director|athletics director|gamecocks|clemson|lsu|auburn|missouri|arkansas|louisville|memphis|ncaa|sec|acc|big ten|big 12)\b")

def url_sport(link):
    # the outlet's own section in the link settles stories a league feed picked up by a shared nickname (Auburn Tigers, Nebraska volleyball)
    p = re.sub(r"^https?://[^/]+", "", (link or "").lower()).split("?")[0]
    if "/volleyball" in p: return "other"
    if re.search(r"/(college-football|ncaaf|cfb)/|/college/[^/]+/football/", p): return "cfb"
    if re.search(r"/(mens-|womens-)?college-basketball/|/college/[^/]+/(mens-|womens-)?basketball/", p): return "cbb"
    m = re.match(r"/(nfl|nba|mlb|nhl)/", p)
    if m: return m.group(1)
    return None

WNBA_RE = re.compile(r"\bwnba\b|indiana fever|\bfever (?:fans|coach|gm|guard|forward|star)|caitlin clark|a'ja wilson|stephanie white|sophie cunningham|las vegas aces|new york liberty|minnesota lynx|phoenix mercury|chicago sky|los angeles sparks|seattle storm|atlanta dream|dallas wings|connecticut sun|valkyries|paige bueckers|angel reese|napheesa collier|breanna stewart", re.I)

def is_wnba(it):
    return bool(WNBA_RE.search(it["title"].replace("\u2019", "'")) or "/wnba" in (it.get("link") or "").lower())

def good_link(u):
    """False for an outlet address that cannot be the story: a broken ESPN id, a widget path, a Google page."""
    u = u or ""
    if not u.startswith("http"): return False
    pu = urllib.parse.urlparse(u)
    h, pth = (pu.hostname or "").lower(), pu.path.lower()
    if "/crossdomain/" in pth: return False
    if h.endswith("espn.com") and "/story/" in pth and not re.search(r"/id/\d+(?:/|$)", pth): return False
    return True

def title_names(t, k):
    t = t.lower()
    return bool(re.search(dict(KW).get(k, r"(?!)"), t) or (k in CTX and re.search(CTX[k], t)))

def names_sport(i, k):
    # the headline or the outlet's section names sport k on its own, whatever feed carried it
    return title_names(i["title"], k) or url_sport(i.get("link")) == k or _classify(dict(i, tag="general")) == k

def classify(it):
    c = _classify(it)
    tl = it["title"].lower()
    if c == "cfb" and not GRIDIRON.search(tl) and ("basketball" in tl or "basketball" in (it.get("link") or "").lower() or re.search(r"\bwomen'?s?\b|\bwomen\u2019s\b", tl)):
        return "cbb"  # December college stories that say basketball, or are about women's teams, are hoops
    d_ = it.get("date")
    if c == "cfb" and d_ and hasattr(d_, "month") and (d_.month in (1, 2, 3) or (d_.month == 12 and d_.day >= 10)) \
            and re.search(r"\bno\. \d+\b", tl) and (len(re.findall(r"\bno\. \d+\b", tl)) >= 2 or re.search(r"\b(first loss|upsets?|upset win|stays? (?:perfect|unbeaten|undefeated)|remains? (?:perfect|unbeaten|undefeated))\b", tl)) \
            and not GRIDIRON.search(tl) and not any(max(int(a), int(b)) < 45 for a, b in re.findall(r"\b(\d{1,3})-(\d{1,3})\b", tl)) and not re.search(r"\b(playoff|quarterfinal|semifinal|national championship|title game|rose|sugar|orange|cotton|fiesta|peach)\b", tl):
        return "cbb"  # after the football regular season, a ranked team's upset or first loss with no bowl or playoff named is a basketball game
    u = url_sport(it.get("link"))
    if u and u != c and c in ("mlb", "nba", "nhl", "nfl", "cfb", "cbb", "other") and (u in ("cfb", "cbb") or not title_names(it["title"], c)): return u  # a college section in the link is the outlet's own word
    # a league feed's story filed in another section of the outlet (TSN's hockey feed carrying /ncaa/ or /motorsports/ pieces)
    segs = re.sub(r"^https?://[^/]+", "", (it.get("link") or "").lower()).split("?")[0].split("/")[1:4]
    sf = next((OTHERSEC[g] for g in segs if g in OTHERSEC), None)  # /olympics/ or /story/sports/olympics/
    if sf and (c == it.get("tag") or it.get("tag") in ("general", "other")) and c in ("mlb", "nba", "nhl", "nfl", "soccer", "cfb", "cbb") and sf != c and not (sf == "ncaa" and c in ("cfb", "cbb")) and not (title_names(CFB_WEAK.sub(" ", tl), c) if c in ("cfb", "cbb") else title_names(it["title"], c)):
        g = _classify(dict(it, tag="general"))
        return "other" if sf == "other" and g in ("cfb", "cbb") else g
    return c

OTHERSEC = {"ncaa": "ncaa", "ncaaf": "ncaa", "ncaab": "ncaa", "college": "ncaa", "college-sports": "ncaa", "motorsports": "other", "auto-racing": "other",
            "indycar": "other", "nascar": "other", "f1": "other", "formula-1": "other", "golf": "other", "tennis": "other", "soccer": "soccer",
            "mma": "other", "boxing": "other", "olympics": "other", "cfl": "other", "rugby": "other", "cricket": "other", "cycling": "other",
            "figure-skating": "other", "curling": "other", "skiing": "other"}

# nicknames only one league uses, so a headline naming one is about that league whatever feed carried it
UNIQUE = {"nfl": {"packers", "patriots", "49ers", "ravens", "bengals", "steelers", "seahawks", "commanders", "texans", "colts", "titans", "jaguars", "broncos", "raiders", "chargers", "buccaneers", "vikings", "browns", "bills", "quarterback", "touchdown", "super bowl"},
          "nhl": {"maple leafs", "canadiens", "oilers", "canucks", "golden knights", "kraken", "blackhawks", "red wings", "islanders", "penguins", "flyers", "sabres", "blue jackets", "stanley cup", "hockey"},
          "nba": {"lakers", "celtics", "knicks", "bucks", "nuggets", "clippers", "mavericks", "pistons", "cavaliers", "pacers", "raptors", "grizzlies", "pelicans", "timberwolves", "76ers", "sixers", "wnba", "indiana fever", "caitlin clark"},
          "soccer": {"uswnt", "usmnt", "nwsl", "chicago stars", "premier league", "champions league", "fifa", "uefa", "concacaf", "mls"},
          "mlb": {"yankees", "dodgers", "mets", "red sox", "cubs", "astros", "padres", "phillies", "orioles", "blue jays", "mariners", "brewers", "rockies", "diamondbacks", "marlins", "white sox", "world series"}}
SRC_HINT = [("nhl", r"hockey|\bnhl\b"), ("other", r"cycling|velo|aquatics|swimming|tennis|golf|\bpga\b|\blpga\b|dp world tour|\batp\b|\bwta\b|motorsport|formula 1|\bmma\b|ufc|boxing|sherdog|darts|cricket|rugby")]

def _classify(it):
    t = it["title"].lower().replace("’", "'").replace("‘", "'")
    base = it["tag"]
    if base in ("media",): return "media"
    if "volleyball" in t: return "other"
    if re.search(r"gymnast|\bwcga\b", t) or "gymnastics" in (it.get("link") or "").lower(): return "other"  # "No. 22 in WCGA poll" is gymnastics, not football
    if re.search(r"\brugby\b|all blacks?\b|springboks|wallabies|six nations|\bcricket\b|\bt20\b|\bipl\b|\bpsl\b|big bash|(?:afghanistan|indian|bangladesh|lanka) premier league|pakistan super league|\bdarts\b", t) and not re.search(r"\b(nfl|nba|nhl|mlb)\b", t): return "other"
    # a golf, tennis, cycling or fight outlet's own headline is about its sport ("birdie on No. 14" is a hole, not a ranking)
    if base in ("other", "general") and re.search(SRC_HINT[1][1], (it.get("source") or "").lower()) and not re.search(r"\b(nfl|nba|nhl|mlb|ncaa|college football)\b", t): return "other"
    if re.search(r"signing day|recruiting class|class of 20\d\d|transfer portal|national letter of intent|\bcommits? to\b", t) and not re.search(r"\b(nba|nfl|nhl|mlb)\b", t):
        return "cbb" if re.search(r"basketball|hoops", t) else "cfb"
    hits = [k for k, pat in KW if not (k == "other" and "nba cup" in t) and re.search(pat, t)]
    if "mlb" in hits and all(m in MLB_COLLEGE_NICKS for m in re.findall(dict(KW)["mlb"], t)) and COLLEGEISH.search(t) and not re.search(r"\b(mlb|pitcher|inning|outfielder|shortstop|spring training|minor league|sign(?:s|ed)?|trade[sd]?)\b", t):
        hits = [k for k in hits if k != "mlb"]  # Clemson Tigers, Arkansas athletics, Louisville Cardinals: a college story, not baseball
    if "cfb" in hits and not GRIDIRON.search(t) and not re.search(dict(KW)["cfb"], CFB_WEAK.sub(" ", t)):
        # only conference or ranking words: college hoops if the feed says so or the headline reads like basketball
        if base == "cbb" or is_hoops(t): hits = ["cbb" if k == "cfb" else k for k in hits]
        elif base not in ("cfb", "general"): hits = [k for k in hits if k != "cfb"] or hits
    if len(hits) > 1:
        # team nicknames shared by leagues (Jets, Giants, Rangers...): the feed's own tag, then sport context words
        # USWNT, NWSL, FIFA: a soccer word beats a shared nickname (Swanson's Chicago Stars are not the Dallas Stars)
        if "soccer" in hits and set(re.findall(dict(KW)["soccer"], t)) & UNIQUE["soccer"] and not re.search(r"\b(nfl|nba|nhl|mlb|wnba)\b", t): return "soccer"
        if base in hits: return base
        # a nickname only one of the leagues uses settles it (Kings and Flyers: the Flyers are hockey, so these Kings are too)
        uq = [k for k in hits if set(re.findall(dict(KW)[k], t)) & UNIQUE.get(k, set())]
        if len(uq) == 1: return uq[0]
        ctx = [k for k in hits if k in CTX and re.search(CTX[k], t)]
        if len(ctx) == 1: return ctx[0]
        cnt = {k: len(set(re.findall(dict(KW)[k], t))) for k in hits}
        top = max(cnt.values())
        hits = [k for k in hits if cnt[k] == top]
    if hits == ["other"]: return "other"  # a named other sport (volleyball, curling) beats a league feed's tag
    if hits:
        # general or mismatched tag -> trust keywords; specific tag wins ties
        # unless the title names the sport's team twice over (city + nickname, two teams, league word)
        if base not in ("general", hits[0]) and len(hits) == 1 and (lambda ms: len(set(ms)) >= 2 or any(" " in m for m in ms))(re.findall(dict(KW)[hits[0]], t)): return hits[0]
        if base not in ("general", hits[0]) and hits[0] in UNIQUE and not title_names(t, base) and (
                re.search(rf"\b{hits[0]}\b", t) or set(re.findall(dict(KW)[hits[0]], t)) & UNIQUE[hits[0]]): return hits[0]
        if base not in ("general", hits[0]) and hits[0] == "soccer" and not title_names(t, base) and set(re.findall(dict(KW)["soccer"], t)) - {"transfer", "world cup", "manchester"}: return "soccer"
        if hits[0] == "soccer" and set(re.findall(dict(KW)["soccer"], t)) <= {"world cup", "transfer"} and any(re.search(p_, (it.get("source") or "").lower()) for k_, p_ in SRC_HINT if k_ == "other"): return "other"
        if base not in ("general", hits[0]): return base
        return hits[0]
    if re.search(r"\bfootball coach\b", t) and re.search(r"\b(state|university|college)\b", t): return "cfb"
    if not GRIDIRON.search(t) and any(max(int(a), int(b)) >= 55 and min(int(a), int(b)) >= 35 for a, b in re.findall(r"\b(\d{2,3})-(\d{2,3})\b", t)) and re.search(r"\b(state|university|college|a&m|beats?|tops?|routs?|holds? off|rolls? past)\b", t): return "cbb"  # a 45+ to 45+ final with no league named is college hoops
    for k_, p_ in SRC_HINT:
        if re.search(p_, (it.get("source") or "").lower()): return k_
    return base if base != "general" else "other"

# ---------- clustering ----------
def norm_tokens(title):
    t = re.sub(r"[^a-z0-9' ]", " ", title.lower().replace("’", "'"))
    t = re.sub(r"'s\b|'(?=\s|$)", "", t)
    return {w for w in t.split() if w not in STOP and len(w) > 1}

IDF = {}  # word -> rarity across today's headlines, filled before clustering
def _w(t): return IDF.get(t, IDF.get("", 1.0))
def sim(a, b):
    """Similarity of two token sets, with rare words (names, places) counting for more than
    common ones (first, half, season, transfer, portal), so two different stories that share
    only stock phrasing don't merge. Merges on high overall overlap, or on several shared
    distinctive tokens (handles very different phrasing)."""
    if not a or not b: return 0.0
    sh = a & b
    i = len(sh)
    if IDF:
        ws, wa, wb = sum(map(_w, sh)), sum(map(_w, a)), sum(map(_w, b))
        j = ws / (wa + wb - ws)
        oc = ws / min(wa, wb)
    else:
        j = i / len(a | b)
        oc = i / min(len(a), len(b))
    s = j * 0.5 + oc * 0.5
    if IDF: i = sum(1 for t in sh if _w(t) >= 3.5)  # only distinctive shared words count toward the boost
    if (i >= 3 and oc >= 0.45) or (i >= 4 and oc >= 0.4): s = max(s, 0.6)
    return s

def set_idf(items):
    df = {}
    for it in items:
        for t in norm_tokens(it["title"]): df[t] = df.get(t, 0) + 1
    n = max(len(items), 1)
    IDF.clear()
    IDF.update({t: math.log((n + 1) / (c + 0.5)) for t, c in df.items()})
    IDF[""] = math.log((n + 1) / 0.5)

SEED_MIN = 0.2
SPORTFAM = {"nfl": "football", "cfb": "football", "nba": "hoops", "cbb": "hoops", "nhl": "hockey", "mlb": "baseball", "soccer": "soccer"}

def cluster(items, thresh):
    clusters = []
    for it in sorted(items, key=lambda x: -x["w"]):
        tk = norm_tokens(it["title"]); it["_tk"] = tk
        best, bs = None, 0
        for c in clusters:
            s = max(sim(tk, m["_tk"]) for m in c["items"])
            # past a few headlines, a loose match must also resemble the group's lead headline,
            # so a chain of near-matches can't drift onto another story
            if s < 0.8 and len(c["items"]) >= 3 and sim(tk, c["items"][0]["_tk"]) < SEED_MIN: continue
            # headlines about two different sports ("five key stories", "trade landing spots") only join on a near-exact match
            if s < 0.8 and SPORTFAM.get(it.get("sport")) and SPORTFAM.get(c["items"][0].get("sport")) and SPORTFAM[it["sport"]] != SPORTFAM[c["items"][0]["sport"]]: continue
            if s > bs: best, bs = c, s
        if best and bs >= thresh:
            best["items"].append(it)
        else:
            clusters.append({"items": [it]})
    return clusters

def named_other(i):
    t = i["title"].lower()
    return bool(re.search(dict(KW)["other"], t) or any(re.search(p, t) for _, p in NICHE) or any(re.search(p, (i.get("link") or "").lower()) for _, p in NICHE_URL))

NOT_TEAM = {"nba", "wnba", "nfl", "nhl", "mlb", "quarterback", "touchdown", "super bowl", "world series", "cy young", "al mvp", "nl mvp", "stanley cup", "hockey", "caitlin clark", "a'ja wilson"}
def game_teams(title, k):
    if k not in ("nba", "nhl", "nfl", "mlb"): return None
    ms = {m for m in re.findall(dict(KW)[k], title.lower().replace("’", "'")) if m not in NOT_TEAM and not m.startswith("week")}
    return frozenset(ms) if len(ms) == 2 else None

COACHMOVE = re.compile(r"\b(?:(?:hires?|hired|fires?|fired|names?|named|parts? ways with|agrees? to|lands?|poaches|poached|replaces?|leaves?|leaving|resigns?|steps? down|taking|takes|to become|expected to (?:be )?(?:hire|name|take)).{0,45}\b(?:head )?(?:coach|manager)\b|(?:head )?(?:coach|manager)\b.{0,45}\b(?:hired|fired|named|leaving|leaves|resigns|steps down|takes? (?:over|the)|taking the|in talks|to leave|expected to)\b|\b(?:acknowledges?|confirms?|denies|in) .{0,25}\btalks\b|coaching (?:search|change|vacancy|carousel)|\bnew head coach\b)", re.I)
ANCHOR = {"espn": 1.15, "cbs": 1.10, "ap": 1.10}

def score(c, now, half_life_h):
    srcs = {pages.fam(i["source"]) for i in c["items"]}
    newest = max((i["date"] for i in c["items"] if i["date"]), default=None)
    age_h = (now - newest).total_seconds() / 3600 if newest else 24
    rec = 0.5 ** (max(age_h, 0) / half_life_h)
    wsum = sum(max(i["w"] for i in c["items"] if pages.fam(i["source"]) == s) for s in srcs)
    base = (math.log2(1 + len(srcs)) * 3 + wsum * 0.6) * (0.25 + rec)
    if any(WORLDCUP.search(i["title"]) and not NOTWC.search(i["title"]) for i in c["items"]): base *= 1.35
    base *= max([ANCHOR[a] for a in srcs if a in ANCHOR] or [1.0])
    if len(srcs) >= 8 and any(COACHMOVE.search(i["title"]) for i in c["items"]): base *= 1.25
    return base

REPWEAK = re.compile(r"^(?:[^:|]{0,40}[:|]\s*)?(?:\d+|two|three|four|five|six|seven|eight|nine|ten) (?:takeaways|things|thoughts|observations|winners|losers|reasons|questions|storylines|stats|keys|plays)\b|\bstuds\b|\bduds\b|\bwinners\b.{0,20}\blosers\b|\b(player of the game|photos?|best of|grades?|winners,? (?:and|&) losers|overreactions?|game balls|takeaways|observations|by the numbers|(?:what|things) we learned|instant reaction|tracker|rumors?)\b", re.I)
def rep(c):
    # prefer a heavy-weight source with a reasonably short title, among headlines that share words with the rest of the group
    its = c["items"]
    if len(its) >= 4:
        # leave out the stragglers that share least with the rest (counting each distinct headline once)
        uniq = list({re.sub(r"[^a-z0-9]", "", i["title"].lower()): norm_tokens(i["title"]) for i in its}.items())
        if len(uniq) >= 4:
            cen = {k: sum(sim(tk, t2) for k2, t2 in uniq if k2 != k) / (len(uniq) - 1) for k, tk in uniq}
            cut = sorted(cen.values())[len(cen) // 4]
            its = [i for i in its if cen[re.sub(r"[^a-z0-9]", "", i["title"].lower())] >= cut] or its
    def weak(i):  # stubs and add-ons make poor headlines for a story
        return len(i["title"].split()) < 5 or bool(REPWEAK.search(i["title"]))
    return sorted(its, key=lambda i: (weak(i), bool(i.get("gn")), -i["w"], len(i["title"])))[0]

# ---------- rendering ----------
def clean_title(t, maxlen=110):
    t = re.sub(r"\s+", " ", t).strip().rstrip(".…")
    t = re.sub(r"\s*[|\-–—]\s*(ESPN|CBS Sports|Yahoo Sports|The Athletic|AP News|NBC Sports|Fox Sports|SI\.com|Bleacher Report).*$", "", t, flags=re.I)
    if len(t) > maxlen: t = t[:maxlen].rsplit(" ", 1)[0].rstrip(",;:-–—'‘\"") + "…"
    return t

BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
GN_HREF = re.compile(r'href="(https://news\.google\.com/(?:rss/)?articles/[^"?]+(?:\?[^"]*)?)"')

def gn_decode(url, timeout=10):
    """The publisher's own address behind a Google News redirect link, or None."""
    m = re.search(r"/articles/([^?/\"]+)", url)
    if not m: return None
    gid = m.group(1)
    try:  # older ids carry the address in base64
        raw = base64.urlsafe_b64decode(gid + "=" * (-len(gid) % 4))
        mm = re.search(rb"https?://[\x21-\x7e]+", raw)
        if mm: return mm.group(0).decode()
    except Exception:
        pass
    req = urllib.request.Request(f"https://news.google.com/articles/{gid}", headers={"User-Agent": BROWSER_UA})
    page = urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "replace")
    sg = re.search(r'data-n-a-sg="([^"]+)"', page); ts = re.search(r'data-n-a-ts="([^"]+)"', page)
    if not (sg and ts): return None
    inner = json.dumps(["garturlreq", [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1], "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0], gid, int(ts.group(1)), sg.group(1)])
    body = urllib.parse.urlencode({"f.req": json.dumps([[["Fbv4je", inner, None, "generic"]]])}).encode()
    req2 = urllib.request.Request("https://news.google.com/_/DotsSplashUi/data/batchexecute", data=body,
                                  headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8", "User-Agent": BROWSER_UA})
    txt = urllib.request.urlopen(req2, timeout=timeout).read().decode("utf-8", "replace")
    url2 = json.loads(json.loads(txt.split("\n\n", 1)[1])[0][2])[1]
    host = urllib.parse.urlparse(url2).hostname or ""
    return url2 if url2.startswith("https://") and "google." not in host else None

def gn_cache(cfg, now):
    """Outlet links decoded in earlier runs (gnlinks.json), keyed by Google News article id."""
    if os.environ.get("GN_CACHE_FILE"):
        try: return json.load(open(os.environ["GN_CACHE_FILE"]))
        except Exception: return {}
    for b_ in (cfg.get("site_url", "").rstrip("/"), os.environ.get("HISTORY_FALLBACK", "").rstrip("/")):
        if not b_: continue
        try:
            with urllib.request.urlopen(f"{b_}/gnlinks.json?{int(now.timestamp())}", timeout=15) as r_:
                return json.loads(r_.read().decode("utf-8"))
        except Exception:
            continue
    return {}

def apply_gn_cache(items, cache):
    """Give Google News items their outlet's own link before sorting, so the outlet's section (/basketball/) counts."""
    n = 0
    for it in items:
        m = re.search(r"news\.google\.com/.*?/articles/([^?/]+)", it.get("link") or "")
        v = cache.get(m.group(1)) if m else None
        u = v.get("u", "") if isinstance(v, dict) else ""
        if u and not good_link(u): it["badlink"] = True  # Google itself sends readers to a page that is not this story
        elif u.startswith("https://") and "google." not in (urllib.parse.urlparse(u).hostname or ""):
            it["link"] = u; n += 1
    return n

def unwrap_gn_links(outdir, prev, now, max_new=220, budget_s=360):
    """Swap Google News redirect links in the written pages for the outlets' own links.
    Decoded links are cached in gnlinks.json between runs; anything not decoded keeps its Google link."""
    cache = {k: v for k, v in (prev or {}).items() if isinstance(v, dict) and now.timestamp() - v.get("t", 0) < 4 * 86400}
    files = [outdir / "index.html"] + sorted(p for p in outdir.glob("*.html") if p.name != "index.html")
    texts = {f: f.read_text() for f in files if f.exists()}
    order = []
    for f, tx in texts.items():
        for u in GN_HREF.findall(tx):
            if u not in order: order.append(u)
    t0, done, fails = time.time(), 0, 0
    for u in order:
        gid = re.search(r"/articles/([^?/]+)", u).group(1)
        if gid in cache or done >= max_new or time.time() - t0 > budget_s or fails >= 15: continue
        try:
            d = gn_decode(u)
            if d: cache[gid] = {"u": d, "t": int(now.timestamp())}
            else: fails += 1
        except urllib.error.HTTPError as e:
            fails += 1
            if e.code == 429: break
        except Exception:
            fails += 1
        done += 1
        time.sleep(0.6)
    swapped = 0
    def sub(m):
        nonlocal swapped
        gid = re.search(r"/articles/([^?/]+)", m.group(1)).group(1)
        if gid in cache and good_link(cache[gid]["u"]):
            swapped += 1
            return 'href="' + html.escape(cache[gid]["u"], quote=True) + '"'
        return m.group(0)
    for f, tx in texts.items():
        new = GN_HREF.sub(sub, tx)
        if new != tx: f.write_text(new)
    (outdir / "gnlinks.json").write_text(json.dumps(cache))
    print(f"google links: {len(order)} on pages, {done} looked up, {fails} failed, {swapped} swapped", file=sys.stderr)

def pick_lead_image(cfg, lead):
    """A user-supplied photo whose keywords match the top story wins; otherwise
    an original sport-matched illustration. Rules live in assets/leads.json:
    [{"keywords": ["chiefs", "mahomes"], "file": "assets/leads/chiefs.jpg"}]"""
    text = lead.get("text", "").lower()  # the headline shown, not every outlet's title (a stray "Twins" put a pitcher on an NFL lead)
    rules = ROOT / "assets" / "leads.json"
    if rules.exists():
        try:
            for r in json.load(open(rules)):
                if any(re.search(r"\b" + re.escape(k.lower()) + r"\b", text) for k in r.get("keywords", [])):
                    p = ROOT / r["file"]
                    if p.exists():
                        mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
                        return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()
        except Exception as e:
            print("leads.json problem:", e, file=sys.stderr)
    lp = ROOT / str(cfg.get("lead_image", ""))
    if cfg.get("lead_image") and lp.is_file():
        mime = "image/png" if lp.suffix.lower() == ".png" else "image/jpeg"
        return f"data:{mime};base64," + base64.b64encode(lp.read_bytes()).decode()
    return ""  # no matching photo: run the lead as text only


def img_width(url):
    """Pixel width of a remote image from its first bytes (JPEG/PNG/WebP/GIF); None if unknown."""
    import urllib.request, struct
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 PregameNotes", "Range": "bytes=0-131071"})
        b = urllib.request.urlopen(req, timeout=8).read(131072)
    except Exception:
        return None
    try:
        if b[:8] == b"\x89PNG\r\n\x1a\n": return struct.unpack(">I", b[16:20])[0]
        if b[:6] in (b"GIF87a", b"GIF89a"): return struct.unpack("<H", b[6:8])[0]
        if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
            k = b[12:16]
            if k == b"VP8X": return 1 + int.from_bytes(b[24:27], "little")
            if k == b"VP8 ": return struct.unpack("<H", b[26:28])[0] & 0x3FFF
            if k == b"VP8L": return 1 + (int.from_bytes(b[21:25], "little") & 0x3FFF)
        if b[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(b):
                if b[i] != 0xFF: i += 1; continue
                m = b[i + 1]
                if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7: i += 2; continue
                ln = struct.unpack(">H", b[i + 2:i + 4])[0]
                if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC): return struct.unpack(">H", b[i + 7:i + 9])[0]
                i += 2 + ln
    except Exception:
        return None
    return None

def best_img(urls, minw):
    """First candidate (publisher's larger variant tried first) that is at least minw pixels wide."""
    for u in urls:
        for v in dict.fromkeys([re.sub(r"/standard/\d+/", "/standard/976/", u), u]):
            w = img_width(v)
            if w and w >= minw: return v
    return None


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", help="directory of local .xml files instead of network (testing)")
    ap.add_argument("--out", default=str(ROOT / "public" / "index.html"))
    ap.add_argument("--reuse", help="items.json from a previous run: re-render without fetching")
    args = ap.parse_args()
    cfg = load_config()
    feeds = json.load(open(ROOT / "feeds.json"))["feeds"]
    now = datetime.now(timezone.utc)

    if args.reuse:
        results = []
    elif args.fixtures:
        results = []
        for f in sorted(Path(args.fixtures).glob("*.xml")):
            feed = {"name": f.stem.replace("_", " "), "url": str(f), "tag": "general", "w": 1.0}
            tg = re.match(r"(.*)__(\w+)__([\d.]+)$", f.stem)
            if tg: feed.update(name=tg.group(1).replace("_", " "), tag=tg.group(2), w=float(tg.group(3)))
            try: results.append((feed, parse(f.read_bytes(), feed), None, 0))
            except Exception as e: results.append((feed, [], str(e), 0))
    else:
        gn = [f for f in feeds if "news.google.com" in f["url"]]
        other = [f for f in feeds if "news.google.com" not in f["url"]]
        def run_gn(chunk):
            out = []
            for f in chunk:
                out.append(fetch(f, cfg.get("timeout", 15)))
                time.sleep(cfg.get("gn_delay", 1.5))
            return out
        lanes = max(1, int(cfg.get("gn_lanes", 1)))
        with ThreadPoolExecutor(max_workers=cfg.get("workers", 24) + lanes) as ex:
            gfs = [ex.submit(run_gn, gn[k::lanes]) for k in range(lanes)]
            results = list(ex.map(lambda f: fetch(f, cfg.get("timeout", 15)), other))
            for gf in gfs:
                results += gf.result()

    report, items = [], []
    cutoff = now - timedelta(hours=cfg.get("max_age_hours", 40))
    for feed, its, err, secs in results:
        fresh = [i for i in its if i["date"] is None or cutoff <= i["date"] <= now + timedelta(hours=2)]
        report.append({"name": feed["name"], "url": feed["url"], "ok": err is None and len(its) > 0,
                       "items": len(its), "fresh": len(fresh), "error": err, "secs": secs})
        items += fresh
    fetched = now
    if args.reuse:
        data = json.load(open(args.reuse))
        report = data["report"]
        items = [dict(i, date=parse_date(i["date"])) for i in data["items"]]
        fetched = parse_date(data["fetched_at"]) or now
    MON = {m: k + 1 for k, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
    for i in items:
        m_ = re.search(r"/(20\d\d)/(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|0?[1-9]|1[0-2])/([0-3]?\d)/", (i.get("link") or "").lower())
        if m_ and i["date"]:
            try:
                mo = MON.get(m_.group(2)) or int(m_.group(2))
                ud = datetime(int(m_.group(1)), mo, int(m_.group(3)), 23, 59, tzinfo=timezone.utc) + timedelta(hours=6)
                if ud < i["date"] - timedelta(hours=1): i["date"] = ud; i["_redated"] = True
            except ValueError:
                pass
    items = [i for i in items if not (i.get("_redated") and i["date"] < cutoff)]
    ok = sum(1 for r in report if r["ok"])
    (ROOT / "feed_report.json").write_text(json.dumps(report, indent=1))
    print(f"feeds ok: {ok}/{len(report)}  items: {len(items)}", file=sys.stderr)
    keep = Path(args.out).parent / "items.json"
    keep.parent.mkdir(parents=True, exist_ok=True)
    keep.write_text(json.dumps({"fetched_at": fetched.isoformat(), "report": report, "items": [dict({k: v for k, v in i.items() if not k.startswith("_")}, date=i["date"].isoformat() if i["date"] else None) for i in items]}))
    if len(items) < cfg.get("min_items", 20):
        print("Too few items; refusing to overwrite the page.", file=sys.stderr); sys.exit(2)

    before = len(items)
    print(f"google links resolved before sorting: {apply_gn_cache(items, gn_cache(cfg, now))}", file=sys.stderr)
    raw_items = list(items)
    base = [i for i in items if len(i["title"]) >= 15 and not SPAM.search(i["title"]) and not SPAM2.search(i["title"]) and not TEAMPAGE.search(i["title"]) and not DATED.search(i["title"]) and not NONLATIN.search(i["title"]) and not FILLER.search(i["title"]) and not TONE.search(i["title"]) and not NONSPORT.search(i["title"]) and not (HSPREP.search(i["title"] + " " + i.get("source","")) and not HSKEEP.search(i["title"])) and not PROMO.search(i["title"]) and not (i.get("gn") and i["tag"] == "other" and not SPORTWORD.search(i["title"])) and not LIVEPOST.search(i["title"]) and not LIVEURL.search(i.get("link") or "") and not GOSSIP.search(i["title"] + " " + (i.get("link") or "")) and not LOCALLIST.search(i["title"]) and not (SCHEDREL.search(i["title"]) and not MAJORSCHED.search(i["title"])) and not LOWSRC.search(i["source"]) and not (STOCKCOL.search(i["title"]) and not LEAGUEWIDE.search(i["title"]))]
    base = [i for i in base if not (PROWRES.search(i["title"]) and not PROWRES_BIG.search(i["title"])) and not worldnews(i["title"])]
    items = [i for i in base if not offtopic(i["title"])]
    beyond_src = [i for i in base if offtopic(i["title"]) and CROSSOVER.search(i["title"])]
    print(f"filtered {before - len(items)} promo/betting items", file=sys.stderr)
    for it in items:
        it["sport"] = classify(it)
    items = [i for i in items if not (i["sport"] == "other" and HARDNEWS.search(i["title"]) and not SPORTWORD.search(i["title"]))]
    # Google News searches for a league return stray world news and columns; keep only those that name the sport or a team
    items = [i for i in items if not (i.get("gn") and i["tag"] in ("mlb", "nba", "nhl", "nfl", "cfb", "cbb", "soccer") and i["sport"] == i["tag"] and not names_sport(i, i["tag"]))]
    # site searches like "site:paper.com sports" also return the paper's general news; keep only headlines that name a sport
    items = [i for i in items if not (i.get("gn") and i["tag"] in ("general", "other") and i["sport"] == "other" and not SPORTWORD.search(i["title"]))]
    items = [i for i in items if not re.match(r"\s*([-–—|:]|title:)", i["title"], re.I) and not re.search(r"\ball articles\b", i["title"], re.I)]
    set_idf(items)
    clusters = cluster(items, cfg.get("cluster_threshold", 0.55))
    for c in clusters:
        # the same wire copy reprinted by several papers is one voice, not many: keep one copy of each identical headline
        firsts = {}
        for i in sorted(c["items"], key=lambda i: (pages.fam(i["source"]) not in ("ap", "reuters", "afp", "cp"), bool(i.get("gn")), -i["w"])):
            firsts.setdefault(re.sub(r"[^a-z0-9]", "", i["title"].lower()), i)
        keep_ids = {id(i) for i in firsts.values()}
        c["items"] = [i for i in c["items"] if id(i) in keep_ids or pages.fam(i["source"]) == pages.fam(firsts[re.sub(r"[^a-z0-9]", "", i["title"].lower())]["source"])]
    for c in clusters:
        c["score"] = score(c, now, cfg.get("half_life_hours", 14))
        r = rep(c); c["rep"] = r
        # an item filed under Other Sports only because nothing in it named a sport doesn't get a vote
        sp = [i["sport"] for i in c["items"] if i["sport"] != "other" or named_other(i)] or [i["sport"] for i in c["items"]]
        # sports the headline itself names (keywords, context words or the outlet's section), not just the feed it came from
        conf = [i["sport"] for i in c["items"] if i["sport"] not in ("other", "media") and names_sport(i, i["sport"])]
        secs = [url_sport(i.get("link")) for i in c["items"]]
        c["sport"] = max(set(sp), key=lambda s: (sp.count(s), conf.count(s), secs.count(s)))  # a tie goes to the sport the headline or the outlet's section names
        if conf and (c["sport"] not in conf if c["sport"] != "other" else len(conf) * 4 >= len(sp)):
            c["sport"] = max(set(conf), key=lambda s: (conf.count(s), secs.count(s)))
        # one stray league tag in a group of untagged headlines (a London paper filing Kane's award under Spurs) doesn't make it that league's story
        if c["sport"] != "other" and sum(i["sport"] not in ("other", "media") for i in c["items"]) * 4 < len(c["items"]) and not conf:
            c["sport"] = "other"
        if c["sport"] == "cfb" and any(i["sport"] == "cbb" or "basketball" in (i.get("link") or "").lower() for i in c["items"]) and not any(GRIDIRON.search(i["title"].lower()) for i in c["items"]):
            c["sport"] = "cbb"  # a basketball feed in the group and no football words anywhere
        if c["sport"] not in ("other", "media") and r["sport"] != c["sport"]:
            # lead with a headline about the group's own sport, not a stray rugby list in a hockey group
            same = [i for i in c["items"] if i["sport"] == c["sport"]]
            if same: c["rep"] = rep(dict(c, items=same))
        c["n"] = len({pages.fam(i["source"]) for i in c["items"]})
    # one game's recaps split into several groups when outlets word them differently: merge groups that name the same two teams
    by_game, gone = {}, set()
    for c in clusters:
        tm = game_teams(c["rep"]["title"], c["sport"])
        if tm: by_game.setdefault((c["sport"], tm), []).append(c)
    for grp in by_game.values():
        if len(grp) < 2: continue
        grp.sort(key=lambda c: -c["score"])
        head = grp[0]
        hd = max((i["date"] for i in head["items"] if i["date"]), default=None)
        for c in grp[1:]:
            cd = max((i["date"] for i in c["items"] if i["date"]), default=None)
            if hd and cd and abs((hd - cd).total_seconds()) <= 20 * 3600:
                head["items"] += c["items"]; gone.add(id(c))
        head["score"] = score(head, now, cfg.get("half_life_hours", 14))
        head["n"] = len({pages.fam(i["source"]) for i in head["items"]})
    clusters = [c for c in clusters if id(c) not in gone]
    clusters = [c for c in clusters if not (c["sport"] in ("other", "media") and HARDNEWS.search(c["rep"]["title"]) and not SPORTWORD.search(c["rep"]["title"]))]
    clusters = [c for c in clusters if not worldnews(c["rep"]["title"]) and not (PROWRES.search(c["rep"]["title"]) and not PROWRES_BIG.search(c["rep"]["title"]))]
    # A landmark event (lockout, work stoppage) is reported in hundreds of differently worded
    # headlines, so it splinters into many small clusters and decays out of the lead.
    # Detect such terms by how many independent outlets use them and lift those clusters.
    EVENT = re.compile(r"\b(lock(?:s|ed)? ?outs?|work stoppage)\b", re.I)
    EVENT_WIDE = re.compile(r"\b(mlb|mlbpa|league|owners?|players association|union|commissioner|manfred|cba|collective bargaining|labor|negotiat\w*|talks|bargaining)\b", re.I)
    ev_cut = now - timedelta(hours=36)
    ev_fams = {}
    for i in items:
        if i["date"] and i["date"] >= ev_cut:
            m_ = EVENT.search(i["title"])
            if m_: ev_fams.setdefault(re.sub(r"\W", "", m_.group(1).lower())[:5], set()).add(pages.fam(i["source"]))
    hot_ev = {k for k, v in ev_fams.items() if len(v) >= cfg.get("event_min_outlets", 20)}
    if hot_ev:
        print("landmark event terms:", {k: len(ev_fams[k]) for k in hot_ev}, file=sys.stderr)
        for c in clusters:
            hits = sum(1 for i in c["items"] if EVENT.search(i["title"]) and re.sub(r"\W", "", EVENT.search(i["title"]).group(1).lower())[:5] in hot_ev)
            if hits and c["n"] >= 4 and (c["n"] >= 8 or any(EVENT_WIDE.search(i["title"]) for i in c["items"])): c["score"] += 200 + 10 * c["n"]; c["evt"] = True
    clusters.sort(key=lambda c: -c["score"])

    def mk(c, maxlen=110):
        r = c["rep"]
        BIG4 = ("nfl", "nba", "nhl", "mlb")
        def off(i):
            us = url_sport(i.get("link"))
            return i.get("badlink") or not good_link(i.get("link")) or (c["sport"] in BIG4 and us in BIG4 and us != c["sport"])
        if off(r):
            # the Thunder-Kings recap pointed at an ESPN football page: front the story with an outlet whose link is the story
            alt = sorted((i for i in c["items"] if i is not r and not off(i)), key=lambda i: (-sim(norm_tokens(i["title"]), norm_tokens(r["title"])), -i["w"]))
            if alt: r = c["rep"] = alt[0]
        if REPWEAK.search(r["title"]):
            # a "6 takeaways" or "winners and losers" list makes a poor headline: front the story with a plain one from the same group
            alt = sorted((i for i in c["items"] if not REPWEAK.search(i["title"]) and not off(i) and len(i["title"].split()) >= 5 and len(i["title"]) <= maxlen + 20),
                         key=lambda i: (bool(i.get("gn")), -sim(norm_tokens(i["title"]), norm_tokens(r["title"])), -i["w"]))
            if alt: r = c["rep"] = alt[0]
        ds = [i["date"] for i in c["items"] if i["date"]]
        newest = int(max(ds).timestamp()) if ds else None
        imgs = [i["img"] for i in sorted(c["items"], key=lambda i: -i["w"]) if i.get("img") and i.get("sport") == c["sport"] and sim(norm_tokens(i["title"]), norm_tokens(c["rep"]["title"])) >= 0.4]
        dek = ""
        if c["n"] >= 2:
            rt = norm_tokens(r["title"])
            for i in sorted(c["items"], key=lambda i: -i["w"]):
                d = i.get("desc")
                if d and not VIEWING.search(d) and sim(norm_tokens(d), rt) < 0.7 and len(norm_tokens(d) & rt) >= 2 and not d.lower().startswith(r["title"][:30].lower()):
                    dek = d if len(d) <= 170 else d[:170].rsplit(" ", 1)[0].rstrip(",;:") + "…"
                    break
        badge = ""
        if c["n"] >= cfg.get("hot_sources", 25): badge = "Top story"
        elif newest and c["n"] >= 10 and now.timestamp() - newest < 3600: badge = "Developing"
        if badge and not coherent(c, r): badge = ""
        return {"link": r["link"], "text": clean_title(r["title"], maxlen), "cluster": c["items"], "n": c["n"], "sport": c["sport"],
                "hot": False, "newest": newest, "niche": niche(c) if c["sport"] == "other" else None,
                "wnba": c["sport"] == "nba" and (is_wnba(r) or sum(is_wnba(i) for i in c["items"]) * 2 >= len(c["items"])),
                "img": imgs[0] if imgs else None, "imgs": imgs[:8], "img_src": {i["img"]: i["source"] for i in c["items"] if i.get("img")}, "dek": dek, "badge": badge,
                "flag": "single source" if (c["n"] < 2 and CLAIM.search(r["title"])) else ""}

    GENERIC_CAPS = {"nfl", "nba", "nhl", "mlb", "ncaa", "college", "football", "basketball", "day", "week", "national", "signing", "top", "class", "final", "game", "season", "news", "report", "report:", "update", "live", "sources", "source", "what", "which", "when", "where", "here", "this", "that", "with", "from", "after", "before", "will", "have"}

    def caps(title):
        ws = re.findall(r"[A-Za-z][A-Za-z'.]+", title)
        return {w.lower().strip(".'") for w in ws if w[0].isupper() and len(w) > 3 and w.lower().strip(".'") not in GENERIC_CAPS}

    def coherent(c, i):
        """The headline's key names must appear in at least half of the cluster, so a broad
        multi-team story (e.g. National Signing Day) is not fronted by one team's headline."""
        if c["n"] < 4: return True
        ks = caps(i["title"])
        if not ks: return True
        low = [i2["title"].lower() for i2 in c["items"]]
        return any(sum(k in t for t in low) >= 0.5 * len(low) for k in ks)

    def short_pick(c, maxlen):
        cand = [i for i in c["items"] if coherent(c, i) and 28 <= len(clean_title(i["title"], 400)) <= maxlen and len(i["title"].split()) >= 4 and not (maxlen <= 62 and (VIEWING.search(i["title"]) or HOSTING.search(i["title"]))) and not (maxlen <= 62 and re.search(r"\b\d{1,3}-\d{1,3}\b", i["title"])) and not (maxlen <= 62 and GAMERESULT.search(i["title"]) and not NEWSHOOK.search(i["title"]))]
        return sorted(cand, key=lambda i: (not (c.get("evt") and re.search(r"lock(?:s|ed)? (?:out|its|the|players)|lockout (?:begins|is on|starts)", i["title"], re.I)), bool(REPWEAK.search(i["title"])), bool(i.get("date") and max((j["date"] for j in c["items"] if j.get("date")), default=i["date"]) - i["date"] > timedelta(hours=12)), bool(i.get("gn")), -i["w"], len(i["title"])))[0] if cand else None

    nh = cfg.get("headline_lines", 2)
    lead_n, lead_w = max(cfg.get("lead_min_sources", 3), 5), cfg.get("lead_min_weight", 1.0)

    # Stickiness: last hour's two lead stories keep their slot unless a challenger beats them by 10%.
    STICKY = 1.10
    prev_leads = []
    for b_ in (cfg.get("site_url", "").rstrip("/"), os.environ.get("HISTORY_FALLBACK", "").rstrip("/")):
        if not b_: continue
        try:
            with urllib.request.urlopen(f"{b_}/sticky.json?{int(now.timestamp())}", timeout=15) as r_:
                prev_leads = json.loads(r_.read().decode("utf-8")).get("titles", []); break
        except Exception:
            continue
    prev_tok = [norm_tokens(t_) for t_ in prev_leads]
    for c in clusters:
        c["inc"] = any(sim(norm_tokens(c["rep"]["title"]), p_) >= 0.5 or any(sim(norm_tokens(i["title"]), p_) >= 0.6 for i in c["items"]) for p_ in prev_tok)
    top_clusters = []
    CAPSTOP = {"The", "A", "An", "In", "On", "At", "To", "For", "Of", "And", "As", "After", "Before", "With", "How", "Why", "What", "Week", "NFL", "NBA", "NHL", "MLB", "NCAA", "Report", "Source", "Sources", "Is", "Are", "Will", "Its", "His", "Her"}
    def caps_of(c):
        ws = set()
        for i in c["items"][:6]:
            ws |= {w.strip("'’s.,:;!?\"()") for w in re.findall(r"\b[A-Z][a-zA-Z'’\.]+(?:\s[A-Z][a-zA-Z'’\.]+)*", i["title"]) for w in w.split()} - CAPSTOP
        if any(re.search(r"\block-?out\b", i["title"], re.I) for i in c["items"][:6]): ws |= {"@lockout1", "@lockout2"}
        return {w for w in ws if len(w) > 2}
    for c in clusters: c["_caps"] = caps_of(c)

    # manual lead pins (assets/leadpin.json): a story Nick names as the biggest leads until its date passes
    try: leadpins = [re.compile(p_["match"], re.I) for p_ in json.loads((ROOT / "assets" / "leadpin.json").read_text()) if p_.get("until", "9999") >= now.astimezone(__import__("zoneinfo").ZoneInfo("America/Chicago")).strftime("%Y-%m-%d") and p_.get("match")]
    except Exception: leadpins = []
    def pinned(c):
        hit = lambda t: any(rx.search(t) for rx in leadpins)
        return 0 if leadpins and (hit(c["rep"]["title"]) or sum(hit(i["title"]) for i in c["items"]) * 3 >= len(c["items"])) else 1

    def choose(strict):
        top, topleft, used = [], [], set()
        top_clusters.clear()
        chosen_caps = []
        ANN = re.compile(r"lock(?:s|ed)? (?:out|its|the|players)|lockout (?:begins|is on|starts)", re.I)
        def announces(c):
            p = short_pick(c, 62) if c.get("evt") else None
            return 0 if p and ANN.search(p["title"]) else 1
        for c in sorted(clusters, key=lambda c: (announces(c), pinned(c), -c["score"] * (STICKY if c.get("inc") else 1))):
            if c["sport"] == "media": continue
            if any(len(c["_caps"] & chosen_caps[k_]) >= 2 for k_ in range(len(chosen_caps))): continue
            trusted = c["n"] >= lead_n and max(i["w"] for i in c["items"]) >= lead_w
            if len(top) < nh and (trusted or not strict):
                p = short_pick(c, 62)
                if p:
                    c["rep"] = p; top.append(mk(c, 62)); top_clusters.append(c); chosen_caps.append(c["_caps"]); used.add(id(c)); continue
            if len(topleft) < 4 and (c["n"] >= 2 or not strict):
                p = short_pick(c, 95)
                if p:
                    c["rep"] = p; topleft.append(mk(c, 95)); chosen_caps.append(c["_caps"]); used.add(id(c))
            if len(top) >= nh and len(topleft) >= 4: break
        return top, topleft, used

    top, topleft, used = choose(True)
    if leadpins: print("lead pin:", top[0]["text"] if top else None, file=sys.stderr)
    if len(top) < nh or len(topleft) < 4:
        top, topleft, used = choose(False)
    for k_, m_ in enumerate(top[:2]):
        m_["img"] = best_img(m_.get("imgs", []), cfg.get("lead_min_px", 600) if k_ == 0 else cfg.get("thumb_min_px", 400))
        m_["img_credit"] = ""
        if m_["img"]:
            for u_, s_ in m_.get("img_src", {}).items():
                if m_["img"] == u_ or m_["img"] == re.sub(r"/standard/\d+/", "/standard/976/", u_):
                    m_["img_credit"] = s_; break
    # "Still big": stories that were huge in the last 72h and are still being covered, plus manual pins (assets/pins.json)
    def _prev_json(name, default):
        for b_ in (cfg.get("site_url", "").rstrip("/"), os.environ.get("HISTORY_FALLBACK", "").rstrip("/")):
            if not b_: continue
            try:
                with urllib.request.urlopen(f"{b_}/{name}?{int(now.timestamp())}", timeout=15) as r_:
                    return json.loads(r_.read().decode("utf-8"))
            except Exception:
                continue
        return default
    still_items = []
    try:
        nowt = int(now.timestamp())
        def _match(c, title):
            tk = norm_tokens(title)
            return sim(norm_tokens(c["rep"]["title"]), tk) >= 0.5 or any(sim(norm_tokens(i["title"]), tk) >= 0.6 for i in c["items"][:12])
        cands = sorted([c for c in clusters if c["sport"] != "media"], key=lambda c: -c["score"])[:8]
        state = [e for e in _prev_json("bigstories.json", []) if isinstance(e, dict) and nowt - e.get("last_big", 0) < 72 * 3600]
        for c in cands:
            if c["n"] < 15: continue
            e = next((e for e in state if _match(c, e["title"])), None)
            if e: e["last_big"] = nowt; e["peak_n"] = max(e.get("peak_n", 0), c["n"])
            else: state.append({"title": c["rep"]["title"], "first": nowt, "last_big": nowt, "peak_n": c["n"], "link": c["rep"]["link"], "text": clean_title(c["rep"]["title"], 90), "sport": c["sport"]})
        picked = []
        try: pins = json.loads((ROOT / "assets" / "pins.json").read_text())
        except Exception: pins = []
        for p_ in pins:
            if p_.get("until", "9999") < now.strftime("%Y-%m-%d"): continue
            rx = re.compile(p_["match"], re.I)
            pool = [c for c in clusters if c["sport"] != "media" and id(c) not in used and (rx.search(c["rep"]["title"]) or any(rx.search(i["title"]) for i in c["items"][:8]))]
            best = max(pool, key=lambda c: c["n"], default=None)
            if best and best["n"] >= 3 and best not in picked: picked.append(best)
        def _static(text, link_, sport="other"):
            return {"link": link_, "text": text, "cluster": [], "n": 0, "sport": sport, "hot": False, "newest": None, "niche": None, "img": None, "imgs": [], "img_src": {}, "dek": "", "badge": "", "flag": ""}
        statics = []
        for p_ in pins:
            if p_.get("until", "9999") < now.strftime("%Y-%m-%d") or not p_.get("link") or not p_.get("title"): continue
            rx = re.compile(p_["match"], re.I)
            # a pin always keeps its line, unless the story is already up top or was picked above
            shown = [c for c in clusters if id(c) in used or c in picked]
            if not any(rx.search(c["rep"]["title"]) or any(rx.search(i["title"]) for i in c["items"][:3]) for c in shown):
                statics.append(dict(_static(p_["title"], p_["link"], p_.get("sport", "other")), pinned=True))
        for e in sorted(state, key=lambda e: -e.get("peak_n", 0)):
            if nowt - e.get("first", nowt) < 8 * 3600: continue
            if any(_match(c, e["title"]) for c in cands): continue
            c = next((c for c in clusters if c["sport"] != "media" and _match(c, e["title"]) and c["n"] >= 4 and id(c) not in used and c not in cands), None)
            if c and c not in picked: picked.append(c)
            elif not c and e.get("link") and e.get("text") and not any(x["link"] == e["link"] for x in statics) and len(statics) + len(picked) < 4:
                statics.append(_static(e["text"], e["link"], e.get("sport", "other")))
        pinned_n = sum(1 for x in statics if x.get("pinned"))
        for c in picked[: max(0, 4 - pinned_n)]:
            still_items.append(mk(c, 90)); used.add(id(c))
        statics.sort(key=lambda x: not x.get("pinned"))
        still_items.extend(statics[: max(0, 4 - len(still_items))])
        (Path(args.out).parent / "bigstories.json").write_text(json.dumps(state))
    except Exception as ex_:
        print("still-big step skipped:", ex_, file=sys.stderr)
    try:
        (Path(args.out).parent / "sticky.json").write_text(json.dumps({"titles": [c["rep"]["title"] for c in top_clusters[:2]]}))
    except Exception:
        pass
    rest = [c for c in clusters if id(c) not in used]
    mcl = [c for c in rest if c["sport"] == "media" and media_ok(c)][: cfg.get("media_items", 8)]
    mused = {id(c) for c in mcl}
    rest = [c for c in rest if id(c) not in mused]
    media = []
    for c in mcl:
        m = mk(c); media.append(m)

    groups = cfg["columns"]  # list of lists of sport keys
    per = cfg.get("items_per_column", 36)
    cols = []
    for g in groups:
        pool = [c for c in rest if c["sport"] in g][: per * 2]
        # interleave by score but cap per sport so one sport can't swallow the column
        cap = max(6, per // max(1, len(g)) + 6)
        cnt, col = {}, []
        for c in pool:
            if cnt.get(c["sport"], 0) >= cap: continue
            cnt[c["sport"]] = cnt.get(c["sport"], 0) + 1
            col.append(c)
            if len(col) >= per: break
        if "other" in g:
            rk = {id(x): n for n, x in enumerate(rest)}
            have = {id(x) for x in col}
            seen_n = {niche(x) for x in col}
            wmin, wslots = cfg.get("wild_min_sources", 2), cfg.get("wild_slots", 6)
            extra = []
            for x in rest:
                if x["sport"] != "other" or id(x) in have or x["n"] < wmin: continue
                nk = niche(x)
                if nk and nk not in seen_n:
                    extra.append(x); seen_n.add(nk)
                if len(extra) >= wslots: break
            if extra:
                col = sorted(col[: max(0, per - len(extra))] + extra, key=lambda x: rk[id(x)])
        items_ = []
        for k, c in enumerate(col):
            m = mk(c)
            if c["n"] >= cfg.get("hot_sources", 5): m["hot"] = True
            items_.append(m)
        cols.append(items_)
    lead = top[0] if top else {"link": "#"}
    lead_img = pick_lead_image(cfg, lead)
    bcl = cluster(beyond_src, cfg.get("cluster_threshold", 0.55))
    for c in bcl:
        c["score"] = score(c, now, cfg.get("half_life_hours", 14)); c["rep"] = rep(c)
        c["sport"] = "other"; c["n"] = len({pages.fam(i["source"]) for i in c["items"]})
    bcl = sorted([c for c in bcl if c["n"] >= 3], key=lambda c: -c["score"])[:2]
    beyond = [mk(c) for c in bcl]
    # ---- audit: how are women's sports faring? (written to audit.json for review) ----
    try:
        pos = {}
        for c in sorted(clusters, key=lambda c: -c["score"]):
            pos[id(c)] = pos.get(c["sport"], 0) + 1
        wc = [c for c in clusters if is_wc(c)]
        def row(c): return {"title": c["rep"]["title"][:120], "sport": c["sport"], "outlets": c["n"], "rank_in_sport": pos[id(c)], "score": round(c["score"], 1)}
        base_ids = {id(i) for i in base}
        dropped = [i["title"][:120] for i in raw_items if is_w(i["title"]) and id(i) not in base_ids]
        tone_dropped = [i["title"][:140] for i in raw_items if TONE.search(i["title"])]
        audit = {
            "generated": now.isoformat(),
            "raw_items": len(raw_items), "raw_women": sum(is_w(i["title"]) for i in raw_items),
            "after_filters": len(items), "women_after_filters": sum(is_w(i["title"]) for i in items),
            "clusters": len(clusters), "women_clusters": len(wc),
            "women_n2": sum(1 for c in wc if c["n"] >= 2), "all_n2": sum(1 for c in clusters if c["n"] >= 2),
            "women_n5": sum(1 for c in wc if c["n"] >= 5), "all_n5": sum(1 for c in clusters if c["n"] >= 5),
            "top_women_clusters": [row(c) for c in sorted(wc, key=lambda c: -c["score"])[:30]],
            "women_dropped_by_filters": dropped[:40],
            "tone_dropped": tone_dropped[:40],
            "women_page": [{"title": c["rep"]["title"][:120], "sport": c["sport"], "n": c["n"], "sources": sorted({i["source"] for i in c["items"]})[:12]} for c in sorted(clusters, key=lambda c: -c["score"]) if women_page_ok(c)][:60],
            "top_all": [{"title": c["rep"]["title"][:110], "sport": c["sport"], "n": c["n"], "score": round(c["score"], 1), "sources": sorted({i["source"] for i in c["items"]})[:25], "members": [[i["source"], i["sport"], i["title"][:100]] for i in c["items"][:int(os.environ.get("BB_MEMBERS", "15"))]]} for c in sorted(clusters, key=lambda c: -c["score"])[:60]],
            "by_sport_women": {k: sum(1 for c in wc if c["sport"] == k) for k in {c["sport"] for c in wc}},
        }
        (Path(args.out).parent / "audit.json").write_text(json.dumps(audit, indent=1))
    except Exception as e:
        print("audit failed:", e, file=sys.stderr)
    css = (ROOT / "style.css").read_text()
    jsf = ROOT / "ticker.js"
    js = jsf.read_text() if jsf.exists() else ""
    stats = {"ok": ok, "total": len(report), "clusters": len(clusters)}
    page = pages.render_index(cfg, cols, lead, top, topleft, stats, now, lead_img, media, beyond, css, js, still_items)
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True); out.write_text(page)
    flt = {k: (lambda c, k=k: c["sport"] == k) for k in ("nfl", "cfb", "nba", "cbb", "mlb", "nhl", "soccer")}
    for k in ("golf", "tennis", "motor"): flt[k] = (lambda c, k=k: c["sport"] == "other" and niche(c) == k)
    flt["more"] = lambda c: c["sport"] == "other"
    flt["women"] = women_page_ok
    try:
        (out.parent / "today.html").write_text(todaypg.render(pages, cfg, stats, now, css, js, todaypg.build(now)))
        (out.parent / "dfo_raw.html").write_text(todaypg.DFO_RAW["html"])
    except Exception as e_:
        print("today page failed:", e_, file=sys.stderr)
    (out.parent / "scores.html").write_text(pages.render_scores(cfg, stats, now, css))
    (out.parent / "about.html").write_text(pages.render_about(cfg, stats, now, css, js, len(feeds), sorted({f['name'] for f in feeds}, key=str.lower)))
    for k, f in flt.items():
        its = [mk(c) for c in clusters if c["sport"] != "media" and f(c)][:48]
        (out.parent / f"{k}.html").write_text(pages.render_sport(cfg, k, its, stats, now, css, js))
    bz = [mk(c) for c in clusters if c["sport"] == "media" and media_ok(c)][:48]
    (out.parent / "business.html").write_text(pages.render_sport(cfg, "business", bz, stats, now, css, js))
    cal = ROOT / "calendar"
    if cal.is_dir():
        import shutil
        shutil.copytree(cal, out.parent / "calendar", dirs_exist_ok=True)
    # ---- history carried forward from the live site: morning editions + lead log ----
    try:
        import urllib.request
        from datetime import timezone as _tz, timedelta as _td
        base_url = cfg.get("site_url", "").rstrip("/")

        def _get(rel):
            # Try the site's own address first; fall back to HISTORY_FALLBACK (the old address)
            # so history survives a move.
            last = None
            for b in (base_url, os.environ.get("HISTORY_FALLBACK", "").rstrip("/")):
                if not b:
                    continue
                try:
                    with urllib.request.urlopen(f"{b}/{rel}?{int(now.timestamp())}", timeout=20) as r:
                        return r.read().decode("utf-8")
                except Exception as e:
                    last = e
            raise last or RuntimeError("no history source")

        def _based(html):
            return html.replace("<head>", '<head><base href="../">', 1)

        from zoneinfo import ZoneInfo as _Z
        local = now.astimezone(_Z("America/Chicago"))
        today = local.strftime("%Y-%m-%d")
        ed_dir = out.parent / "edition"; ed_dir.mkdir(exist_ok=True)
        try: eds = json.loads(_get("edition/editions.json"))
        except Exception: eds = []
        kept = []
        for e in eds[:30]:
            try:
                (ed_dir / f"{e['date']}.html").write_text(_get(f"edition/{e['date']}.html"))
                kept.append(e)
            except Exception:
                pass
        if local.hour in (6, 7) and not any(e["date"] == today for e in kept) and top:
            bar = ('<style>#ticker{display:none!important}.edbar{background:#14130f;color:#f7f4dc;font:500 12px/1.4 Inter,sans-serif;padding:8px 12px;margin:10px 0 0;text-align:center}'
                   '.edbar a{text-decoration:underline}</style><div class="edbar">Morning Edition &middot; ' + local.strftime("%A, %B %-d, %Y") +
                   ' &middot; the front page as of 6 AM CT &middot; <a href="edition/index.html">All editions</a> &middot; <a href="./">Live front page</a></div>')
            snap = _based(page).replace('<div class="wrap">', '<div class="wrap">' + bar, 1)
            (ed_dir / f"{today}.html").write_text(snap)
            kept.insert(0, {"date": today, "lead": lead.get("text", "")})
        kept.sort(key=lambda e: e["date"], reverse=True)
        (ed_dir / "editions.json").write_text(json.dumps(kept))
        rows = "".join(f'<li style="margin:0 0 14px"><a href="edition/{e["date"]}.html" style="font:600 18px/1.3 Newsreader,serif">{datetime.strptime(e["date"], "%Y-%m-%d").strftime("%A, %B %-d, %Y")}</a>'
                       f'<small>{pages.E(e.get("lead", ""))}</small></li>' for e in kept)
        body = ('<h2 class="pagehead">Morning Editions</h2><p class="dek" style="margin-left:0">The front page as it stood at 6 AM Central, saved each day.</p>'
                + (f'<ol style="list-style:none;padding:0;max-width:720px">{rows}</ol>' if rows else '<p class="empty">The first edition will appear after the next 6 AM update.</p>'))
        (ed_dir / "index.html").write_text(_based(pages.shell(cfg, body, now, stats, "", css, "home", title="Morning Editions")))
        # lead log, used by the weekly lead check
        try: log = json.loads(_get("leads.json"))
        except Exception: log = []
        log = [x for x in log if x.get("t", 0) > now.timestamp() - 14 * 86400]
        cur = {"t": int(now.timestamp()), "at": local.strftime("%a %b %-d %-I:%M %p CT"), "text": lead.get("text", ""), "link": lead.get("link", ""),
               "outlets": lead.get("n", 0), "also": [x.get("text", "") for x in top[1:3]]}
        if cur["text"] and (not log or log[-1].get("text") != cur["text"]):
            log.append(cur)
        (out.parent / "leads.json").write_text(json.dumps(log))
    except Exception as ex:
        print(f"history step skipped: {ex}", file=sys.stderr)
    try:
        unwrap_gn_links(out.parent, _prev_json("gnlinks.json", {}), now)
    except Exception as ex:
        print(f"google link step skipped: {ex}", file=sys.stderr)
    print(f"wrote {out} ({len(page)//1024} KB)", file=sys.stderr)

if __name__ == "__main__":
    main()
