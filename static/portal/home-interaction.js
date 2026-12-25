(() => {
  const cards = document.querySelectorAll('[data-tilt-card]');
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!cards.length || reduceMotion || !window.matchMedia('(hover: hover) and (pointer: fine)').matches) return;

  cards.forEach((card) => {
    card.addEventListener('pointermove', (event) => {
      const rect = card.getBoundingClientRect();
      const x = (event.clientX - rect.left) / rect.width;
      const y = (event.clientY - rect.top) / rect.height;
      const max = card.classList.contains('study-card-3d') ? 6 : 3;
      card.style.setProperty('--tilt-x', `${((0.5 - y) * max).toFixed(2)}deg`);
      card.style.setProperty('--tilt-y', `${((x - 0.5) * max).toFixed(2)}deg`);
      if (card.classList.contains('subject-card')) {
        card.style.setProperty('--lift', `${(1 + (1 - y) * 3).toFixed(1)}px`);
      }
    }, { passive: true });

    const reset = () => {
      card.style.removeProperty('--tilt-x');
      card.style.removeProperty('--tilt-y');
      card.style.removeProperty('--lift');
    };
    card.addEventListener('pointerleave', reset, { passive: true });
    card.addEventListener('blur', reset, true);
  });
})();
