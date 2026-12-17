// 球員總覽、排行榜共用：分類分頁按鈕 + 點欄位標題排序（沒有 JavaScript 時全部內容照樣顯示）
(function () {
  // ---- 分頁：按鈕 data-tab 對應 section.role[data-role]；"all" 顯示全部；網址 #代號 可直接開到該分類 ----
  var bar = document.querySelector(".tabs");
  if (bar) {
    var buttons = bar.querySelectorAll("button");
    var sections = document.querySelectorAll("section.role");
    var show = function (key, push) {
      var found = false;
      for (var i = 0; i < buttons.length; i++) {
        var on = buttons[i].getAttribute("data-tab") === key;
        buttons[i].classList.toggle("on", on);
        buttons[i].setAttribute("aria-pressed", on);
        found = found || on;
      }
      if (!found) return false;
      for (var j = 0; j < sections.length; j++) sections[j].hidden = key !== "all" && sections[j].getAttribute("data-role") !== key;
      if (push) history.replaceState(null, "", key === buttons[0].getAttribute("data-tab") ? location.pathname : "#" + key);
      return true;
    };
    bar.addEventListener("click", function (ev) {
      var b = ev.target.closest("button");
      if (b) show(b.getAttribute("data-tab"), true);
    });
    if (!show(location.hash.slice(1))) show(buttons[0].getAttribute("data-tab"));
  }

  // ---- 排序：td 的 data-v 是數值或文字；空值永遠排最後 ----
  function sortBy(table, col, asc) {
    var tbody = table.tBodies[0], rows = Array.prototype.slice.call(tbody.rows);
    rows.sort(function (a, b) {
      var x = a.cells[col].getAttribute("data-v"), y = b.cells[col].getAttribute("data-v");
      x = x === null ? a.cells[col].textContent : x;
      y = y === null ? b.cells[col].textContent : y;
      if (x === "" || y === "") return x === y ? 0 : x === "" ? 1 : -1;
      var nx = Number(x), ny = Number(y);
      var c = !isNaN(nx) && !isNaN(ny) ? nx - ny : x.localeCompare(y, "zh-Hant");
      return asc ? c : -c;
    });
    rows.forEach(function (r) { tbody.appendChild(r); });
    var ths = table.tHead.rows[0].cells;
    for (var i = 0; i < ths.length; i++) ths[i].removeAttribute("aria-sort");
    ths[col].setAttribute("aria-sort", asc ? "ascending" : "descending");
  }
  var tables = document.querySelectorAll("table.sortable");
  for (var t = 0; t < tables.length; t++) {
    (function (table) {
      var ths = table.tHead.rows[0].cells;
      for (var i = 0; i < ths.length; i++) {
        ths[i].tabIndex = 0;
        (function (col) {
          var go = function () {
            var cur = ths[col].getAttribute("aria-sort");
            // 第一次點：文字欄由小到大，數字欄由大到小（防禦率、WHIP 例外，越小越好）
            var first = /防禦率|WHIP|球員|球隊|守位|母隊|層級|所屬/.test(ths[col].textContent);
            sortBy(table, col, cur ? cur !== "ascending" : first);
          };
          ths[col].addEventListener("click", go);
          ths[col].addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); go(); } });
        })(i);
        var d = ths[i].getAttribute("data-default");
        if (d) sortBy(table, i, d === "asc");
      }
    })(tables[t]);
  }
})();
