// What @xyflow/react needs from a browser that jsdom lacks (sizes, ResizeObserver, DOMMatrix), so the canvas can
// render in Vitest. Import it at the top of a canvas test, before the editor.

class ResizeObserverMock {
  constructor(private cb: ResizeObserverCallback) {}
  // Like a browser, report sizes after the page has settled (xyflow can't measure during the first effects).
  observe(target: Element) {
    setTimeout(() => this.cb([{ target, contentRect: { width: 220, height: 96 } } as unknown as ResizeObserverEntry], this as unknown as ResizeObserver));
  }
  unobserve() {}
  disconnect() {}
}

class DOMMatrixReadOnlyMock {
  m22: number;
  constructor(transform?: string) {
    const scale = transform?.match(/scale\(([1-9.]+)\)/)?.[1];
    this.m22 = scale !== undefined ? Number(scale) : 1;
  }
}

// Plain assignment, not vi.stubGlobal: tests that unstub their fetch mock must not take these away too.
Object.assign(globalThis, { ResizeObserver: ResizeObserverMock, DOMMatrixReadOnly: DOMMatrixReadOnlyMock });
Object.defineProperties(HTMLElement.prototype, {
  offsetHeight: { configurable: true, get() { return Number.parseFloat(this.style.height) || 96; } },
  offsetWidth: { configurable: true, get() { return Number.parseFloat(this.style.width) || 220; } },
});
// @ts-expect-error jsdom has no SVG layout
SVGElement.prototype.getBBox = () => ({ x: 0, y: 0, width: 0, height: 0 });
