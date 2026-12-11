import { ChangeDetectionStrategy, Component, Input } from '@angular/core';

export interface BarChartItem {
  label: string;
  value: number;
  color?: string;
}

@Component({
  selector: 'dt-bar-chart',
  standalone: true,
  template: `
    <div class="dt-bars" [style.height.px]="height">
      @for (item of items; track item.label) {
        <div class="dt-bars__col">
          <span class="dt-bars__value">{{ item.value }}</span>
          <div class="dt-bars__track">
            <div
              class="dt-bars__fill"
              [style.height.%]="pct(item.value)"
              [style.background]="item.color || 'var(--chart-1)'"
            ></div>
          </div>
          <span class="dt-bars__label text-helper">{{ item.label }}</span>
        </div>
      }
    </div>
  `,
  styles: [
    `
      .dt-bars {
        display: flex;
        align-items: flex-end;
        gap: var(--space-4);
        padding-top: var(--space-3);
      }
      .dt-bars__col {
        flex: 1;
        display: flex;
        flex-direction: column;
        align-items: center;
        height: 100%;
        gap: var(--space-1);
      }
      .dt-bars__value {
        font-size: var(--font-size-sm);
        font-weight: var(--font-weight-semibold);
        color: var(--color-text-primary);
      }
      .dt-bars__track {
        flex: 1;
        width: 28px;
        background: var(--color-surface-sunken);
        border-radius: var(--radius-sm);
        display: flex;
        align-items: flex-end;
        overflow: hidden;
      }
      .dt-bars__fill {
        width: 100%;
        border-radius: var(--radius-sm) var(--radius-sm) 0 0;
        transition: height var(--transition-base);
      }
      .dt-bars__label {
        text-align: center;
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BarChartComponent {
  @Input({ required: true }) items!: BarChartItem[];
  @Input() height = 160;
  @Input() max?: number;

  pct(value: number): number {
    const max = this.max ?? Math.max(...this.items.map((i) => i.value), 1);
    return Math.max(2, (value / max) * 100);
  }
}
