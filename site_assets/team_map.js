// 球隊總覽地圖：點州或區域按鈕放大，點球隊標記跳出戰績小卡（由 team_map.py 產生的 SVG）
(function () {
  var svg = document.getElementById("usmap");
  if (!svg) return;
  var section = svg.closest(".usmap");
  var wrap = svg.parentNode;
  var card = wrap.querySelector(".map-card");
  var body = card.querySelector(".mc-body");
  var buttons = section.querySelectorAll(".zoom-btns button");
  var full = svg.getAttribute("data-full").split(" ").map(Number);
  var cur = full.slice();
  var anim = null;
  var marks = svg.querySelectorAll(".mk");
  var ASPECT = full[3] / full[2];

  // 標記與文字維持固定的螢幕大小，不隨地圖放大
  function rescale() {
    var w = svg.getBoundingClientRect().width || full[2];
    var s = cur[2] / w;
    for (var i = 0; i < marks.length; i++) marks[i].setAttribute("transform", "scale(" + s + ")");
  }

  // 隊名標籤：放得下才顯示（不壓到其他標籤或球隊標記），擠在一起的就留給小卡
  var labels = svg.querySelectorAll(".mlab");
  var dots = svg.querySelectorAll(".tm circle:not(.hit), .tm rect");  // 只看看得到的標記，不含加大的點擊範圍
  function overlap(a, b) { return a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom; }
  function placeLabels() {
    var view = svg.getBoundingClientRect(), taken = [], i, j;
    var obstacles = [];
    for (i = 0; i < dots.length; i++) obstacles.push({ r: dots[i].getBoundingClientRect(), g: dots[i].closest(".city") });
    function fits(label, city) {
      var b = label.getBoundingClientRect();
      var r = { left: b.left - 2, right: b.right + 2, top: b.top - 1, bottom: b.bottom + 1 };
      if (r.left < view.left || r.right > view.right || r.top < view.top || r.bottom > view.bottom) return null;
      for (var k = 0; k < taken.length; k++) if (overlap(r, taken[k])) return null;
      for (k = 0; k < obstacles.length; k++) if (obstacles[k].g !== city && overlap(r, obstacles[k].r)) return null;
      return r;
    }
    for (i = 0; i < labels.length; i++) labels[i].classList.add("on");
    for (i = 0; i < labels.length; i++) {
      var lab = labels[i], city = lab.closest(".city");
      var x = lab.getAttribute("data-x") || lab.getAttribute("x");
      lab.setAttribute("data-x", x);
      var spot = null;
      for (j = 0; !spot && j < 2; j++) {  // 先放右邊，放不下再試左邊
        lab.setAttribute("x", j ? -x : x);
        lab.setAttribute("text-anchor", j ? "end" : "start");
        spot = fits(lab, city);
      }
      if (spot) taken.push(spot);
      else { lab.setAttribute("x", x); lab.setAttribute("text-anchor", "start"); lab.classList.remove("on"); }
    }
  }

  function setView(v) {
    cur = v;
    svg.setAttribute("viewBox", v.map(function (n) { return n.toFixed(1); }).join(" "));
    rescale();
  }

  function zoomTo(target) {
    hideCard();
    for (var i = 0; i < labels.length; i++) labels[i].classList.remove("on");
    var from = cur.slice(), start = null;
    if (anim) cancelAnimationFrame(anim);
    function step(t) {
      if (start === null) start = t;
      var k = Math.min((t - start) / 450, 1);
      var e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
      setView(from.map(function (a, i) { return a + (target[i] - a) * e; }));
      if (k < 1) anim = requestAnimationFrame(step); else placeLabels();
    }
    anim = requestAnimationFrame(step);
  }

  // 範圍 [x0, y0, x1, y1] → 留邊、維持長寬比的 viewBox（手機畫面小，放得更近）
  function boxView(b) {
    var narrow = wrap.clientWidth < 560, f = narrow ? 1.15 : 1.4, pad = narrow ? 24 : 50;
    var cx = (b[0] + b[2]) / 2, cy = (b[1] + b[3]) / 2;
    var w = Math.max((b[2] - b[0]) * f + pad, narrow ? 140 : 200);
    var h = Math.max((b[3] - b[1]) * f + pad, w * ASPECT);
    w = Math.max(w, h / ASPECT);
    h = w * ASPECT;
    return [cx - w / 2, cy - h / 2, w, h];
  }

  function markButton(btn) {
    for (var i = 0; i < buttons.length; i++) buttons[i].classList.toggle("on", buttons[i] === btn);
  }

  for (var i = 0; i < buttons.length; i++) {
    buttons[i].addEventListener("click", function () {
      var box = this.getAttribute("data-box");
      markButton(this);
      zoomTo(box === "all" ? full.slice() : boxView(box.split(" ").map(Number)));
    });
  }

  svg.querySelector(".states").addEventListener("click", function (ev) {
    var path = ev.target.closest("path");
    if (!path) return;
    markButton(null);
    zoomTo(boxView(path.getAttribute("data-bbox").split(" ").map(Number)));
  });

  function hideCard() { card.hidden = true; }

  function showCard(a) {
    var src = section.querySelector('.map-cards [data-g="' + a.getAttribute("data-g") + '"]');
    if (!src) return;
    body.innerHTML = src.innerHTML;
    card.hidden = false;
    if (wrap.clientWidth < 560) { card.style.left = card.style.top = ""; card.classList.add("sheet"); return; }
    card.classList.remove("sheet");
    var r = a.closest(".city").getBoundingClientRect(), wr = wrap.getBoundingClientRect();
    var x = r.left - wr.left + r.width / 2, y = r.top - wr.top + r.height / 2;
    var left = x + 18, top = y - 20;
    if (left + card.offsetWidth > wrap.clientWidth - 8) left = x - 18 - card.offsetWidth;
    top = Math.max(8, Math.min(top, wrap.clientHeight - card.offsetHeight - 8));
    card.style.left = Math.max(8, left) + "px";
    card.style.top = top + "px";
  }

  svg.querySelector(".cities").addEventListener("click", function (ev) {
    var a = ev.target.closest("a.tm");
    if (!a) return;
    ev.preventDefault();
    showCard(a);
  });
  card.querySelector(".mc-close").addEventListener("click", hideCard);
  document.addEventListener("keydown", function (ev) { if (ev.key === "Escape") hideCard(); });
  document.addEventListener("click", function (ev) {
    if (!card.hidden && !card.contains(ev.target) && !ev.target.closest("a.tm")) hideCard();
  });
  window.addEventListener("resize", function () { rescale(); placeLabels(); });
  rescale();
  placeLabels();
})();
