// 站內搜尋：讀 search.json，比對中文名、英文名、簡稱、球隊縮寫
(function () {
  var root = document.body.dataset.root || "";
  var input = document.getElementById("q");
  var box = document.getElementById("results");
  if (!input || !box) return;
  var data = null;
  var sel = -1;

  function fold(s) {
    return (s || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[\s.\-]/g, "");
  }
  function load() {
    if (data) return Promise.resolve(data);
    return fetch(root + "search.json").then(function (r) { return r.json(); }).then(function (d) {
      data = d.map(function (x) {
        x.keys = [x.zh, x.en].concat(x.nick || []).map(fold);
        return x;
      });
      return data;
    });
  }
  function href(x) { return root + (x.t === "p" ? "players/" + x.id : "teams/" + x.id) + ".html"; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  function render(list, q) {
    sel = -1;
    if (!q) { box.hidden = true; return; }
    if (!list.length) { box.innerHTML = '<li class="none">找不到「' + esc(q) + '」</li>'; box.hidden = false; return; }
    box.innerHTML = list.slice(0, 12).map(function (x) {
      var en = x.zh !== x.en ? ' <small>' + esc(x.en) + '</small>' : "";
      return '<li><a href="' + href(x) + '"><span>' + esc(x.zh) + en + '</span><small>' + esc(x.sub) + '</small></a></li>';
    }).join("");
    box.hidden = false;
  }

  input.addEventListener("input", function () {
    var raw = input.value.trim(), q = fold(raw);
    if (!q) return render([], "");
    load().then(function (d) {
      var hits = d.filter(function (x) { return x.keys.some(function (k) { return k.indexOf(q) !== -1; }); });
      hits.sort(function (a, b) {
        var sa = a.keys.some(function (k) { return k.indexOf(q) === 0; }) ? 0 : 1;
        var sb = b.keys.some(function (k) { return k.indexOf(q) === 0; }) ? 0 : 1;
        return sa - sb || (a.t === b.t ? 0 : a.t === "t" ? -1 : 1);
      });
      render(hits, raw);
    });
  });
  input.addEventListener("keydown", function (ev) {
    // 注音、倉頡等輸入法選字中按 Enter／方向鍵是在選字，不能拿來跳頁
    if (ev.isComposing || ev.keyCode === 229) return;
    var links = box.querySelectorAll("a");
    if (box.hidden || !links.length) return;
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      ev.preventDefault();
      sel = (sel + (ev.key === "ArrowDown" ? 1 : -1) + links.length) % links.length;
      links.forEach(function (a, i) { a.classList.toggle("sel", i === sel); });
    } else if (ev.key === "Enter") {
      location.href = links[Math.max(sel, 0)].href;
    } else if (ev.key === "Escape") {
      box.hidden = true;
    }
  });
  input.addEventListener("focus", load);
  document.addEventListener("click", function (ev) {
    if (!ev.target.closest(".search")) box.hidden = true;
  });
})();
