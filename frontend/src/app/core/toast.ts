import { Injectable, signal } from '@angular/core';

@Injectable({ providedIn: 'root' })
export class Toast {
  items = signal<{ id: number; text: string; kind: 'ok' | 'bad' }[]>([]);
  private n = 0;
  show(text: string, kind: 'ok' | 'bad' = 'ok') {
    const id = ++this.n;
    this.items.update(l => [...l, { id, text, kind }]);
    setTimeout(() => this.items.update(l => l.filter(t => t.id !== id)), 3200);
  }
}
