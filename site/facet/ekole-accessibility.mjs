import { installAccessibility } from './koa-accessibility.mjs';

installAccessibility();
// Keep the native skip link as a fallback if the module fails to load.
document.querySelector('body > a.skip')?.remove();
