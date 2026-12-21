/* AI Trading Terminal frontend: vanilla JS, no dependencies.
   Data contract lives in terminal/service.py -> snapshot payload. */

(function () {
  "use strict";

  var REFRESH_MS = 10000;
  var QUOTES_MS = 60000;
  var THEME_KEY = "att-theme";
  var MIN_BARS = 30;
  var MAX_BARS = 220;
  var DEFAULT_BARS = 110;
  var state = {
    cfg: null,
    symbol: "BTC/USDT",
    tf: "1h",
    snap: null,
    quotes: {},
    quotesAt: 0,
    reqId: 0,
    hover: null,
    geo: null,
    zoom: DEFAULT_BARS,
    offset: 0,
    pointers: {},
    drag: null,
    pinch: null,
    lastLoadedAt: 0
  };

  function $(id) { return document.getElementById(id); }

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        var v = attrs[k];
        if (v === null || v === undefined || v === false) return;
        if (k === "text") node.textContent = v;
        else if (k === "class") node.className = v;
        else if (k.indexOf("on") === 0) node.addEventListener(k.slice(2), v);
        else node.setAttribute(k, v === true ? "" : v);
      });
    }
    (children || []).forEach(function (c) {
      if (c === null || c === undefined) return;
      node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    });
    return node;
  }

  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }

  // ------------------------------------------------------------- formatting
  function decimals() { return (state.snap && state.snap.decimals) || 2; }

  function fmtNum(v, d) {
    if (v === null || v === undefined || isNaN(v)) return "n/a";
    var dd = d === undefined ? decimals() : d;
    return Number(v).toLocaleString("en-US", { minimumFractionDigits: dd, maximumFractionDigits: dd });
  }

  function fmtPct(v, d) {
    if (v === null || v === undefined || isNaN(v)) return "n/a";
    var dd = d === undefined ? 2 : d;
    if (Math.abs(v) < Math.pow(10, -dd) / 2) return (0).toFixed(dd) + "%";
    return (v > 0 ? "+" : "") + Number(v).toFixed(dd) + "%";
  }

  function chgDirection(v) {
    if (v === null || v === undefined || isNaN(v)) return "flat";
    if (Math.abs(v) < 0.005) return "flat";
    return v > 0 ? "up" : "down";
  }

  function fmtSigned(v, digits) {
    if (v === null || v === undefined || isNaN(v)) return "0.00";
    if (Math.abs(v) < Math.pow(10, -digits) / 2) return (0).toFixed(digits);
    return (v > 0 ? "+" : "") + Number(v).toFixed(digits);
  }

  function fmtUsd(v) {
    if (v === null || v === undefined) return "n/a";
    var abs = Math.abs(v);
    if (abs >= 1e9) return "$" + (v / 1e9).toFixed(2) + "B";
    if (abs >= 1e6) return "$" + (v / 1e6).toFixed(2) + "M";
    if (abs >= 1e3) return "$" + (v / 1e3).toFixed(1) + "K";
    return "$" + v.toFixed(0);
  }

  function fmtCompact(v, d) {
    if (v === null || v === undefined || isNaN(v)) return "n/a";
    var abs = Math.abs(v);
    if (abs >= 1e9) return (v / 1e9).toFixed(2) + "B";
    if (abs >= 1e6) return (v / 1e6).toFixed(2) + "M";
    if (abs >= 1e3) return (v / 1e3).toFixed(1) + "K";
    return Number(v).toFixed(d === undefined ? 1 : d);
  }

  function fmtTime(iso) {
    if (!iso) return "n/a";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return iso;
    return d.toLocaleString("id-ID", {
      day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "UTC"
    }) + " UTC";
  }

  function timeAgo(tsSeconds) {
    if (!tsSeconds) return "";
    var diff = Math.max(0, Math.floor(Date.now() / 1000) - tsSeconds);
    if (diff < 3600) return Math.max(1, Math.floor(diff / 60)) + " menit lalu";
    if (diff < 86400) return Math.floor(diff / 3600) + " jam lalu";
    return Math.floor(diff / 86400) + " hari lalu";
  }

  function clockNow() {
    return new Date().toLocaleTimeString("id-ID", { hour12: false });
  }

  // -------------------------------------------------------------------- theme
  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    var btn = $("themeToggle");
    if (!btn) return;
    var next = theme === "dark" ? "terang" : "gelap";
    btn.setAttribute("aria-label", "Ganti ke tema " + next);
    btn.setAttribute("title", "Ganti ke tema " + next);
    if (state.snap) drawChart();
  }

  function initTheme() {
    var current = document.documentElement.dataset.theme === "light" ? "light" : "dark";
    applyTheme(current);

    var mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: light)") : null;
    if (mq) {
      var onSystemChange = function (ev) {
        var stored = null;
        try { stored = localStorage.getItem(THEME_KEY); } catch (e) { /* ignore */ }
        if (stored !== "light" && stored !== "dark") applyTheme(ev.matches ? "light" : "dark");
      };
      if (mq.addEventListener) mq.addEventListener("change", onSystemChange);
      else if (mq.addListener) mq.addListener(onSystemChange);
    }

    $("themeToggle").addEventListener("click", function () {
      var now = document.documentElement.dataset.theme === "light" ? "light" : "dark";
      var next = now === "light" ? "dark" : "light";
      try { localStorage.setItem(THEME_KEY, next); } catch (e) { /* ignore */ }
      applyTheme(next);
    });
  }

  // ------------------------------------------------------------------- chrome
  function renderTimeframes() {
    var tfs = $("tfTabs");
    clear(tfs);
    state.cfg.timeframes.forEach(function (t) {
      tfs.appendChild(el("button", {
        type: "button",
        "aria-pressed": t.key === state.tf ? "true" : "false",
        text: t.label,
        title: "Timeframe " + t.label,
        onclick: function () { setTf(t.key); }
      }));
    });
  }

  function renderWatchlist() {
    var host = $("watchlist");
    if (!host || !state.cfg) return;
    clear(host);
    state.cfg.groups.forEach(function (group) {
      var syms = state.cfg.symbols.filter(function (s) { return s.group === group; });
      if (!syms.length) return;
      var items = el("div", { class: "wl-items" });
      syms.forEach(function (s) {
        var q = state.quotes[s.key] || null;
        var priceTxt = "—";
        var chgTxt = "";
        var chgCls = "wl-chg flat";
        if (q && q.price !== null && q.price !== undefined) {
          priceTxt = fmtNum(q.price, s.decimals);
          if (q.change_24h_pct !== null && q.change_24h_pct !== undefined) {
            chgTxt = fmtPct(q.change_24h_pct);
            chgCls = "wl-chg " + chgDirection(q.change_24h_pct);
          }
        }
        items.appendChild(el("button", {
          type: "button",
          class: "wl-item",
          "aria-pressed": s.key === state.symbol ? "true" : "false",
          title: q && q.error ? ("Quote gagal: " + q.error) : ("Lihat " + s.key),
          onclick: (function (key) { return function () { setSymbol(key); }; })(s.key)
        }, [
          el("span", { class: "wl-name", text: s.key }),
          el("span", { class: "wl-meta" }, [
            el("span", { class: "wl-price", text: priceTxt }),
            chgTxt ? el("span", { class: chgCls, text: chgTxt }) : null
          ])
        ]));
      });
      host.appendChild(el("div", { class: "wl-group" }, [
        el("div", { class: "wl-group-label", text: group }),
        items
      ]));
    });
  }

  function loadQuotes() {
    fetch("/api/quotes", { cache: "no-store" })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (!data || !data.quotes) return;
        var map = {};
        data.quotes.forEach(function (q) { map[q.key] = q; });
        state.quotes = map;
        state.quotesAt = Date.now();
        renderWatchlist();
      })
      .catch(function () { /* keep the last good quotes; snapshot errors surface in the status line */ });
  }

  function setSymbol(sym) {
    if (sym === state.symbol) return;
    state.symbol = sym;
    state.snap = null;
    state.hover = null;
    state.zoom = DEFAULT_BARS;
    state.offset = 0;
    renderWatchlist();
    clearAnswer();
    load(false);
  }

  function setTf(tf) {
    if (tf === state.tf) return;
    state.tf = tf;
    state.snap = null;
    state.hover = null;
    state.zoom = DEFAULT_BARS;
    state.offset = 0;
    renderTimeframes();
    clearAnswer();
    load(false);
  }

  function setStatus(stateName, text) {
    var node = $("status");
    node.dataset.state = stateName;
    node.textContent = text;
  }

  function showNotice(message, retry) {
    var box = $("notice");
    box.hidden = false;
    box.className = "notice";
    clear(box);
    box.appendChild(el("span", { text: message }));
    if (retry) {
      box.appendChild(el("button", {
        type: "button", text: "Coba lagi",
        onclick: function () { load(false); }
      }));
    }
  }

  function hideNotice() { $("notice").hidden = true; }

  function showLoading(active) {
    $("chartLoading").hidden = !active;
    $("askBtn").disabled = !!active;
  }

  // -------------------------------------------------------------------- load
  function load(silent) {
    var reqId = ++state.reqId;
    if (!silent) {
      showLoading(true);
      setStatus("loading", "Memuat " + state.symbol + " " + state.tf + "…");
    }
    var url = "/api/snapshot?symbol=" + encodeURIComponent(state.symbol) + "&tf=" + encodeURIComponent(state.tf);
    fetch(url, { cache: "no-store" })
      .then(function (res) {
        return res.json().then(function (data) { return { ok: res.ok, status: res.status, data: data }; });
      })
      .then(function (out) {
        if (reqId !== state.reqId) return;
        if (!out.ok || out.data.error) throw new Error(out.data.error || ("HTTP " + out.status));
        state.snap = out.data;
        state.lastLoadedAt = Date.now();
        state.hover = null;
        if (out.data.price !== null && out.data.price !== undefined) {
          state.quotes[out.data.symbol] = {
            key: out.data.symbol, price: out.data.price, change_24h_pct: out.data.change_24h_pct
          };
        }
        renderSnapshot();
        renderWatchlist();
        setStatus("ok", "Diperbarui " + clockNow() + " · " + out.data.source + " · auto 10d");
        if (out.data.notice) showNotice(out.data.notice, false);
        else hideNotice();
      })
      .catch(function (err) {
        if (reqId !== state.reqId) return;
        setStatus("error", "Gagal memuat: " + err.message);
        showNotice("Data tidak bisa diambil: " + err.message, true);
      })
      .then(function () {
        if (reqId === state.reqId) showLoading(false);
      });
  }

  // ------------------------------------------------------------------ render
  function renderSnapshot() {
    var snap = state.snap;
    if (!snap) return;
    $("chartTitle").textContent = snap.symbol;
    $("lastPrice").textContent = fmtNum(snap.price, snap.decimals);
    var chg = $("changePct");
    if (snap.change_24h_pct === null || snap.change_24h_pct === undefined) {
      chg.textContent = ""; chg.className = "chg flat";
    } else {
      chg.textContent = fmtPct(snap.change_24h_pct) + " / 24j";
      chg.className = "chg " + chgDirection(snap.change_24h_pct);
    }
    $("priceMeta").textContent = snap.timeframe
      ? snap.timeframe.toUpperCase() + " · candle " + fmtTime(snap.last_candle_at)
      : "";
    $("chartMeta").textContent = snap.timeframe
      ? snap.source + " · " + snap.structure.bars + " bar · " + (snap.kind === "crypto" ? "order flow aktif" : "candle only")
      : snap.source;

    renderSignal(snap);
    renderIndicators(snap);
    renderFlow(snap);
    renderStructure(snap);
    renderNews(snap.news || []);
    drawChart();
  }

  function renderSignal(snap) {
    var sig = snap.signal;
    var biasEl = $("signalBias"), scoreEl = $("signalScore"), regimeEl = $("signalRegime");
    var kv = $("signalKv"), reasons = $("signalReasons"), cautions = $("signalCautions");
    clear(kv); clear(reasons);
    $("confFill").style.width = "0%";
    cautions.hidden = true; clear(cautions);
    $("disclaimer").textContent = snap.disclaimer || "";

    if (!sig) {
      biasEl.textContent = "N/A"; biasEl.className = "bias neutral";
      scoreEl.textContent = "";
      regimeEl.textContent = "data belum cukup";
      $("confVal").textContent = "—";
      $("scoreMarker").style.left = "50%";
      reasons.appendChild(el("li", { class: "muted", text: "Butuh minimal 60 bar untuk menghitung sinyal." }));
      return;
    }

    biasEl.textContent = sig.bias;
    biasEl.className = "bias " + sig.bias.toLowerCase();
    scoreEl.textContent = "skor " + (sig.score > 0 ? "+" : "") + sig.score;
    regimeEl.textContent = sig.regime;
    $("scoreMarker").style.left = ((sig.score + 100) / 2) + "%";
    $("confFill").style.width = sig.confidence + "%";
    $("confVal").textContent = sig.confidence + "%";

    var rows = [];
    if (sig.stop !== null && sig.stop !== undefined) {
      rows.push(["Entry", fmtNum(sig.entry)]);
      rows.push(["Stop", fmtNum(sig.stop)]);
      rows.push(["TP1 (1:1.5)", fmtNum(sig.tp1)]);
      rows.push(["TP2 (1:2.5)", fmtNum(sig.tp2)]);
    } else {
      rows.push(["Entry", "tunggu"]);
      rows.push(["Stop", "—"]);
      rows.push(["TP1", "—"]);
      rows.push(["TP2", "—"]);
    }
    rows.push(["Support", fmtNum(sig.levels.support)]);
    rows.push(["Resistance", fmtNum(sig.levels.resistance)]);
    rows.forEach(function (r) {
      kv.appendChild(el("dt", { text: r[0] }));
      kv.appendChild(el("dd", { text: r[1] }));
    });

    sig.reasons.forEach(function (r) {
      var imp = r.impact === null ? 0 : r.impact;
      var cls = imp > 0 ? "pos" : imp < 0 ? "neg" : "zero";
      reasons.appendChild(el("li", null, [
        el("div", { class: "r-head" }, [
          el("span", { class: "r-factor", text: r.factor }),
          el("span", { class: "r-impact " + cls, text: (imp > 0 ? "+" : "") + imp })
        ]),
        el("div", { class: "r-detail", text: r.detail || "" })
      ]));
    });

    if (sig.cautions && sig.cautions.length) {
      cautions.hidden = false;
      cautions.appendChild(el("strong", { text: "Catatan risiko" }));
      var ul = el("ul");
      sig.cautions.forEach(function (c) { ul.appendChild(el("li", { text: c })); });
      cautions.appendChild(ul);
    }
  }

  function renderIndicators(snap) {
    var tbody = $("indTable");
    clear(tbody);
    var ind = snap.indicators || {};
    var d = snap.decimals;
    $("indMeta").textContent = snap.kind === "fx" ? "volume forex tidak tersedia" : "";
    if (!snap.timeframe || !Object.keys(ind).length) {
      tbody.appendChild(el("dt", { text: "Status" }));
      tbody.appendChild(el("dd", { text: "tidak dihitung" }));
      return;
    }
    var rows = [
      ["RSI 14", ind.rsi === null || ind.rsi === undefined ? "n/a" : ind.rsi.toFixed(1)],
      ["MACD hist", fmtNum(ind.macd_hist, Math.min(d, 4))],
      ["Bollinger %B", ind.bb_pctb === null || ind.bb_pctb === undefined ? "n/a" : (ind.bb_pctb * 100).toFixed(0) + "%"],
      ["Bollinger width", ind.bb_width === null || ind.bb_width === undefined ? "n/a" : ind.bb_width.toFixed(2) + "%"],
      ["ATR 14", fmtNum(ind.atr, Math.min(d, 4))],
      ["ATR %", ind.atr_pct === null || ind.atr_pct === undefined ? "n/a" : ind.atr_pct.toFixed(2) + "%"],
      ["VWAP vs harga", fmtPct(ind.vwap_dist_pct)],
      ["EMA 20", fmtNum(ind.ema20, Math.min(d, 4))],
      ["EMA 50", fmtNum(ind.ema50, Math.min(d, 4))],
      ["EMA 200", fmtNum(ind.ema200, Math.min(d, 4))]
    ];
    rows.forEach(function (r) {
      tbody.appendChild(el("dt", { text: r[0] }));
      tbody.appendChild(el("dd", { text: r[1] }));
    });
    if (ind.vwap_mode) $("indMeta").textContent = "VWAP " + ind.vwap_mode.split(" (")[0];
  }

  function renderFlow(snap) {
    var body = $("flowBody");
    clear(body);
    var of = snap.orderflow;
    $("flowMeta").textContent = snap.kind === "crypto" ? "Binance spot · real-time" : "tidak tersedia";
    if (!of) {
      body.appendChild(el("div", { class: "empty-state" }, [
        el("strong", { text: "Order book publik tidak ada untuk forex" }),
        "Data gratis Yahoo Finance hanya memberi OHLC; order book dan taker flow antarbank berbayar. Sinyal forex memakai tren, momentum, dan volatilitas dari candle."
      ]));
      return;
    }
    var book = of.book, taker = of.taker;
    var bookTotal = book.bid_usd + book.ask_usd || 1;
    var takerTotal = taker.buy_usd + taker.sell_usd || 1;

    body.appendChild(el("div", { class: "flow-group" }, [
      el("div", { class: "flow-title" }, [
        el("span", { text: "Order book (top 100 level)" }),
        el("span", { class: "mono", text: "imbalance " + fmtSigned(of.book_imbalance, 2) })
      ]),
      el("div", { class: "flow-bar" }, [
        el("span", { class: "bid", style: "width:" + (book.bid_usd / bookTotal * 100).toFixed(1) + "%" }),
        el("span", { class: "ask", style: "width:" + (book.ask_usd / bookTotal * 100).toFixed(1) + "%" })
      ]),
      el("div", { class: "flow-split" }, [
        el("span", { text: "bid " + fmtUsd(book.bid_usd) }),
        el("span", { text: "ask " + fmtUsd(book.ask_usd) })
      ])
    ]));

    body.appendChild(el("div", { class: "flow-group" }, [
      el("div", { class: "flow-title" }, [
        el("span", { text: "Taker flow (" + taker.trades + " trade terakhir)" }),
        el("span", { class: "mono", text: "delta " + fmtSigned(of.taker_delta, 2) })
      ]),
      el("div", { class: "flow-bar" }, [
        el("span", { class: "bid", style: "width:" + (taker.buy_usd / takerTotal * 100).toFixed(1) + "%" }),
        el("span", { class: "ask", style: "width:" + (taker.sell_usd / takerTotal * 100).toFixed(1) + "%" })
      ]),
      el("div", { class: "flow-split" }, [
        el("span", { text: "beli " + fmtUsd(taker.buy_usd) }),
        el("span", { text: "jual " + fmtUsd(taker.sell_usd) })
      ]),
      el("div", { class: "flow-note", text: "Trade besar >= $50k: " + taker.large_buy + " beli, " + taker.large_sell + " jual · jendela " + taker.window_sec + " detik" })
    ]));
  }

  function renderStructure(snap) {
    var body = $("structBody");
    clear(body);
    var st = snap.structure || {};
    var cmc = snap.cmc;
    $("structMeta").textContent = cmc ? "20 bar · CoinMarketCap" : "20 bar terakhir";
    if (!snap.timeframe || st.swing_high === null || st.swing_high === undefined) {
      body.appendChild(el("div", { class: "empty-state", text: "Struktur tidak dihitung untuk data ini." }));
      return;
    }
    var d = snap.decimals;
    var distH = (st.swing_high - snap.price) / snap.price * 100;
    var distL = (st.swing_low - snap.price) / snap.price * 100;
    var rows = [
      ["Swing high 20 bar", fmtNum(st.swing_high, d), fmtPct(distH)],
      ["Swing low 20 bar", fmtNum(st.swing_low, d), fmtPct(distL)],
      ["Harga sekarang", fmtNum(snap.price, d), ""],
      ["Volume bar terakhir", snap.volume > 0 ? fmtCompact(snap.volume, 2) : "tidak tersedia", ""]
    ];
    if (cmc) {
      rows.push(["Market cap", "$" + fmtCompact(cmc.market_cap, 2), cmc.rank ? "peringkat #" + cmc.rank : ""]);
      rows.push(["Volume 24j (CMC)", "$" + fmtCompact(cmc.volume_24h, 2),
        cmc.dominance_pct !== null && cmc.dominance_pct !== undefined ? "dominasi " + Number(cmc.dominance_pct).toFixed(1) + "%" : ""]);
    }
    rows.forEach(function (r) {
      body.appendChild(el("div", { class: "struct-row" }, [
        el("span", { text: r[0] }),
        el("span", null, [
          el("span", { class: "mono", text: r[1] }),
          r[2] ? el("span", { class: "struct-dist", text: r[2] }) : null
        ])
      ]));
    });
  }

  function renderNews(items) {
    var list = $("newsList");
    clear(list);
    if (!items.length) {
      list.appendChild(el("li", { class: "empty-state" }, [
        el("strong", { text: "Belum ada headline" }),
        "RSS tidak mengembalikan item untuk topik ini. Coba lagi beberapa menit."
      ]));
      return;
    }
    items.forEach(function (it) {
      list.appendChild(el("li", null, [
        el("a", { href: it.link, target: "_blank", rel: "noopener noreferrer", text: it.title }),
        el("span", { class: "meta", text: [it.source, timeAgo(it.ts)].filter(Boolean).join(" · ") })
      ]));
    });
  }

  // ------------------------------------------------------------------- chart
  var MONO_FONT = "ui-monospace, Consolas, monospace";

  function palette() {
    var cs = getComputedStyle(document.documentElement);
    function v(name) { return cs.getPropertyValue(name).trim(); }
    return {
      grid: v("--chart-grid"),
      axis: v("--chart-axis"),
      time: v("--chart-time"),
      ema20: v("--accent"),
      ema50: v("--chart-ema50"),
      vwap: v("--chart-vwap"),
      bbFill: v("--chart-bb-fill"),
      bbLine: v("--chart-bb-line"),
      crosshair: v("--chart-crosshair"),
      long: v("--long"),
      short: v("--short"),
      accentInk: v("--accent-ink"),
      muted: v("--muted")
    };
  }

  function drawEmpty(ctx, W, H, message, pal) {
    ctx.fillStyle = pal.muted || "#8b95a2";
    ctx.font = "13px Satoshi, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(message, W / 2, H / 2);
  }

  function timeLabel(ts, tf) {
    var d = new Date(ts * 1000);
    var opts = tf === "1d"
      ? { day: "2-digit", month: "short" }
      : { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" };
    return d.toLocaleString("id-ID", opts);
  }

  function drawChart() {
    var canvas = $("chart");
    var wrap = canvas.parentElement;
    var W = wrap.clientWidth, H = wrap.clientHeight;
    if (!W || !H) return;
    var dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
    var ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    state.geo = null;
    var pal = palette();

    var snap = state.snap;
    if (!snap || !snap.candles || !snap.candles.length) {
      drawEmpty(ctx, W, H, snap ? "Candle intraday tidak tersedia untuk simbol ini." : "Memuat data…", pal);
      return;
    }

    var all = snap.candles, n = all.length;
    var maxBars = Math.min(n, MAX_BARS);
    var minBars = Math.min(MIN_BARS, maxBars);
    var visible = Math.max(minBars, Math.min(Math.round(state.zoom) || DEFAULT_BARS, maxBars));
    var maxOffset = Math.max(0, n - visible);
    var offset = Math.max(0, Math.min(Math.round(state.offset) || 0, maxOffset));
    state.zoom = visible;
    state.offset = offset;
    var start = n - offset - visible;
    var end = start + visible;
    var candles = all.slice(start, end);
    var series = snap.series || {};
    function sliceSeries(key) {
      var arr = series[key] || [];
      return arr.length === n ? arr.slice(start, end) : [];
    }
    var ema20 = sliceSeries("ema20"), ema50 = sliceSeries("ema50");
    var bbU = sliceSeries("bb_upper"), bbL = sliceSeries("bb_lower");
    var vwap = sliceSeries("vwap");

    var padR = 66, padT = 10, padB = 20, padL = 6;
    var plotW = W - padL - padR, plotH = H - padT - padB;

    var min = Infinity, max = -Infinity, maxVol = 0;
    candles.forEach(function (c) {
      if (c.l < min) min = c.l;
      if (c.h > max) max = c.h;
      if (c.v > maxVol) maxVol = c.v;
    });
    // FX feeds carry no volume, so only reserve a volume band when there is data
    var volH = maxVol > 0 ? Math.round(plotH * 0.15) : 0;
    var priceH = plotH - volH - (volH ? 8 : 0);
    var span = max - min || (max * 0.01) || 1;
    min -= span * 0.04;
    max += span * 0.04;

    var slot = plotW / visible;
    function xAt(i) { return padL + (i + 0.5) * slot; }
    function yAt(p) { return padT + (max - p) / (max - min) * priceH; }
    var volTop = padT + priceH + 8;

    // horizontal grid + price axis
    var lastPriceY = padT + (max - snap.price) / (max - min) * priceH;
    ctx.font = "11px " + MONO_FONT;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    for (var g = 0; g <= 4; g++) {
      var price = max - (max - min) * g / 4;
      var yy = Math.round(yAt(price)) + 0.5;
      ctx.strokeStyle = pal.grid;
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(padL, yy); ctx.lineTo(padL + plotW, yy); ctx.stroke();
      // leave room for the last-price pill so it never sits on top of an axis label
      if (Math.abs(yy - lastPriceY) >= 11) {
        ctx.fillStyle = pal.axis;
        ctx.fillText(fmtNum(price, Math.min(snap.decimals, 4)), padL + plotW + 6, yy);
      }
    }

    // time axis
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.fillStyle = pal.time;
    var labelCount = Math.max(2, Math.min(6, Math.floor(plotW / 95)));
    var every = Math.ceil(visible / labelCount);
    for (var i = Math.floor(every / 2); i < visible; i += every) {
      var lx = xAt(i);
      if (lx < 42 || lx > padL + plotW - 42) continue;
      ctx.fillText(timeLabel(candles[i].t, snap.timeframe), lx, padT + plotH + 4);
    }

    // volume
    if (maxVol > 0) {
      ctx.globalAlpha = 0.28;
      candles.forEach(function (c, i) {
        var h = Math.max(1, (c.v / maxVol) * volH);
        ctx.fillStyle = c.c >= c.o ? pal.long : pal.short;
        ctx.fillRect(xAt(i) - Math.max(1, slot * 0.3), volTop + (volH - h), Math.max(1, slot * 0.6), h);
      });
      ctx.globalAlpha = 1;
    }

    // bollinger band
    if ($("ovBb").checked && bbU.length === visible && bbL.length === visible) {
      ctx.beginPath();
      var started = false;
      for (var b = 0; b < visible; b++) {
        if (bbU[b] === null || bbU[b] === undefined) continue;
        if (!started) { ctx.moveTo(xAt(b), yAt(bbU[b])); started = true; }
        else ctx.lineTo(xAt(b), yAt(bbU[b]));
      }
      for (var b2 = visible - 1; b2 >= 0; b2--) {
        if (bbL[b2] === null || bbL[b2] === undefined) continue;
        ctx.lineTo(xAt(b2), yAt(bbL[b2]));
      }
      ctx.closePath();
      ctx.fillStyle = pal.bbFill;
      ctx.fill();
      ctx.strokeStyle = pal.bbLine;
      ctx.lineWidth = 1;
      ctx.beginPath();
      started = false;
      for (var b3 = 0; b3 < visible; b3++) {
        if (bbU[b3] === null || bbU[b3] === undefined) continue;
        if (!started) { ctx.moveTo(xAt(b3), yAt(bbU[b3])); started = true; }
        else ctx.lineTo(xAt(b3), yAt(bbU[b3]));
      }
      ctx.stroke();
      ctx.beginPath();
      started = false;
      for (var b4 = 0; b4 < visible; b4++) {
        if (bbL[b4] === null || bbL[b4] === undefined) continue;
        if (!started) { ctx.moveTo(xAt(b4), yAt(bbL[b4])); started = true; }
        else ctx.lineTo(xAt(b4), yAt(bbL[b4]));
      }
      ctx.stroke();
    }

    // candles
    var bodyW = Math.max(1, Math.min(9, slot * 0.62));
    candles.forEach(function (c, i) {
      var up = c.c >= c.o;
      var color = up ? pal.long : pal.short;
      var x = Math.round(xAt(i)) + 0.5;
      ctx.strokeStyle = color;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x, Math.round(yAt(c.h)) + 0.5);
      ctx.lineTo(x, Math.round(yAt(c.l)) + 0.5);
      ctx.stroke();
      var yO = yAt(c.o), yC = yAt(c.c);
      var top = Math.min(yO, yC), hgt = Math.max(1, Math.abs(yC - yO));
      ctx.fillStyle = color;
      ctx.fillRect(Math.round(x - bodyW / 2), Math.round(top), Math.round(bodyW), Math.round(hgt));
    });

    // overlay lines
    function drawLine(arr, color, width, dash) {
      if (!arr || arr.length !== visible) return;
      ctx.save();
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.setLineDash(dash || []);
      ctx.beginPath();
      var run = false;
      for (var k = 0; k < visible; k++) {
        var v = arr[k];
        if (v === null || v === undefined) { run = false; continue; }
        if (!run) { ctx.moveTo(xAt(k), yAt(v)); run = true; }
        else ctx.lineTo(xAt(k), yAt(v));
      }
      ctx.stroke();
      ctx.restore();
    }
    if ($("ovEma").checked) {
      drawLine(ema20, pal.ema20, 1.3, null);
      drawLine(ema50, pal.ema50, 1.3, null);
    }
    if ($("ovVwap").checked) drawLine(vwap, pal.vwap, 1, [4, 4]);

    // last price line
    var lastY = Math.round(yAt(snap.price)) + 0.5;
    ctx.save();
    ctx.strokeStyle = pal.ema20;
    ctx.setLineDash([3, 3]);
    ctx.beginPath(); ctx.moveTo(padL, lastY); ctx.lineTo(padL + plotW, lastY); ctx.stroke();
    ctx.restore();
    ctx.fillStyle = pal.ema20;
    var label = fmtNum(snap.price, Math.min(snap.decimals, 4));
    ctx.font = "700 11px " + MONO_FONT;
    var lw = ctx.measureText(label).width + 10;
    ctx.fillRect(padL + plotW + 2, lastY - 9, Math.min(padR - 4, lw), 18);
    ctx.fillStyle = pal.accentInk;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(label, padL + plotW + 7, lastY + 0.5);

    state.geo = { padL: padL, padT: padT, plotW: plotW, priceH: priceH, slot: slot, visible: visible,
                  start: start, end: end, n: n, candles: candles, yAt: yAt, xAt: xAt, min: min, max: max, pal: pal };

    updateJumpButton();

    if (state.hover !== null) drawCrosshair();
    else $("chartTip").hidden = true;
  }

  function updateJumpButton() {
    var btn = $("jumpLatest");
    if (btn) btn.hidden = !(state.offset > 0);
  }

  function drawCrosshair() {
    var geo = state.geo;
    if (!geo) return;
    var snap = state.snap;
    var idx = Math.max(0, Math.min(geo.visible - 1, state.hover));
    var c = geo.candles[idx];
    var ctx = $("chart").getContext("2d");
    var x = Math.round(geo.xAt(idx)) + 0.5;

    ctx.save();
    ctx.strokeStyle = geo.pal.crosshair;
    ctx.setLineDash([2, 3]);
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x, geo.padT); ctx.lineTo(x, geo.padT + geo.priceH); ctx.stroke();
    ctx.restore();

    var tip = $("chartTip");
    tip.hidden = false;
    clear(tip);
    tip.appendChild(el("div", { class: "tip-time", text: timeLabel(c.t, snap.timeframe) }));
    var rows = [["O", fmtNum(c.o)], ["H", fmtNum(c.h)], ["L", fmtNum(c.l)], ["C", fmtNum(c.c)]];
    if (c.v > 0) rows.push(["Vol", fmtCompact(c.v, 2)]);
    rows.forEach(function (r) {
      tip.appendChild(el("div", { class: "tip-row" }, [
        el("span", { text: r[0] }),
        el("span", { text: r[1] })
      ]));
    });
    var wrap = $("chartWrap");
    var left = geo.padL + (idx + 0.5) * geo.slot + 14;
    if (left + 170 > wrap.clientWidth) left = geo.padL + (idx + 0.5) * geo.slot - 184;
    tip.style.left = Math.max(4, left) + "px";
    tip.style.top = "12px";
  }

  function onChartMove(ev) {
    var geo = state.geo;
    if (!geo) return;
    var rect = $("chart").getBoundingClientRect();
    var mx = ev.clientX - rect.left;
    var idx = Math.floor((mx - geo.padL) / geo.slot);
    if (idx < 0 || idx >= geo.visible) { onChartLeave(); return; }
    state.hover = idx;
    drawChart();
  }

  function onChartLeave() {
    state.hover = null;
    $("chartTip").hidden = true;
    drawChart();
  }

  // ------------------------------------------------------------- pan & zoom
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

  function clearHover() {
    state.hover = null;
    $("chartTip").hidden = true;
  }

  function zoomTo(nextZoom, clientX) {
    var geo = state.geo;
    if (!geo) return;
    var n = geo.n;
    var maxBars = Math.min(n, MAX_BARS);
    var minBars = Math.min(MIN_BARS, maxBars);
    var nz = clamp(Math.round(nextZoom), minBars, maxBars);
    if (nz === geo.visible) return;
    var rect = $("chart").getBoundingClientRect();
    var mx = clientX - rect.left;
    var idx = clamp(Math.floor((mx - geo.padL) / geo.slot), 0, geo.visible - 1);
    var anchorBar = geo.start + idx;
    var newOffset = n - (anchorBar - idx + nz);
    state.zoom = nz;
    state.offset = clamp(newOffset, 0, Math.max(0, n - nz));
    clearHover();
    drawChart();
  }

  function onPointerDown(ev) {
    if (ev.pointerType === "mouse" && ev.button !== 0) return;
    try { ev.currentTarget.setPointerCapture(ev.pointerId); } catch (e) { /* synthetic events */ }
    ev.currentTarget.classList.add("dragging");
    state.pointers[ev.pointerId] = { x: ev.clientX, y: ev.clientY };
    var ids = Object.keys(state.pointers);
    if (ids.length === 1) {
      state.drag = { id: ev.pointerId, startX: ev.clientX, startOffset: state.offset, moved: false };
    } else if (ids.length === 2) {
      var p1 = state.pointers[ids[0]], p2 = state.pointers[ids[1]];
      state.pinch = { dist: Math.hypot(p1.x - p2.x, p1.y - p2.y) || 1, zoom: state.zoom };
      state.drag = null;
    }
  }

  function onPointerMove(ev) {
    if (!state.pointers[ev.pointerId]) {
      if (!state.drag) onChartMove(ev);
      return;
    }
    state.pointers[ev.pointerId].x = ev.clientX;
    state.pointers[ev.pointerId].y = ev.clientY;

    if (state.pinch && Object.keys(state.pointers).length >= 2) {
      var ids = Object.keys(state.pointers);
      var p1 = state.pointers[ids[0]], p2 = state.pointers[ids[1]];
      var dist = Math.hypot(p1.x - p2.x, p1.y - p2.y) || 1;
      zoomTo(state.pinch.zoom * state.pinch.dist / dist, (p1.x + p2.x) / 2);
      return;
    }
    if (state.drag && state.drag.id === ev.pointerId) {
      var dx = ev.clientX - state.drag.startX;
      if (Math.abs(dx) > 3) state.drag.moved = true;
      if (state.drag.moved && state.geo) {
        var bars = Math.round(dx / state.geo.slot);
        var maxOffset = Math.max(0, state.geo.n - state.geo.visible);
        var next = clamp(state.drag.startOffset + bars, 0, maxOffset);
        if (next !== state.offset) {
          state.offset = next;
          clearHover();
          drawChart();
        }
      }
    }
  }

  function endPointer(ev) {
    delete state.pointers[ev.pointerId];
    if (Object.keys(state.pointers).length < 2) state.pinch = null;
    if (state.drag && state.drag.id === ev.pointerId) state.drag = null;
    if (!Object.keys(state.pointers).length) {
      var cv = $("chart");
      if (cv) cv.classList.remove("dragging");
    }
  }

  function onPointerLeave() {
    if (state.drag || state.pinch) return;
    onChartLeave();
  }

  function onWheel(ev) {
    ev.preventDefault();
    if (!state.geo) return;
    var factor = ev.deltaY < 0 ? 1 / 1.15 : 1.15;
    zoomTo(state.zoom * factor, ev.clientX);
  }

  // --------------------------------------------------------------------- ask
  var CHIPS = ["Ringkasan", "Kenapa sinyalnya begitu?", "RSI dan momentum", "Order flow", "Berita terbaru"];

  function renderChips() {
    var box = $("askChips");
    clear(box);
    CHIPS.forEach(function (c) {
      box.appendChild(el("button", {
        type: "button", text: c,
        onclick: function () { $("askInput").value = c; ask(c); }
      }));
    });
  }

  function clearAnswer() {
    var box = $("askAnswer");
    clear(box);
    box.className = "answer";
    $("askEngine").textContent = "";
  }

  function ask(question) {
    question = (question || "").trim();
    if (!question || !state.snap) return;
    var box = $("askAnswer");
    box.className = "answer pending";
    box.textContent = "Membaca data…";
    $("askBtn").disabled = true;
    var url = "/api/ask?q=" + encodeURIComponent(question) +
      "&symbol=" + encodeURIComponent(state.symbol) + "&tf=" + encodeURIComponent(state.tf);
    fetch(url, { cache: "no-store" })
      .then(function (res) { return res.json().then(function (d) { return { ok: res.ok, data: d }; }); })
      .then(function (out) {
        if (!out.ok || out.data.error) throw new Error(out.data.error || "HTTP error");
        box.className = "answer";
        clear(box);
        box.appendChild(document.createTextNode(out.data.answer));
        var note;
        if (out.data.engine === "llm") {
          note = "dijawab " + (out.data.provider ? out.data.provider + " / " : "") + (out.data.model || "LLM") +
            " · data dari snapshot" + (out.data.cached ? " · jawaban cache" : "");
        } else {
          note = "mesin aturan (tanpa LLM" +
            (out.data.llm_skipped ? ", " + out.data.llm_skipped : "") +
            (out.data.llm_error ? ", LLM gagal: " + out.data.llm_error.slice(0, 80) : "") + ")";
        }
        box.appendChild(el("span", { class: "engine", text: note }));
        $("askEngine").textContent = out.data.engine === "llm"
          ? "engine: llm" + (out.data.provider ? " · " + out.data.provider : "")
          : "engine: rules";
      })
      .catch(function (err) {
        box.className = "answer";
        box.textContent = "Gagal menjawab: " + err.message;
      })
      .then(function () { $("askBtn").disabled = false; });
  }

  // ------------------------------------------------------------------- boots
  function wire() {
    initTheme();
    $("askForm").addEventListener("submit", function (ev) {
      ev.preventDefault();
      ask($("askInput").value);
    });
    var canvas = $("chart");
    canvas.addEventListener("pointerdown", onPointerDown);
    canvas.addEventListener("pointermove", onPointerMove);
    canvas.addEventListener("pointerup", endPointer);
    canvas.addEventListener("pointercancel", endPointer);
    canvas.addEventListener("pointerleave", onPointerLeave);
    canvas.addEventListener("wheel", onWheel, { passive: false });
    $("jumpLatest").addEventListener("click", function () {
      state.offset = 0;
      clearHover();
      drawChart();
    });
    ["ovEma", "ovBb", "ovVwap"].forEach(function (id) {
      $(id).addEventListener("change", drawChart);
    });

    var resizeTimer = null;
    window.addEventListener("resize", function () {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(drawChart, 120);
    });

    setInterval(function () {
      if (!document.hidden) load(true);
    }, REFRESH_MS);

    setInterval(function () {
      if (!document.hidden) loadQuotes();
    }, QUOTES_MS);

    document.addEventListener("visibilitychange", function () {
      if (document.hidden) return;
      if (Date.now() - state.lastLoadedAt > REFRESH_MS) load(true);
      if (Date.now() - state.quotesAt > QUOTES_MS) loadQuotes();
    });

    renderChips();
  }

  function boot() {
    wire();
    fetch("/api/config", { cache: "no-store" })
      .then(function (res) { return res.json(); })
      .then(function (cfg) {
        state.cfg = cfg;
        state.symbol = cfg.defaults.symbol;
        state.tf = cfg.defaults.timeframe;
        renderTimeframes();
        renderWatchlist();
        loadQuotes();
        load(false);
      })
      .catch(function (err) {
        setStatus("error", "Konfigurasi gagal dimuat: " + err.message);
        showNotice("Server tidak merespons /api/config. Jalankan python server.py lalu muat ulang.", true);
      });
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
