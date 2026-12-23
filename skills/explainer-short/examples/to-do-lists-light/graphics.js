// 1. a list that grows too long (0 - 3)
scene(0, 3, WIN('list', 90, 600, 900, 340, 'Today', [0, 1, 2, 3, 4, 5].map(i =>
  `<div class="a r" style="left:${44 + (i % 2) * 420}px;top:${88 + (i >> 1) * 80}px;width:390px;height:58px;border-radius:16px;background:var(--soft)">
     <div class="a" style="left:16px;top:16px;width:26px;height:26px;border-radius:8px;border:3px solid #C9CDD1"></div>
     <div class="a" style="left:60px;top:20px;width:${250 - (i * 47) % 110}px;height:18px;border-radius:9px;background:#C9CDD1"></div></div>`).join('')) +
  TAG('more', 640, 850, '+ 14 more'), (t, $, $$) => {
  $$('.r').forEach((e, i) => rise(e, t, .15 + i * .16, 40));
  slam($('#more'), t, 1.7);
}, { title: ['Your to-do list', 'is too long'], sub: '(start with three)' });

// 2. start with three (5 - 9)
scene(5, 9, WIN('three', 90, 330, 900, 540, 'Today', ['The one that matters', 'The one you promised', 'The one that is late'].map((x, i) =>
  `<div class="a row" style="left:40px;top:${100 + i * 140}px;width:820px;height:116px;border-radius:26px;background:var(--soft)">${TEXT(40, 34, 44, x, 'font-weight:700')}${TICK('k' + i, 724, 27)}</div>`).join('')), (t, $, $$) => {
  enter($('#three'), t, 5);
  $$('.row').forEach((e, i) => rise(e, t, 5.4 + i * .5, 40));
  [0, 1, 2].forEach(i => tick($('#k' + i), t, 7.2 + i * .45));
});
