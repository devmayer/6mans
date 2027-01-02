// The pretend browser has no window to measure, so every box gets a size here.
import { cleanup } from '@testing-library/react';
import { afterEach } from 'vitest';
class Watch { observe() {} unobserve() {} disconnect() {} }
Object.assign(globalThis, { ResizeObserver: Watch, IntersectionObserver: Watch }); window.matchMedia ??= (() => ({ matches: true, addEventListener() {}, removeEventListener() {} })) as never;
Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get() { return 600; } }); Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, get() { return 300; } });
HTMLCanvasElement.prototype.getContext = (() => new Proxy({}, { get: () => () => undefined, set: () => true })) as never;
Element.prototype.animate ??= (() => ({ cancel() {} })) as never;
Element.prototype.setPointerCapture ??= () => {};
afterEach(() => { cleanup(); localStorage.clear(); document.body.innerHTML = ''; });
