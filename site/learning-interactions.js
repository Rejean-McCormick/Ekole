(function () {
  'use strict';

  const lower = 1300;
  const upper = 1400;
  const middle = (lower + upper) / 2;
  const format = new Intl.NumberFormat('fr-CA');
  const number = value => format.format(value);

  function append(parent, tag, className, value) {
    const element = document.createElement(tag);
    element.className = className;
    if (value !== undefined) element.textContent = value;
    parent.append(element);
    return element;
  }

  function distanceCard(parent, hundred, side) {
    const card = append(parent, 'div', 'rounding-distance');
    card.dataset.side = side;
    append(card, 'dt', 'rounding-distance-label', `Distance jusqu’à ${number(hundred)}`);
    return append(card, 'dd', 'rounding-distance-value');
  }

  function render(host, {courseId, moduleId}) {
    if (courseId !== 'qc-pri-ma-005' || moduleId !== '03_ENSEIGNEMENT_GUIDE') return false;

    const lab = append(host, 'section', 'ekole-rounding');
    lab.setAttribute('aria-labelledby', 'rounding-heading');
    const title = append(lab, 'h3', 'rounding-title', 'Arrondis sur la droite numérique');
    title.id = 'rounding-heading';
    append(lab, 'p', 'rounding-intro', 'Déplace le curseur et compare les distances jusqu’aux deux centaines.');

    const scale = append(lab, 'div', 'rounding-scale');
    scale.setAttribute('aria-hidden', 'true');
    const track = append(scale, 'div', 'rounding-track');
    const marker = append(track, 'span', 'rounding-marker');
    const markerValue = append(marker, 'span', 'rounding-marker-value');
    const ticks = append(scale, 'div', 'rounding-ticks');
    append(ticks, 'span', 'rounding-tick rounding-tick-lower', number(lower));
    const half = append(ticks, 'span', 'rounding-tick rounding-tick-middle', number(middle));
    append(half, 'span', 'rounding-midpoint-caption', 'milieu');
    append(ticks, 'span', 'rounding-tick rounding-tick-upper', number(upper));

    const controls = append(lab, 'div', 'rounding-controls');
    const label = append(controls, 'label', 'rounding-label', 'Nombre à arrondir');
    label.htmlFor = 'rounding-number';
    const range = append(controls, 'input', 'rounding-range');
    range.id = label.htmlFor;
    range.type = 'range';
    range.min = lower;
    range.max = upper;
    range.step = 1;
    range.value = 1347;
    const midpointButton = append(controls, 'button', 'rounding-midpoint', `Essayer ${number(middle)}`);
    midpointButton.type = 'button';

    const distances = append(lab, 'dl', 'rounding-distances');
    const left = distanceCard(distances, lower, 'lower');
    const right = distanceCard(distances, upper, 'upper');

    const result = append(lab, 'output', 'rounding-result');
    result.setAttribute('for', range.id);
    result.setAttribute('aria-atomic', 'true');
    const rounded = append(result, 'strong', 'rounding-result-value');
    const explanation = append(result, 'span', 'rounding-explanation');

    function update() {
      const current = range.valueAsNumber;
      const leftDistance = current - lower;
      const rightDistance = upper - current;
      const isLower = current < middle;
      const nearest = isLower ? lower : upper;
      lab.dataset.nearest = isLower ? 'lower' : 'upper';
      lab.style.setProperty('--rounding-position', `${(leftDistance / (upper - lower)) * 100}%`);
      markerValue.textContent = number(current);
      range.setAttribute('aria-valuetext', number(current));
      left.textContent = number(leftDistance);
      right.textContent = number(rightDistance);
      rounded.textContent = `Arrondi à la centaine · ${number(nearest)}`;
      explanation.textContent = current === middle
        ? 'Au milieu, les deux distances sont égales. On arrondit à la centaine supérieure.'
        : `${number(Math.min(leftDistance, rightDistance))} est plus petit que ${number(Math.max(leftDistance, rightDistance))}. La centaine la plus proche est ${number(nearest)}.`;
    }

    range.addEventListener('input', update);
    midpointButton.addEventListener('click', () => {
      range.value = middle;
      update();
    });
    update();
    return true;
  }

  window.EkoleLearningInteractions = {render};
}());
