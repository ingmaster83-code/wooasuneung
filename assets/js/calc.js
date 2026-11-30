(function () {
  var ex = document.getElementById('ex'), sb = document.getElementById('sb'), sc = document.getElementById('sc');
  var out = document.getElementById('out'), lbl = document.getElementById('lbl'), go = document.getElementById('go');
  if (!ex) return;
  var cache = {}, cur = null;
  function fmt(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
  function load(k, cb) {
    if (cache[k]) { cur = cache[k]; return cb(); }
    out.textContent = '자료를 불러오는 중…';
    fetch('/data/' + k + '.json').then(function (r) { return r.json(); }).then(function (j) { cache[k] = j; cur = j; cb(); })
      .catch(function () { out.textContent = '자료를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.'; });
  }
  function fill() {
    var areas = {};
    Object.keys(cur).forEach(function (n) { (areas[cur[n].a] = areas[cur[n].a] || []).push(n); });
    sb.innerHTML = '';
    ['국어', '수학', '영어', '한국사', '사회탐구', '과학탐구', '직업탐구', '제2외국어/한문'].forEach(function (a) {
      if (!areas[a]) return;
      var g = document.createElement('optgroup'); g.label = a;
      areas[a].forEach(function (n) { var o = document.createElement('option'); o.value = n; o.textContent = n; g.appendChild(o); });
      sb.appendChild(g);
    });
    upd();
    out.textContent = '과목을 고르고 점수를 입력하세요.';
  }
  function upd() {
    var s = cur[sb.value];
    lbl.textContent = s && s.abs ? '원점수' : '표준점수';
    sc.placeholder = s && s.abs ? '예: 85' : '예: 130';
  }
  function calc() {
    var s = cur && cur[sb.value], v = parseFloat(sc.value);
    if (!s || isNaN(v)) { out.textContent = '점수를 숫자로 입력하세요.'; return; }
    var grade = 9;
    for (var i = 0; i < s.g.length; i++) { if (v >= s.g[i][1]) { grade = s.g[i][0]; break; } }
    var html = '<b>' + (grade === 9 ? '9등급(8등급 구분점수 미만)' : grade + '등급') + '</b>';
    var c1 = s.g[0];
    html += ' · 1등급 구분점수 ' + c1[1] + '점';
    if (!s.abs && s.d.length) {
      var N = 0, le = 0, ge = 0, same = 0, max = 0;
      s.d.forEach(function (p) { N += p[1]; if (p[0] <= v) le += p[1]; if (p[0] >= v) ge += p[1]; if (p[0] === Math.round(v)) same = p[1]; if (p[0] > max) max = p[0]; });
      html += '<br>추정 백분위 <b>' + (le * 100 / N).toFixed(1) + '</b> · 상위 누적 약 ' + (ge * 100 / N).toFixed(2) + '% (동점자 ' + fmt(same) + '명, 응시 ' + fmt(N) + '명 기준)';
      if (v > max) html += '<br>이 시험의 최고 표준점수(' + max + '점)보다 높은 값입니다. 입력을 확인하세요.';
    }
    out.innerHTML = html;
  }
  ex.addEventListener('change', function () { load(ex.value, fill); });
  sb.addEventListener('change', upd);
  go.addEventListener('click', calc);
  sc.addEventListener('keydown', function (e) { if (e.key === 'Enter') calc(); });
  load(ex.value, fill);
})();
