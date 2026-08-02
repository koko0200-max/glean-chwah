import { afterEach, vi, expect } from "vitest";
import { cleanup } from "@testing-library/react";
import "@testing-library/jest-dom";
import * as matchers from "@testing-library/jest-dom/matchers";

expect.extend(matchers);

afterEach(() => {
  cleanup();
});

class MockIntersectionObserver {
  observe = vi.fn(); unobserve = vi.fn(); disconnect = vi.fn();
  takeRecords = vi.fn(() => []);
}
class MockResizeObserver {
  observe = vi.fn(); unobserve = vi.fn(); disconnect = vi.fn();
}

Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: vi.fn().mockImplementation((query: string) => ({
    matches: false, media: query, onchange: null,
    addListener: vi.fn(), removeListener: vi.fn(),
    addEventListener: vi.fn(), removeEventListener: vi.fn(), dispatchEvent: vi.fn(),
  })),
});

window.scrollTo = vi.fn() as any;

// Mock scrollIntoView (jsdom doesn't support it)
Element.prototype.scrollIntoView = vi.fn();

HTMLCanvasElement.prototype.getContext = vi.fn(() => ({
  clearRect: vi.fn(), fillRect: vi.fn(), strokeRect: vi.fn(),
  beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), arc: vi.fn(),
  fill: vi.fn(), stroke: vi.fn(), setLineDash: vi.fn(),
  scale: vi.fn(), save: vi.fn(), restore: vi.fn(),
  fillText: vi.fn(), measureText: vi.fn(() => ({ width: 0 })),
  translate: vi.fn(), rotate: vi.fn(), drawImage: vi.fn(),
  createLinearGradient: vi.fn(() => ({ addColorStop: vi.fn() })),
  createRadialGradient: vi.fn(() => ({ addColorStop: vi.fn() })),
  clip: vi.fn(), setTransform: vi.fn(),
  shadowColor: "", shadowBlur: 0, fillStyle: "", strokeStyle: "",
  lineWidth: 0, font: "", textAlign: "", textBaseline: "",
})) as any;

Object.defineProperty(HTMLCanvasElement.prototype, "offsetWidth", {
  configurable: true, get() { return 300; },
});
Object.defineProperty(HTMLCanvasElement.prototype, "offsetHeight", {
  configurable: true, get() { return 180; },
});

(globalThis as any).IntersectionObserver = MockIntersectionObserver;
(globalThis as any).ResizeObserver = MockResizeObserver;

// Mock EventSource
class MockEventSource {
  static instances: MockEventSource[] = [];
  url: string; readyState = 0;
  onopen: ((ev: Event) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  private listeners: Record<string, ((ev: MessageEvent) => void)[]> = {};

  constructor(url: string) {
    this.url = url;
    MockEventSource.instances.push(this);
    setTimeout(() => {
      this.readyState = 1;
      if (this.onopen) this.onopen(new Event('open'));
    }, 0);
  }
  addEventListener(type: string, listener: (ev: MessageEvent) => void) {
    if (!this.listeners[type]) this.listeners[type] = [];
    this.listeners[type].push(listener);
  }
  removeEventListener(type: string, listener: (ev: MessageEvent) => void) {
    if (!this.listeners[type]) return;
    this.listeners[type] = this.listeners[type].filter(l => l !== listener);
  }
  close() { this.readyState = 2; }
}
(globalThis as any).EventSource = MockEventSource;

// Give react-window FixedSizeList a non-zero size
Object.defineProperty(HTMLElement.prototype, "clientWidth", {
  configurable: true, get() { return 800; },
});
Object.defineProperty(HTMLElement.prototype, "clientHeight", {
  configurable: true, get() { return 600; },
});
