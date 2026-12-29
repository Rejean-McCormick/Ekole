(function () {
  'use strict';

  const svgNamespace = 'http://www.w3.org/2000/svg';

  function prepend(parent, name) {
    const icon = document.createElementNS(svgNamespace, 'svg');
    icon.setAttribute('class', 'ekole-icon');
    icon.setAttribute('width', '24');
    icon.setAttribute('height', '24');
    icon.setAttribute('viewBox', '0 0 24 24');
    icon.setAttribute('fill', 'none');
    icon.setAttribute('stroke', 'currentColor');
    icon.setAttribute('stroke-width', '1.8');
    icon.setAttribute('stroke-linecap', 'round');
    icon.setAttribute('stroke-linejoin', 'round');
    icon.setAttribute('aria-hidden', 'true');
    icon.setAttribute('focusable', 'false');
    const shape = document.createElementNS(svgNamespace, 'use');
    shape.setAttribute('href', `/facet/ekole-icons.svg#${name}`);
    icon.append(shape);
    parent.prepend(icon);
  }

  window.EkoleIcons = {prepend};
}());
