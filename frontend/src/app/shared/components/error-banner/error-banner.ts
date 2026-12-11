import { ChangeDetectionStrategy, Component, EventEmitter, Input, Output } from '@angular/core';
import { IconComponent } from '../icon/icon';
import { ButtonComponent } from '../button/button';

@Component({
  selector: 'dt-error-banner',
  standalone: true,
  imports: [IconComponent, ButtonComponent],
  template: `
    <div class="dt-error-banner">
      <dt-icon name="warning" [size]="18" />
      <span class="text-helper">{{ message }}</span>
      <dt-button variant="secondary" (clicked)="retry.emit()">Retry</dt-button>
    </div>
  `,
  styles: [
    `
      .dt-error-banner {
        display: flex;
        align-items: center;
        gap: var(--space-3);
        padding: var(--space-4);
        border-radius: var(--radius-md);
        background: var(--color-danger-surface, #fdf0f0);
        color: var(--color-danger-text, #a33);
      }
      .dt-error-banner .text-helper {
        flex: 1;
        color: inherit;
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ErrorBannerComponent {
  @Input() message = 'Something went wrong.';
  @Output() retry = new EventEmitter<void>();
}
