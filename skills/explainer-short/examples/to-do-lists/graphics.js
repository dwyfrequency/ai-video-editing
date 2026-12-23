// 1. a list that grows too long (0 - 3)
{
  const E = 3.0;
  T1('Most to-do lists', 225, 0, E);
  SF('are too long', 327, 0.9, E, 1.3);
  const row = i => `<div class="r" style="position:absolute;left:240px;top:${480 + i * 62}px;width:${600 - (i * 67) % 220}px;height:26px;border-radius:13px;background:#fff"></div>`;
  add(Array.from({ length: 11 }, (_, i) => row(i)).join(''), 0.2, E, { enter: 'none', fn: (t, w) => {
    w.querySelectorAll('.r').forEach((el, i) => { const k = eo((t - 0.2 - i * 0.15) / 0.3); el.style.opacity = k * (1 - i * 0.07); el.style.transform = `translateX(${(1 - k) * -40}px)`; });
  } });
}
// 2. start with three (5 - 9)
{
  const E = 9.0;
  LAB('Start with three', 180, 5.0, E);
  CARD(160, 430, 760, 'spark', 'The one that matters', 5.5, E);
  CARD(160, 590, 760, 'pin', 'The one you promised', 6.3, E);
  CARD(160, 750, 760, 'glass', 'The one that is late', 7.1, E);
}
