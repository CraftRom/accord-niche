// Стилі новорічного оформлення. Не окремий .css: їх вставляє Snow.jsx лише в сезон,
// тож стилі першого завантаження (бюджет у tests/budget.test.mjs) не ростуть, а поза
// сезоном цих правил на сторінці немає взагалі. CSP сайту дозволяє вбудовані стилі
// (style-src 'unsafe-inline' — їх уже використовує React style={...}).
export const FESTIVE_CSS = [
  // Новорічне оформлення ACCORD NICHE (Snow.jsx). Сайт світлий, теплий і стриманий:
  // сніжинки білі з мʼякою пісочною тінню, щоб не зникали на білому й бежевому, а сніг
  // на кнопках — з обʼємом і тонким теплим контуром. Кнопки й картки бренду з прямими
  // кутами, тож сніг лежить на них рівно, лише злегка округлюючись на краях.
  // --- сніг, що падає: над сторінкою й шапкою, під кошиком і діалогами (z-index 50) ---
  // Лише верхні 60 % екрана: до 40 % сніг видно повністю, від 40 до 60 % він поступово
  // тане (маска), нижче снігу немає. Розмір — від одиниці --flake, що залежить від меншої
  // сторони екрана: на телефоні сніжинки дрібніші, на великому моніторі більші.
  `.snow{position:fixed;top:0;left:0;right:0;height:60vh;z-index:35;pointer-events:none;overflow:hidden;contain:strict;--flake:clamp(1.7px, .3vmin + .6px, 3px);-webkit-mask-image:linear-gradient(to bottom,#000 66.6%,transparent 100%);mask-image:linear-gradient(to bottom,#000 66.6%,transparent 100%)}`,
  // <i> падає вниз, його ::before погойдується вбік і ледь «дихає» — незалежні анімації transform.
  `.snow i{--size:calc(var(--flake) * var(--k));position:absolute;top:-12px;left:var(--x);width:var(--size);height:var(--size);opacity:var(--opacity);will-change:transform;animation:snow-fall var(--duration) linear var(--delay) infinite}.snow i::before{content:"";position:absolute;inset:0;border-radius:50%;background:radial-gradient(circle at 42% 38%,#FFFFFF 0 40%,rgba(255,255,255,.92) 58%,rgba(245,241,235,.6) 74%,rgba(245,241,235,0) 76%);box-shadow:0 0 calc(var(--size) * .5) rgba(120,100,75,.3),0 1px 2px rgba(120,100,75,.2);will-change:transform;animation:snow-sway var(--sway) ease-in-out var(--delay) infinite alternate}@keyframes snow-fall{from{transform:translate3d(0,0,0)}to{transform:translate3d(var(--drift),calc(60vh + 24px),0)}}@keyframes snow-sway{0%{transform:translate3d(calc(var(--amp) * -1),0,0) scale(.94)}50%{transform:translate3d(0,0,0) scale(1.04)}100%{transform:translate3d(var(--amp),0,0) scale(.94)}}`,
  // --- сніг на кнопках і картках ---
  // Кути кнопок і карток бренду прямі. Сніг лежить на рівному верху й на кутах ледь
  // звисає за край (--snow-o, 1px), як справжній, а закруглюється лише на свою товщину:
  // еліпс вшир --snow-r, ввись рівно --snow-t, тож на самому краю сніг починається з
  // верхньої лінії кнопки й повністю накриває кут — кнопка з-під нього не проглядає.
  // Нижній край — хвиляста лінія з бурульками.
  `.festive{--snow-edge:drop-shadow(0 1px 1.5px rgba(90,75,55,.16))}.festive .btn,.festive .product-card,.festive .footer{position:relative}.festive .btn::before,.festive .product-card::before{--snow-r:5px;--snow-t:6px;--snow-o:1px;content:"";position:absolute;pointer-events:none;z-index:1;left:calc(0px - var(--snow-o));right:calc(0px - var(--snow-o));top:calc(0px - var(--snow-t));height:calc(var(--snow-t) + 16px);border-radius:var(--snow-r) var(--snow-r) 0 0 / var(--snow-t) var(--snow-t) 0 0;border-top:1px solid rgba(203,191,174,.9);background:var(--snow-cap) 0 0 / 64px 18px repeat-x;filter:var(--snow-edge)}.festive .product-card::before{--snow-t:7px;z-index:3}`,
  // Сусідні шапки не однакові: зсуваємо візерунок країв.
  `.festive .btn + .btn::before{background-position:27px 0}.festive .product-card:nth-child(even)::before{background-position:41px 0}.festive .product-card:nth-child(3n)::before{background-position:17px 0}.festive .btn:disabled::before{opacity:.6}`,
  // Позначки на фото сходять нижче снігу, щоб не лежати на бурульках.
  `.festive .product-badges{top:18px}`,
  // --- кулька кольору шампанського на чорних кнопках: на нитці з-під снігу ---
  // Не гойдається безкінечно (це відволікає): після появи сторінки затухаючи хитається й
  // завмирає, а від наведення мишки — знову легенько гойднеться.
  `.festive .btn.primary::after{content:"";position:absolute;pointer-events:none;z-index:0;right:8px;top:-3px;width:16px;height:30px;background:var(--snow-ball) center / contain no-repeat;filter:drop-shadow(0 2px 1.5px rgba(0,0,0,.35));transform-origin:50% 0;animation:ball-settle 2.6s cubic-bezier(.2,0,0,1) .3s both}@media (hover:hover){.festive .btn.primary:hover::after{animation:ball-nudge 1.8s cubic-bezier(.2,0,0,1) both}}.snow-off .btn.primary::after{animation:none}@keyframes ball-settle{0%{transform:rotate(7deg)}30%{transform:rotate(-4.5deg)}55%{transform:rotate(2.5deg)}78%{transform:rotate(-1deg)}100%{transform:rotate(0)}}@keyframes ball-nudge{0%{transform:rotate(0)}18%{transform:rotate(6deg)}42%{transform:rotate(-4deg)}66%{transform:rotate(2deg)}86%{transform:rotate(-.6deg)}100%{transform:rotate(0)}}`,
  // Місце під кульку: праве поле головної кнопки ширше за кульку з відступом, тож текст до
  // неї не дістає на жодному розмірі (на телефоні поля кнопок вужчі — 13px).
  `.festive .btn.primary{padding-right:max(32px, 1em + 16px)}`,
  // Вимикач снігу в підвалі (WCAG 2.2.2) — у тоні підвалу, як інші посилання.
  `.snow-toggle{appearance:none;background:none;border:0;padding:4px 0;min-height:32px;color:#B1ADA7;font-size:var(--font-small);text-align:left;cursor:pointer;text-decoration:underline;text-underline-offset:4px;transition:color .16s ease}@media (hover:hover){.snow-toggle:hover{color:#F5F1EB}}`,
  // --- замет над чорним підвалом ---
  `.festive .footer::before{content:"";position:absolute;pointer-events:none;left:0;right:0;top:-20px;height:22px;background:var(--snow-drift) 0 100% / 240px 22px repeat-x;filter:var(--snow-edge)}`,
  // --- під мишкою з кнопки сиплеться сніжок (ButtonFlurry) ---
  // Кожна сніжинка — у власній «доріжці» на всю висоту кнопки з маскою: зʼявляється з-під
  // снігу (~12px), від своєї --fade (40–60 %) поступово тане й зникає на 90 % висоти.
  `.btn-flurry{position:fixed;z-index:36;pointer-events:none;overflow:hidden}.btn-flurry span{position:absolute;inset:0;-webkit-mask-image:linear-gradient(to bottom,transparent 9px,#000 15px,#000 var(--fade),transparent 90%);mask-image:linear-gradient(to bottom,transparent 9px,#000 15px,#000 var(--fade),transparent 90%)}.btn-flurry i{position:absolute;top:8px;left:var(--x);width:var(--size);height:var(--size);border-radius:50%;background:#E6DDD1;box-shadow:0 0 1.5px rgba(110,90,65,.55);opacity:0;will-change:transform;animation:flurry-fall var(--duration) linear var(--delay) infinite}`,
  // На чорній кнопці сніжок білий, на білій — теплий світло-бежевий, щоб його було видно.
  `.btn-flurry.dark i{background:#FFFFFF;box-shadow:0 0 1.5px rgba(255,255,255,.5)}@keyframes flurry-fall{0%{opacity:1;transform:translate3d(0,0,0)}100%{opacity:1;transform:translate3d(var(--drift),calc(var(--h) * .9 - 8px),0)}}@media (prefers-reduced-motion:reduce){.snow,.btn-flurry{display:none}}@media print{.snow,.btn-flurry,.festive .btn::before,.festive .btn::after,.festive .product-card::before,.festive .footer::before{display:none}}`,
].join('')
