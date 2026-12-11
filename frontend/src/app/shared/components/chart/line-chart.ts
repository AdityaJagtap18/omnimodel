import { ChangeDetectionStrategy, Component, Input, computed, signal } from '@angular/core';

export interface LineChartSeries {
  name: string;
  color: string;
  points: { x: number; y: number }[];
}

@Component({
  selector: 'dt-line-chart',
  standalone: true,
  template: `
    <svg
      [attr.viewBox]="'0 0 ' + width + ' ' + height"
      [style.height.px]="height"
      class="dt-chart"
      preserveAspectRatio="none"
    >
      @for (gy of gridLines(); track gy) {
        <line [attr.x1]="padL" [attr.x2]="width - padR" [attr.y1]="gy" [attr.y2]="gy" stroke="var(--chart-grid)" stroke-width="1" />
      }
      @for (s of seriesInput(); track s.name) {
        <polyline [attr.points]="toPath(s)" fill="none" [attr.stroke]="s.color" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />
      }
    </svg>
    @if (showLegend) {
      <div class="dt-chart__legend">
        @for (s of seriesInput(); track s.name) {
          <span class="dt-chart__legend-item">
            <span class="dt-chart__legend-dot" [style.background]="s.color"></span>
            {{ s.name }}
          </span>
        }
      </div>
    }
  `,
  styles: [
    `
      :host {
        display: block;
        min-height: 0;
      }
      .dt-chart {
        width: 100%;
        display: block;
        flex-shrink: 0;
      }
      .dt-chart__legend {
        display: flex;
        gap: var(--space-4);
        margin-top: var(--space-2);
        flex-wrap: wrap;
      }
      .dt-chart__legend-item {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        font-size: var(--font-size-sm);
        color: var(--color-text-secondary);
      }
      .dt-chart__legend-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class LineChartComponent {
  private readonly seriesSignal = signal<LineChartSeries[]>([]);
  @Input({ required: true }) set series(value: LineChartSeries[]) {
    this.seriesSignal.set(value);
  }
  @Input() width = 400;
  @Input() height = 180;
  @Input() showLegend = true;
  @Input() yMin?: number;
  @Input() yMax?: number;

  readonly padL = 4;
  readonly padR = 4;
  readonly padT = 8;
  readonly padB = 8;

  seriesInput = computed(() => this.seriesSignal());

  private bounds = computed(() => {
    const all = this.seriesSignal().flatMap((s) => s.points);
    const xs = all.map((p) => p.x);
    const ys = all.map((p) => p.y);
    return {
      minX: Math.min(...xs, 0),
      maxX: Math.max(...xs, 1),
      minY: this.yMin ?? Math.min(...ys, 0),
      maxY: this.yMax ?? Math.max(...ys, 1),
    };
  });

  gridLines(): number[] {
    const n = 4;
    return Array.from({ length: n }, (_, i) => this.padT + ((this.height - this.padT - this.padB) / (n - 1)) * i);
  }

  toPath(s: LineChartSeries): string {
    const { minX, maxX, minY, maxY } = this.bounds();
    const plotW = this.width - this.padL - this.padR;
    const plotH = this.height - this.padT - this.padB;
    const rangeX = maxX - minX || 1;
    const rangeY = maxY - minY || 1;
    return s.points
      .map((p) => {
        const x = this.padL + ((p.x - minX) / rangeX) * plotW;
        const y = this.padT + plotH - ((p.y - minY) / rangeY) * plotH;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
  }
}
