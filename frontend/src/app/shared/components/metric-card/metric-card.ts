import { ChangeDetectionStrategy, Component, Input } from '@angular/core';
import { IconComponent } from '../icon/icon';

@Component({
  selector: 'dt-metric-card',
  standalone: true,
  imports: [IconComponent],
  template: `
    <div class="metric-card dt-card">
      <div class="metric-card__icon">
        <dt-icon [name]="icon" [size]="16" />
      </div>
      <div class="metric-card__body">
        <span class="text-label">{{ label }}</span>
        <div class="metric-card__value-row">
          <span class="metric-card__value">{{ value }}</span>
          @if (trend) {
            <span class="metric-card__trend">{{ trend }}</span>
          }
        </div>
      </div>
    </div>
  `,
  styles: [
    `
      .metric-card {
        display: flex;
        align-items: flex-start;
        gap: var(--space-3);
        padding: var(--space-4);
        flex: 1;
        min-width: 0;
      }
      .metric-card__icon {
        width: 32px;
        height: 32px;
        border-radius: var(--radius-md);
        background: var(--color-accent-50);
        color: var(--color-accent-600);
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
      }
      .metric-card__body {
        display: flex;
        flex-direction: column;
        gap: var(--space-1);
        min-width: 0;
      }
      .metric-card__value-row {
        display: flex;
        align-items: baseline;
        gap: var(--space-2);
      }
      .metric-card__value {
        font-size: var(--font-size-2xl);
        font-weight: var(--font-weight-semibold);
        color: var(--color-text-primary);
        line-height: 1;
      }
      .metric-card__trend {
        font-size: var(--font-size-sm);
        font-weight: var(--font-weight-medium);
        color: var(--color-success-text);
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class MetricCardComponent {
  @Input({ required: true }) label!: string;
  @Input({ required: true }) value!: string | number;
  @Input() icon = 'activity';
  @Input() trend = '';
}
