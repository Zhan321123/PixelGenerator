/**
 * 分页数据缓存：窗口只读缓存，缺页才请求。
 * 请求去重（在途页不重发）、失败延迟重试、窗口外 LRU 淘汰。
 * 通过 subscribe/getRange 对接 useSyncExternalStore。
 */

export interface PageCacheOptions<T> {
  pageSize: number;
  maxPages: number;
  total: number;
  fetchRange: (start: number, count: number) => Promise<T[]>;
}

type PageState = "pending" | "ready" | "error";

interface Page<T> {
  state: PageState;
  items: T[];
  failedAt: number;
  lastUsed: number;
}

/** 失败页多久后允许重试 */
const RETRY_DELAY = 2000;

export class PageCache<T> {
  private options: PageCacheOptions<T>;
  private pages = new Map<number, Page<T>>();
  private listeners = new Set<() => void>();
  private clock = 0;
  private lastRange: { start: number; count: number; out: (T | undefined)[] } | null = null;

  constructor(options: PageCacheOptions<T>) {
    this.options = options;
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  /**
   * useSyncExternalStore 快照：读 [start, start+count)，未就绪项为 undefined。
   * 数据未变时重复调用返回同一数组（bump 后失效重算），保证快照身份稳定。
   */
  getRange = (start: number, count: number): (T | undefined)[] => {
    const last = this.lastRange;
    if (last && last.start === start && last.count === count) return last.out;
    const { pageSize } = this.options;
    const out = new Array<T | undefined>(count);
    for (let i = 0; i < count; i++) {
      const page = this.pages.get(Math.floor((start + i) / pageSize));
      out[i] = page?.state === "ready" ? page.items[(start + i) % pageSize] : undefined;
    }
    this.lastRange = { start, count, out };
    return out;
  };

  /** 确保范围内各页已加载或在途，缺页发请求（在途页自动去重） */
  ensureRange(start: number, count: number) {
    if (count <= 0) return;
    const { pageSize } = this.options;
    const first = Math.floor(start / pageSize);
    const last = Math.floor((start + count - 1) / pageSize);
    for (let no = first; no <= last; no++) this.ensurePage(no);
    this.evict(first, last);
  }

  private ensurePage(no: number) {
    const { pageSize, total, fetchRange } = this.options;
    const start = no * pageSize;
    const count = Math.min(pageSize, total - start);
    if (count <= 0) return;

    const existing = this.pages.get(no);
    if (existing) {
      existing.lastUsed = ++this.clock;
      // 在途/就绪/刚失败不久的页都不重发
      if (existing.state !== "error" || Date.now() - existing.failedAt < RETRY_DELAY) return;
    }

    const page: Page<T> = { state: "pending", items: [], failedAt: 0, lastUsed: ++this.clock };
    this.pages.set(no, page);
    fetchRange(start, count).then(
      (items) => {
        page.state = "ready";
        page.items = items;
        this.bump();
      },
      () => {
        page.state = "error";
        page.failedAt = Date.now();
        this.bump();
      }
    );
  }

  /** 淘汰窗口外最久未用的就绪页；在途页与窗口内页不淘汰 */
  private evict(protectFirst: number, protectLast: number) {
    if (this.pages.size <= this.options.maxPages) return;
    const candidates = [...this.pages.entries()]
      .filter(([no, page]) => page.state === "ready" && (no < protectFirst || no > protectLast))
      .sort((a, b) => a[1].lastUsed - b[1].lastUsed);
    for (const [no] of candidates) {
      if (this.pages.size <= this.options.maxPages) break;
      this.pages.delete(no);
    }
  }

  private bump() {
    this.lastRange = null;
    this.listeners.forEach((listener) => listener());
  }
}
