import { ChangeDetectionStrategy, Component, EventEmitter, Input, Output } from '@angular/core';
import { IconComponent } from '../icon/icon';

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';

@Component({
  selector: 'dt-button',
  standalone: true,
  imports: [IconComponent],
  template: `
    <button
      type="button"
      class="dt-btn"
      [class]="'dt-btn--' + variant + (size === 'sm' ? ' dt-btn--sm' : '')"
      [disabled]="disabled || loading"
      (click)="clicked.emit($event)"
    >
      @if (loading) {
        <span class="dt-btn__spinner"></span>
      } @else if (icon) {
        <dt-icon [name]="icon" [size]="14" />
      }
      <ng-content />
    </button>
  `,
  styles: [
    `
      .dt-btn {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        gap: var(--space-2);
        padding: 8px 14px;
        border-radius: var(--radius-md);
        font-size: var(--font-size-base);
        font-weight: var(--font-weight-medium);
        border: 1px solid transparent;
        cursor: pointer;
        white-space: nowrap;
        transition: background var(--transition-fast), border-color var(--transition-fast), opacity var(--transition-fast);
      }
      .dt-btn:disabled {
        opacity: 0.55;
        cursor: not-allowed;
      }
      .dt-btn--sm {
        padding: 5px 10px;
        font-size: var(--font-size-sm);
      }
      .dt-btn--primary {
        background: var(--color-accent-500);
        color: var(--color-accent-contrast);
      }
      .dt-btn--primary:not(:disabled):hover {
        background: var(--color-accent-600);
      }
      .dt-btn--secondary {
        background: var(--color-surface);
        color: var(--color-text-primary);
        border-color: var(--color-border-strong);
      }
      .dt-btn--secondary:not(:disabled):hover {
        background: var(--color-surface-sunken);
      }
      .dt-btn--ghost {
        background: transparent;
        color: var(--color-text-secondary);
      }
      .dt-btn--ghost:not(:disabled):hover {
        background: var(--color-surface-sunken);
        color: var(--color-text-primary);
      }
      .dt-btn--danger {
        background: var(--color-danger-bg);
        color: var(--color-danger-text);
        border-color: var(--color-danger-border);
      }
      .dt-btn--danger:not(:disabled):hover {
        background: var(--color-danger-border);
      }
      .dt-btn__spinner {
        width: 13px;
        height: 13px;
        border-radius: 50%;
        border: 2px solid currentColor;
        border-top-color: transparent;
        animation: dt-spin 0.7s linear infinite;
      }
      @keyframes dt-spin {
        to {
          transform: rotate(360deg);
        }
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ButtonComponent {
  @Input() variant: ButtonVariant = 'secondary';
  @Input() size: 'md' | 'sm' = 'md';
  @Input() icon = '';
  @Input() disabled = false;
  @Input() loading = false;
  @Output() clicked = new EventEmitter<MouseEvent>();
}
