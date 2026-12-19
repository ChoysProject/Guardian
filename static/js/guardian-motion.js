// 화면이 열릴 때의 움직임: 카드가 차례로 떠오르고 숫자가 올라간다. 움직임 줄이기를 켠 사람에겐 아무것도 안 한다.
(function () {
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce || document.hidden) return;

  var cards = document.querySelectorAll("#layoutSidenav_content main .kpi, #layoutSidenav_content main .card");
  function settle(card) {
    // 움직이는 동안의 transform 은 카드 안 모달(position: fixed)을 카드에 가둔다. 끝나면 바로 뗀다.
    card.classList.remove("g-rise");
  }
  cards.forEach(function (card, index) {
    card.style.setProperty("--rise-delay", Math.min(index, 12) * 45 + "ms");
    card.classList.add("g-rise");
    card.addEventListener("animationend", function (event) {
      if (event.target === card) settle(card);
    });
  });

  var counters = document.querySelectorAll("[data-countup]");
  var finished = false;
  function finalText(el) {
    return (parseInt(el.dataset.countup, 10) || 0).toLocaleString("ko-KR");
  }
  counters.forEach(function (el) {
    var target = parseInt(el.dataset.countup, 10);
    if (!(target > 0)) return;
    var start = null;
    var duration = 700 + Math.min(target, 500);
    function frame(now) {
      if (finished) return;
      if (start === null) start = now;
      var t = Math.min((now - start) / duration, 1);
      el.textContent = Math.round(target * (1 - Math.pow(1 - t, 3))).toLocaleString("ko-KR");
      if (t < 1) requestAnimationFrame(frame);
    }
    el.textContent = "0";
    requestAnimationFrame(frame);
  });

  // 브라우저가 애니메이션을 멈춰 두면(뒤 탭·절전) 카드가 안 보이고 숫자가 0에 남는다. 늦어도 이때는 다 보이게 한다.
  setTimeout(function () {
    finished = true;
    cards.forEach(settle);
    counters.forEach(function (el) { el.textContent = finalText(el); });
  }, 1600);
})();
