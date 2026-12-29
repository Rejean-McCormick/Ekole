'use strict';

// Regions follow the 500-unit view of each published Ékole portrait. The app
// reads the picture under each region so the original ink and shading stay visible.
const models = {
  jardinier: {
    title: 'Jardinage', pose: 'expliquer',
    regions: [
      { label: 'Salopette', reference: 109, shapes: [
        [[191, 176], [200, 170], [209, 198], [251, 196], [251, 165], [262, 171], [277, 208], [282, 259], [289, 286], [302, 415], [294, 432], [256, 435], [240, 332], [232, 431], [184, 435], [181, 377], [222, 340], [215, 332], [190, 348], [181, 331], [185, 299], [184, 263], [198, 218]],
      ] },
      { label: 'Bottines', reference: 95, shapes: [
        [[166, 449], [189, 436], [198, 432], [227, 433], [230, 460], [205, 467], [169, 468]],
        [[262, 434], [293, 430], [321, 440], [332, 459], [303, 467], [264, 459]],
      ] },
    ],
  },
  cuisinier: {
    title: 'Cuisine', pose: 'neutre',
    regions: [
      { label: 'Tablier', reference: 215, shapes: [
        [[213, 218], [223, 195], [275, 197], [283, 230], [294, 251], [302, 289], [315, 365], [295, 374], [220, 375], [193, 364], [204, 289], [215, 255]],
      ] },
      { label: 'Chaussures', reference: 111, shapes: [
        [[184, 452], [207, 438], [220, 431], [237, 429], [243, 450], [222, 459], [189, 461]],
        [[282, 435], [302, 436], [320, 447], [328, 462], [318, 467], [282, 455]],
      ] },
    ],
  },
  explorateur: {
    title: 'Exploration', pose: 'neutre',
    regions: [
      { label: 'Chandail', reference: 177, shapes: [
        [[220, 132], [234, 146], [257, 143], [274, 151], [284, 169], [312, 247], [310, 265], [290, 267], [270, 237], [241, 242], [200, 235], [196, 260], [174, 263], [168, 243], [187, 178], [196, 144]],
        [[205, 169], [214, 164], [222, 169], [233, 168], [243, 164], [256, 169], [252, 191], [249, 208], [218, 209], [203, 201]],
        [[263, 148], [273, 148], [271, 166], [276, 196], [280, 206], [273, 210], [266, 191], [262, 171]],
      ] },
      { label: 'Pantalon', reference: 145, shapes: [
        [[198, 248], [228, 252], [269, 245], [286, 252], [296, 286], [287, 312], [281, 330], [293, 366], [302, 409], [271, 422], [258, 398], [246, 351], [234, 300], [230, 356], [235, 405], [201, 413], [198, 370], [195, 319], [190, 279]],
      ] },
    ],
  },
};

// Clothing pairs from Kolor Studio's Forêt, Océan and Pastel presets.
const palettes = {
  foret: { label: 'Forêt', colors: ['#54825b', '#8a674b'] },
  ocean: { label: 'Océan', colors: ['#38a2a0', '#365785'] },
  pastel: { label: 'Pastel', colors: ['#b6d7cf', '#b7a9de'] },
};

const canvas = document.querySelector('#pose');
const context = canvas.getContext('2d', { willReadFrequently: true });
const modelField = document.querySelector('#modele');
const palettesList = document.querySelector('#palettes');
const inputs = Array.from(document.querySelectorAll('.creation-color input'));
const paletteStatus = document.querySelector('#etat-palette');
const loadStatus = document.querySelector('#chargement');
const saveButton = document.querySelector('#telecharger-pose');
const originalButton = document.querySelector('#original');
const maskCanvas = document.createElement('canvas');
maskCanvas.width = canvas.width;
maskCanvas.height = canvas.height;
const maskContext = maskCanvas.getContext('2d', { willReadFrequently: true });
let originalPixels;
let masks;
let activePalette = 'foret';
let original = false;
let requestNumber = 0;

function regionMask(shapes) {
  maskContext.clearRect(0, 0, maskCanvas.width, maskCanvas.height);
  maskContext.beginPath();
  for (const shape of shapes) {
    const [start, ...points] = shape;
    const factor = maskCanvas.width / 500;
    maskContext.moveTo(start[0] * factor, start[1] * factor);
    for (const [x, y] of points) maskContext.lineTo(x * factor, y * factor);
    maskContext.closePath();
  }
  maskContext.fill('evenodd');
  return maskContext.getImageData(0, 0, maskCanvas.width, maskCanvas.height).data;
}

