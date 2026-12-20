(() => {
  const finePointer = window.matchMedia('(hover: hover) and (pointer: fine)').matches;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!finePointer || reducedMotion) return;

  document.querySelectorAll('[data-tilt-card]').forEach((card) => {
    let frame = 0;
    card.addEventListener('pointermove', (event) => {
      const bounds = card.getBoundingClientRect();
      const x = (event.clientX - bounds.left) / bounds.width - 0.5;
      const y = (event.clientY - bounds.top) / bounds.height - 0.5;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        if (card.classList.contains('study-panel')) {
          card.style.transform = `rotateY(${-9 + x * 9}deg) rotateX(${4 - y * 7}deg) rotate(-1deg) translateZ(8px)`;
          card.style.boxShadow = `${-x * 18 + 20}px ${y * 18 + 35}px 75px rgba(0,0,0,.42),inset 0 1px rgba(255,255,255,.12)`;
        } else {
          card.style.transform = `perspective(900px) rotateX(${-y * 7}deg) rotateY(${x * 8}deg) translateY(-3px)`;
        }
      });
    });
    card.addEventListener('pointerleave', () => {
      cancelAnimationFrame(frame);
      card.style.removeProperty('transform');
      card.style.removeProperty('box-shadow');
    });
  });
})();
