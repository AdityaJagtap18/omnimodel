import { ChangeDetectionStrategy, Component, Input } from '@angular/core';
import { IconComponent } from '../icon/icon';

@Component({
  selector: 'dt-empty-state',
  standalone: true,
  imports: [IconComponent],
  template: `
    <div class="dt-empty">
      <div class="dt-empty__icon">
        <dt-icon [name]="icon" [size]="22" />
      </div>
      <p class="text-card-title">{{ title }}</p>
      @if (description) {
        <p class="text-helper">{{ description }}</p>
      }
      <ng-content />
    </div>
  `,
  styles: [
    `
      .dt-empty {
        display: flex;
        flex-direction: column;
        align-items: center;
        text-align: center;
        gap: var(--space-2);
        padding: var(--space-8) var(--space-4);
        color: var(--color-text-secondary);
      }
      .dt-empty__icon {
        width: 44px;
        height: 44px;
        border-radius: var(--radius-full);
        background: var(--color-surface-sunken);
        color: var(--color-text-muted);
        display: flex;
        align-items: center;
        justify-content: center;
        margin-bottom: var(--space-1);
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class EmptyStateComponent {
  @Input() icon = 'folder';
  @Input() title = 'Nothing here yet';
  @Input() description = '';
}