function showPose() {
  if (!originalPixels) return;
  if (original) {
    context.putImageData(originalPixels, 0, 0);
    canvas.setAttribute('aria-label', `${models[modelField.value].title} · pose originale`);
    return;
  }

  const pixels = context.createImageData(canvas.width, canvas.height);
  pixels.data.set(originalPixels.data);
  models[modelField.value].regions.forEach(({ reference }, region) => {
    const hex = inputs[region].value;
    const target = [1, 3, 5].map(index => parseInt(hex.slice(index, index + 2), 16));
    const mask = masks[region];
    for (let pos = 0; pos < pixels.data.length; pos += 4) {
      if (!mask[pos + 3] || !pixels.data[pos + 3]) continue;
      const light = .2126 * pixels.data[pos] + .7152 * pixels.data[pos + 1] + .0722 * pixels.data[pos + 2];
      const tone = Math.min(1.4, light / reference);
      const weight = mask[pos + 3] / 255 * Math.max(0, Math.min(1, (light - 26) / 40));
      for (let channel = 0; channel < 3; channel += 1) {
        pixels.data[pos + channel] = (1 - weight) * pixels.data[pos + channel] + weight * target[channel] * tone;
      }
    }
  });
  context.putImageData(pixels, 0, 0);
  canvas.setAttribute('aria-label', `${models[modelField.value].title} · ${paletteStatus.textContent.toLocaleLowerCase('fr-CA')}`);
}

function updateOriginalMode(value) {
  original = value;
  originalButton.setAttribute('aria-pressed', String(original));
  originalButton.textContent = original ? 'Voir ma palette' : 'Voir l’original';
  saveButton.disabled = original || !originalPixels;
  showPose();
}

function setPaletteState(key) {
  activePalette = key;
  for (const button of palettesList.querySelectorAll('button')) {
    button.setAttribute('aria-pressed', String(button.value === activePalette));
  }
  paletteStatus.textContent = key ? `Palette ${palettes[key].label}` : 'Palette personnalisée';
}

async function loadModel() {
  const model = models[modelField.value];
  const request = ++requestNumber;
  originalPixels = null;
  originalButton.disabled = true;
  updateOriginalMode(false);
  context.clearRect(0, 0, canvas.width, canvas.height);
  model.regions.forEach(({ label }, index) => {
    document.querySelector(`label[for="${inputs[index].id}"]`).textContent = label;
  });
  loadStatus.textContent = 'Chargement du costume…';
  const image = new Image();
  image.src = `/api/personnages/image/libre-${modelField.value}-${model.pose}`;
  try {
    await image.decode();
    if (request !== requestNumber) return;
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    originalPixels = context.getImageData(0, 0, canvas.width, canvas.height);
    masks = model.regions.map(({ shapes }) => regionMask(shapes));
    loadStatus.textContent = '';
    originalButton.disabled = false;
    updateOriginalMode(false);
  } catch (error) {
    if (request === requestNumber) loadStatus.textContent = 'Ce costume est indisponible. Essaie un autre costume.';
  }
}

for (const [key, model] of Object.entries(models)) modelField.add(new Option(model.title, key));
for (const [key, palette] of Object.entries(palettes)) {
  const button = document.createElement('button');
  const swatch = document.createElement('span');
  swatch.className = 'creation-swatch';
  swatch.dataset.palette = key;
  swatch.setAttribute('aria-hidden', 'true');
  button.type = 'button';
  button.value = key;
  button.append(swatch, palette.label);
  button.addEventListener('click', () => {
    inputs.forEach((input, index) => { input.value = palette.colors[index]; });
    setPaletteState(key);
    updateOriginalMode(false);
  });
  palettesList.append(button);
}

modelField.addEventListener('change', loadModel);
originalButton.addEventListener('click', () => updateOriginalMode(!original));
for (const input of inputs) {
  input.addEventListener('input', () => {
    setPaletteState('');
    updateOriginalMode(false);
  });
}
saveButton.addEventListener('click', () => {
  const link = document.createElement('a');
  link.href = canvas.toDataURL('image/png');
  link.download = `ma-pose-kolor-${modelField.value}.png`;
  link.click();
});

setPaletteState(activePalette);
loadModel();
