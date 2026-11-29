try { localStorage.clear(); } catch (e) {}
setTimeout(() => {
  const cards = document.querySelectorAll('#js-top .j-card');
  const b2 = cards[1].querySelector('.j-apbtn'); b2.click();                         // open form on card #2
  const f = cards[1].querySelector('form'); f.querySelectorAll('input[type=radio]')[3].click();
  f.querySelector('input[name=details]').value = '';
  f.requestSubmit();                                                                  // "other" without details -> error
  const b1 = cards[0].querySelector('.j-apbtn'); b1.click();
  const f1 = cards[0].querySelector('form'); f1.querySelectorAll('input[type=radio]')[1].click();
  f1.querySelector('input[name=details]').value = 'upload resource is the agreed facade';
  f1.querySelector('input[name=by]').value = 'Soner';
  f1.requestSubmit();                                                                 // card #1 -> appeal pending
  cards[0].querySelector('.j-fix').scrollIntoView({block: 'start'});
  console.log('scene ok', localStorage.getItem('repojudge.appeals.v1:artemis@d8fc4519563de28366e80edd77d2020a2c7a5157'));
}, 300);
