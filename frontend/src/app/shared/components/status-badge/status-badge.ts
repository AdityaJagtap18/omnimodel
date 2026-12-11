import { ChangeDetectionStrategy, Component, Input, computed, signal } from '@angular/core';

export type BadgeTone = 'success' | 'warning' | 'danger' | 'info' | 'neutral';

const TONE_MAP: Record<string, BadgeTone> = {
  completed: 'success', deployed: 'success', healthy: 'success', valid: 'success', connected: 'success', processed: 'success',
  running: 'info', ready: 'info', processing: 'info', pending: 'info',
  queued: 'neutral', retired: 'neutral', unavailable: 'neutral', uploaded: 'neutral', archived: 'neutral',
  warnings: 'warning', degraded: 'warning', needs_ocr: 'warning',
  failed: 'danger', cancelled: 'danger', invalid: 'danger', down: 'danger',
};

@Component({
  selector: 'dt-status-badge',
  standalone: true,
  template: `<span class="status-badge" [class]="'status-badge--' + tone()"><span class="status-badge__dot"></span>{{ label || statusInput() }}</span>`,
  styles: [
    `
      .status-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 3px 10px;
        border-radius: var(--radius-full);
        font-size: var(--font-size-sm);
        font-weight: var(--font-weight-medium);
        text-transform: capitalize;
        border: 1px solid transparent;
      }
      .status-badge__dot {
        width: 6px;
        height: 6px;
        border-radius: 50%;
        background: currentColor;
      }
      .status-badge--success {
        background: var(--color-success-bg);
        color: var(--color-success-text);
        border-color: var(--color-success-border);
      }
      .status-badge--warning {
        background: var(--color-warning-bg);
        color: var(--color-warning-text);
        border-color: var(--color-warning-border);
      }
      .status-badge--danger {
        background: var(--color-danger-bg);
        color: var(--color-danger-text);
        border-color: var(--color-danger-border);
      }
      .status-badge--info {
        background: var(--color-info-bg);
        color: var(--color-info-text);
        border-color: var(--color-info-border);
      }
      .status-badge--neutral {
        background: var(--color-surface-sunken);
        color: var(--color-text-secondary);
        border-color: var(--color-border);
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class StatusBadgeComponent {
  readonly statusInput = signal<string>('');
  @Input() set status(value: string) {
    this.statusInput.set(value);
  }
  @Input() label = '';
  @Input() toneOverride?: BadgeTone;

  tone = computed<BadgeTone>(() => this.toneOverride ?? TONE_MAP[this.statusInput().toLowerCase()] ?? 'neutral');
}
