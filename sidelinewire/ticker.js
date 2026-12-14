(function () {
  var el = document.getElementById("ticker");
  if (!el) return;
  var LEAGUES = [
    ["football/nfl", "NFL"], ["basketball/nba", "NBA"], ["hockey/nhl", "NHL"],
    ["football/college-football", "CFB", "?groups=80&limit=400"], ["basketball/mens-college-basketball", "CBB", "?groups=50&limit=400"],
    ["baseball/mlb", "MLB"], ["soccer/eng.1", "EPL"], ["soccer/usa.1", "MLS"]
  ];
  var BASE = "https://site.api.espn.com/apis/site/v2/sports/";
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
  function name(x) { return (x.team && (x.team.abbreviation || x.team.shortDisplayName)) || "?"; }
  function one(ev) {
    var c = ev.competitions && ev.competitions[0];
    if (!c) return null;
    var t = (ev.status && ev.status.type) || {};
    var h, a;
    (c.competitors || []).forEach(function (x) { if (x.homeAway === "home") h = x; else a = x; });
    if (!h || !a) return null;
    var detail = t.shortDetail || "";
    if (t.state === "pre" && (name(a) === "TBD" || name(h) === "TBD")) return null;
    if (t.state === "pre" && !(new Date(ev.date) - Date.now() < 36 * 3600000)) return null;  // only games in the next day and a half
    if (t.state === "pre") { var d = new Date(ev.date), when = isNaN(d) ? detail : d.toLocaleString("en-US", {timeZone: "America/Chicago", weekday: "short", hour: "numeric", minute: "2-digit"}) + " CT"; return {kind: "next", text: name(a) + " at " + name(h) + " (" + when + ")"}; }
    var score = name(a) + " " + a.score + ", " + name(h) + " " + h.score;
    if (t.state === "in") return {kind: "live", text: score + " (" + detail + ")", an: name(a), as: a.score, hn: name(h), hs: h.score, detail: detail};
    return {kind: "final", text: score + " (" + (t.completed ? "FINAL" : detail) + ")"};
  }
  function row(groups, kinds, badge, cls) {
    var html = "", n = 0;
    groups.forEach(function (g) {
      var items = [];
      kinds.forEach(function (k) { g.items.forEach(function (it) { if (it.kind === k) items.push(it); }); });
      if (!items.length) return;
      html += '<span class="lg">' + esc(g.label) + "</span>";
      items.forEach(function (it) {
        n++;
        html += '<span class="' + (it.kind === "live" ? "live" : "") + '">' + esc(it.text) + "</span> &nbsp;|&nbsp; ";
      });
    });
    if (!n) return "";
    var dur = Math.max(40, Math.round(html.length / 18));
    return '<div class="row ' + cls + '"><span class="badge">' + badge + '</span><div class="win"><div class="track" style="animation-duration:' + dur + 's">' + html + html + "</div></div></div>";
  }
  function grid(groups) {
    var cards = [], n = 0;
    groups.forEach(function (g) {
      g.items.forEach(function (it) {
        if (it.kind !== "live") return;
        n++;
        cards.push('<div class="gc"><div class="lgt">' + esc(g.label) + '</div><div class="tm2"><span>' + esc(it.an) + "</span><b>" + esc(it.as) + '</b></div><div class="tm2"><span>' + esc(it.hn) + "</span><b>" + esc(it.hs) + '</b></div><div class="st">' + esc(it.detail) + "</div></div>");
      });
    });
    if (!n) return "";
    var asof = new Date().toLocaleTimeString("en-US", {timeZone: "America/Chicago", hour: "numeric", minute: "2-digit"}) + " CT";
    return '<div class="sbhead">Live now &middot; ' + n + (n === 1 ? " game" : " games") + ' &middot; as of ' + asof + '</div><div class="sb">' + cards.slice(0, 24).join("") + "</div>";
  }
  var fails = 0;
  function load() {
    fails = 0;
    Promise.all(LEAGUES.map(function (l) {
      return fetch(BASE + l[0] + "/scoreboard" + (l[2] || "")).then(function (r) { return r.json(); }).then(function (j) {
        return {label: l[1], items: (j.events || []).map(one).filter(Boolean)};
      }).catch(function () { fails++; return {label: l[1], items: []}; });
    })).then(function (groups) {
      var live = grid(groups);
      var html = (live || row(groups, ["next"], "NEXT", "nextbar")) + row(groups, ["final"], "FINAL", "finalbar");
      if (fails === LEAGUES.length) html = '<div class="sbhead off">Live scores unavailable right now &middot; <a href="https://www.espn.com/scoreboard" rel="noopener">ESPN scoreboard</a></div>';
      if (!html) { el.style.display = "none"; return; }
      el.style.display = "block";
      el.innerHTML = html;
    });
  }
  load();
  setInterval(load, 60000);
})();
