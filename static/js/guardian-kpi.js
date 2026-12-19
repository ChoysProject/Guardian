// 현황 KPI 카드의 작은 추이선과 "어제보다" 칩. 추이 차트가 쓰는 요약 API를 일자 단위로 한 번 더 읽는다.
(function () {
  var sparks = document.querySelectorAll("[data-spark]");
  if (!sparks.length) return;

  function sparkPath(values) {
    var max = Math.max.apply(null, values.concat([1]));
    var step = values.length > 1 ? 100 / (values.length - 1) : 100;
    return values.map(function (value, index) {
      var x = (index * step).toFixed(1);
      var y = (30 - (value / max) * 26).toFixed(1);
      return (index ? "L" : "M") + x + " " + y;
    }).join(" ");
  }

  function draw(svg, values) {
    var line = sparkPath(values);
    svg.innerHTML =
      '<path class="kpi-spark-area" d="' + line + ' L100 32 L0 32 Z"></path>' +
      '<path class="kpi-spark-line" d="' + line + '" pathLength="100"></path>';
  }

  // 큰 숫자는 징후 건수, 추이선과 칩은 하루치 로그 줄 수다. 단위가 다르니 칩에 "로그 n줄"을 같이 적는다.
  function delta(el, values) {
    if (values.length < 2) return;
    var today = values[values.length - 1];
    var diff = today - values[values.length - 2];
    el.textContent = diff === 0 ? "어제와 같음" : (diff > 0 ? "▲" : "▼") + Math.abs(diff);
    el.classList.add(diff > 0 ? "up" : diff < 0 ? "down" : "flat");
    var note = el.nextElementSibling;
    if (note) note.textContent = "오늘 로그 " + today.toLocaleString("ko-KR") + "줄";
  }

  fetch("/api/charts/summary?granularity=day", { credentials: "same-origin" })
    .then(function (res) { return res.ok ? res.json() : null; })
    .then(function (data) {
      var timeline = data && data.timeline;
      if (!timeline) return;
      sparks.forEach(function (svg) { draw(svg, timeline[svg.dataset.spark] || []); });
      document.querySelectorAll("[data-delta]").forEach(function (el) { delta(el, timeline[el.dataset.delta] || []); });
    })
    .catch(function () {});
})();
